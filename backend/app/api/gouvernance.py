"""Console d'administration P6 : gouvernance du consortium, litiges et réclamations, consentements (§16)."""

import secrets
import uuid
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import Contexte, contexte_courant, exiger_roles, ip_client
from app.blockchain.client import BlockchainIndisponible, client_partage
from app.conformite.notifications import notifier_organisations
from app.core.erreurs import ErreurMetier, interdit, introuvable
from app.db import obtenir_session
from app.economie import contrats as service_contrats
from app.modeles import Consentement, Contrat, Litige, Noeud, Organisation, Utilisateur
from app.pilotage import gouvernance
from app.services import lots as service_lots
from app.services.journal import journaliser

routeur = APIRouter(tags=["Gouvernance et litiges"])


def _client():
    c = client_partage()
    if not c.disponible():
        raise ErreurMetier(503, "blockchain_indisponible", "Nœud blockchain injoignable")
    return c


def _chaine(fonction):
    """Convertit un refus du contrat (revert) en 409 lisible."""
    try:
        return fonction()
    except ErreurMetier:
        raise
    except BlockchainIndisponible as e:
        raise ErreurMetier(503, "blockchain_indisponible", str(e)) from e
    except Exception as e:  # noqa: BLE001  (revert du contrat : message renvoyé tel quel)
        raise ErreurMetier(409, "refus_contrat", f"Refusé par le contrat Gouvernance : {e}") from e


# --- Gouvernance (A16.2, A16.5) ---------------------------------------------------------------------------


@routeur.get("/gouvernance", summary="Gouvernance du consortium : quorum, nœuds, propositions, règles")
def etat_gouvernance(_: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)):
    return _chaine(lambda: gouvernance.etat(session, _client()))


@routeur.get(
    "/gouvernance/candidats", summary="Organisations éligibles comme nœud (KYC vérifié) : noms publics"
)
def candidats(_: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)):
    return [
        {"id": str(o.id), "nom": o.nom, "type_acteur": o.type_acteur}
        for o in session.scalars(
            select(Organisation)
            .where(
                Organisation.type_acteur.in_(gouvernance.TYPES_NOEUD), Organisation.kyc_statut == "verifie"
            )
            .order_by(Organisation.nom)
        ).all()
    ]


class QuorumEntree(BaseModel):
    quorum: int = Field(ge=1, le=50)


@routeur.put("/admin/gouvernance/quorum", summary="Modifier le quorum (administrateur du consortium)")
def quorum(
    donnees: QuorumEntree,
    request: Request,
    ctx: Contexte = Depends(exiger_roles("admin")),
    session: Session = Depends(obtenir_session),
):
    q = _chaine(lambda: gouvernance.modifier_quorum(session, _client(), donnees.quorum))
    journaliser(
        session, "quorum_modifie", ctx.utilisateur, "gouvernance", None, {"quorum": q}, ip_client(request)
    )
    return {"quorum": q}


@routeur.post("/admin/noeuds/{noeud_id}/retirer", summary="Retirer un nœud validateur (administrateur)")
def retirer_noeud(
    noeud_id: uuid.UUID,
    request: Request,
    ctx: Contexte = Depends(exiger_roles("admin")),
    session: Session = Depends(obtenir_session),
):
    n = session.get(Noeud, noeud_id)
    if n is None:
        raise introuvable("Nœud")
    _chaine(lambda: gouvernance.retirer(session, _client(), n))
    journaliser(
        session, "noeud_retire", ctx.utilisateur, "organisation", n.organisation_id, {}, ip_client(request)
    )
    return {"actif": n.actif}


class PropositionEntree(BaseModel):
    organisation_id: uuid.UUID
    ajout: bool = True


@routeur.post(
    "/gouvernance/propositions", status_code=201, summary="Un nœud propose l'entrée ou la sortie d'un nœud"
)
def proposer(
    donnees: PropositionEntree,
    request: Request,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    cible = session.get(Organisation, donnees.organisation_id)
    if cible is None:
        raise introuvable("Organisation")
    if not ctx.a_role("validateur", "gestionnaire_org", "auditeur"):
        raise interdit("Seul le représentant d'un nœud validateur peut proposer")
    r = _chaine(
        lambda: gouvernance.proposer(
            session, _client(), ctx.utilisateur.organisation_id, cible, donnees.ajout
        )
    )
    journaliser(
        session, "gouvernance_proposition", ctx.utilisateur, "gouvernance", r["id"], r, ip_client(request)
    )
    return r


@routeur.post(
    "/gouvernance/propositions/{identifiant}/voter", summary="Voter pour une proposition (nœud validateur)"
)
def voter(
    identifiant: int,
    request: Request,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    r = _chaine(lambda: gouvernance.voter(session, _client(), ctx.utilisateur.organisation_id, identifiant))
    journaliser(
        session, "gouvernance_vote", ctx.utilisateur, "gouvernance", identifiant, r, ip_client(request)
    )
    return r


# --- Litiges et réclamations (A16.4) ---------------------------------------------------------------------

MOTIFS = ("qualite", "quantite", "retard", "paiement", "document", "autre")


class LitigeEntree(BaseModel):
    type: Literal["litige", "reclamation"] = "litige"
    contrat_id: uuid.UUID | None = None
    lot: str | None = None
    defendeur_org_id: uuid.UUID | None = None
    motif: Literal["qualite", "quantite", "retard", "paiement", "document", "autre"]
    description: str = Field(min_length=10, max_length=2000)


class MessageLitige(BaseModel):
    texte: str = Field(min_length=1, max_length=1000)


class DecisionEntree(BaseModel):
    decision: Literal["en_faveur_plaignant", "en_faveur_defendeur", "accord", "rejete"]
    motivation: str = Field(min_length=5, max_length=2000)


ARBITRES = ("admin", "auditeur")


def _sortie_litige(session: Session, x: Litige, details: bool = False) -> dict:
    nom = lambda oid: session.get(Organisation, oid).nom if oid else None  # noqa: E731
    contrat = session.get(Contrat, x.contrat_id) if x.contrat_id else None
    sortie = {
        "id": str(x.id),
        "numero": x.numero,
        "type": x.type,
        "statut": x.statut,
        "motif": x.motif,
        "plaignant": nom(x.plaignant_org_id),
        "plaignant_org_id": str(x.plaignant_org_id),
        "defendeur": nom(x.defendeur_org_id),
        "defendeur_org_id": str(x.defendeur_org_id) if x.defendeur_org_id else None,
        "contrat": {"id": str(contrat.id), "numero": contrat.numero, "escrow_etat": contrat.escrow_etat}
        if contrat
        else None,
        "lot": service_lots_code(session, x.lot_id),
        "decision": x.decision,
        "cree_le": x.cree_le,
        "clos_le": x.clos_le,
    }
    if details:
        sortie |= {"description": x.description, "echanges": x.echanges, "motivation": x.motivation}
    return sortie


def service_lots_code(session: Session, lot_id) -> str | None:
    from app.modeles import Lot

    lot = session.get(Lot, lot_id) if lot_id else None
    return lot.code if lot else None


def _litige_visible(session: Session, ctx: Contexte, litige_id: uuid.UUID) -> Litige:
    x = session.get(Litige, litige_id)
    if x is None:
        raise introuvable("Litige")
    org = ctx.utilisateur.organisation_id
    if not (ctx.roles.intersection(ARBITRES) or org in (x.plaignant_org_id, x.defendeur_org_id)):
        raise interdit("Vous n'êtes pas partie à ce litige")
    return x


@routeur.post("/litiges", status_code=201, summary="Ouvrir un litige ou une réclamation")
def ouvrir_litige(
    donnees: LitigeEntree,
    request: Request,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    org = ctx.utilisateur.organisation_id
    if org is None:
        raise interdit("Utilisateur sans organisation")
    defendeur, contrat_id, lot_id = donnees.defendeur_org_id, None, None
    if donnees.contrat_id:
        c = session.get(Contrat, donnees.contrat_id)
        if c is None or org not in (c.vendeur_org_id, c.acheteur_org_id):
            raise interdit("Vous n'êtes pas partie à ce contrat")
        contrat_id, lot_id = c.id, c.lot_id
        defendeur = c.acheteur_org_id if org == c.vendeur_org_id else c.vendeur_org_id
    elif donnees.lot:
        lot = service_lots.lot_par_code_ou_id(session, donnees.lot)
        lot_id = lot.id
        if defendeur is None and lot.proprietaire_org_id != org:
            defendeur = lot.proprietaire_org_id
    if donnees.type == "litige" and defendeur is None:
        raise ErreurMetier(
            422, "defendeur_requis", "Un litige oppose deux acteurs : précisez le contrat ou l'autre partie"
        )
    if defendeur == org:
        raise ErreurMetier(422, "defendeur_invalide", "Vous ne pouvez pas ouvrir un litige contre vous-même")
    x = Litige(
        numero=f"LIT-{datetime.now(UTC):%Y}-{secrets.token_hex(3).upper()}",
        type=donnees.type,
        plaignant_org_id=org,
        defendeur_org_id=defendeur,
        contrat_id=contrat_id,
        lot_id=lot_id,
        motif=donnees.motif,
        description=donnees.description,
        echanges=[],
        cree_par=ctx.utilisateur.id,
    )
    session.add(x)
    session.flush()
    notifier_organisations(
        session,
        [defendeur] if defendeur else [],
        type_="litige",
        titre=f"{donnees.type.capitalize()} {x.numero} ouvert contre vous",
        contenu=f"Motif : {donnees.motif}. {donnees.description[:200]}",
        lien=f"/litiges/{x.id}",
        objet_id=str(x.id),
    )
    journaliser(
        session, "litige_ouvert", ctx.utilisateur, "litige", x.id, {"numero": x.numero}, ip_client(request)
    )
    return _sortie_litige(session, x, details=True)


@routeur.get("/litiges", summary="Mes litiges (tous pour l'arbitre : administration, institution)")
def lister_litiges(
    statut: str | None = None,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    q = select(Litige).order_by(Litige.cree_le.desc()).limit(200)
    if not ctx.roles.intersection(ARBITRES):
        org = ctx.utilisateur.organisation_id
        q = q.where(or_(Litige.plaignant_org_id == org, Litige.defendeur_org_id == org))
    if statut:
        q = q.where(Litige.statut == statut)
    return [_sortie_litige(session, x) for x in session.scalars(q).all()]


@routeur.get("/litiges/{litige_id}", summary="Détail d'un litige et échanges")
def detail_litige(
    litige_id: uuid.UUID,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    x = _litige_visible(session, ctx, litige_id)
    return _sortie_litige(session, x, details=True) | {
        "peut_arbitrer": bool(ctx.roles.intersection(ARBITRES))
    }


@routeur.post("/litiges/{litige_id}/messages", summary="Ajouter un échange (parties ou arbitre)")
def echanger(
    litige_id: uuid.UUID,
    donnees: MessageLitige,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    x = _litige_visible(session, ctx, litige_id)
    if x.statut in ("resolu", "rejete"):
        raise ErreurMetier(409, "litige_clos", "Ce litige est clos")
    x.echanges = [
        *x.echanges,
        {
            "auteur": ctx.utilisateur.nom,
            "organisation": ctx.utilisateur.organisation.nom if ctx.utilisateur.organisation else None,
            "arbitre": bool(ctx.roles.intersection(ARBITRES)),
            "texte": donnees.texte,
            "le": datetime.now(UTC).isoformat(),
        },
    ]
    autres = {x.plaignant_org_id, x.defendeur_org_id} - {ctx.utilisateur.organisation_id}
    notifier_organisations(
        session,
        autres,
        type_="litige",
        titre=f"Nouvel échange sur {x.numero}",
        contenu=donnees.texte[:200],
        lien=f"/litiges/{x.id}",
        objet_id=str(x.id),
    )
    return _sortie_litige(session, x, details=True)


@routeur.post("/litiges/{litige_id}/instruire", summary="Prendre le litige en instruction (arbitre)")
def instruire(
    litige_id: uuid.UUID,
    ctx: Contexte = Depends(exiger_roles(*ARBITRES)),
    session: Session = Depends(obtenir_session),
):
    x = _litige_visible(session, ctx, litige_id)
    if x.statut != "ouvert":
        raise ErreurMetier(409, "transition_invalide", f"Litige {x.statut} : instruction impossible")
    x.statut, x.arbitre_id = "en_instruction", ctx.utilisateur.id
    journaliser(session, "litige_instruit", ctx.utilisateur, "litige", x.id)
    return _sortie_litige(session, x, details=True)


@routeur.post(
    "/litiges/{litige_id}/decider", summary="Trancher le litige (arbitre) : décision motivée notifiée"
)
def decider(
    litige_id: uuid.UUID,
    donnees: DecisionEntree,
    request: Request,
    ctx: Contexte = Depends(exiger_roles(*ARBITRES)),
    session: Session = Depends(obtenir_session),
):
    x = _litige_visible(session, ctx, litige_id)
    if x.statut != "en_instruction":
        raise ErreurMetier(409, "transition_invalide", "Le litige doit d'abord être pris en instruction")
    x.statut = "rejete" if donnees.decision == "rejete" else "resolu"
    x.decision, x.motivation, x.clos_le = donnees.decision, donnees.motivation, datetime.now(UTC)
    x.arbitre_id = ctx.utilisateur.id
    suite = None
    contrat = session.get(Contrat, x.contrat_id) if x.contrat_id else None
    if contrat and contrat.escrow_etat == "depose" and donnees.decision == "en_faveur_plaignant":
        suite = (
            "Fonds en séquestre : l'acheteur peut demander le remboursement à l'échéance si la livraison n'est pas "
            "validée (règle appliquée par le contrat Sequestre)."
            if x.plaignant_org_id == contrat.acheteur_org_id
            else "Fonds en séquestre : ils seront versés au vendeur dès la livraison validée."
        )
    notifier_organisations(
        session,
        {x.plaignant_org_id, x.defendeur_org_id},
        type_="litige",
        titre=f"Décision sur {x.numero} : {donnees.decision.replace('_', ' ')}",
        contenu=donnees.motivation[:300] + (f" {suite}" if suite else ""),
        lien=f"/litiges/{x.id}",
        objet_id=str(x.id),
        sms=True,
    )
    journaliser(
        session,
        "litige_decide",
        ctx.utilisateur,
        "litige",
        x.id,
        {"decision": donnees.decision},
        ip_client(request),
    )
    return _sortie_litige(session, x, details=True) | {"suite_sequestre": suite}


@routeur.post(
    "/contrats/{contrat_id}/rembourser", summary="Rembourser le séquestre à l'acheteur après l'échéance"
)
def rembourser(
    contrat_id: uuid.UUID,
    request: Request,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    c = session.get(Contrat, contrat_id)
    if c is None:
        raise introuvable("Contrat")
    org = ctx.utilisateur.organisation
    if org is None:
        raise interdit("Utilisateur sans organisation")
    c = _chaine(lambda: service_contrats.rembourser(session, _client(), c, org))
    journaliser(session, "sequestre_rembourse", ctx.utilisateur, "contrat", c.id, {}, ip_client(request))
    return {"statut": c.statut, "escrow_etat": c.escrow_etat, "tx": c.liberation_tx}


# --- Consentements : vue d'ensemble et retrait (A16.6) ----------------------------------------------------


@routeur.get("/admin/consentements", summary="Tous les consentements de partage de données (admin, auditeur)")
def consentements(
    actifs: bool = False,
    _: Contexte = Depends(exiger_roles("admin", "auditeur")),
    session: Session = Depends(obtenir_session),
):
    q = select(Consentement).order_by(Consentement.accorde_le.desc()).limit(500)
    if actifs:
        q = q.where(Consentement.retire_le.is_(None))
    nom = lambda oid: session.get(Organisation, oid).nom  # noqa: E731
    lignes = session.scalars(q).all()
    return {
        "actifs": session.scalar(select(func.count()).where(Consentement.retire_le.is_(None))),
        "retires": session.scalar(select(func.count()).where(Consentement.retire_le.is_not(None))),
        "consentements": [
            {
                "id": str(c.id),
                "producteur": nom(c.producteur_org_id),
                "beneficiaire": nom(c.beneficiaire_org_id),
                "portee": c.portee,
                "accorde_le": c.accorde_le,
                "retire_le": c.retire_le,
                "actif": c.retire_le is None,
            }
            for c in lignes
        ],
    }


@routeur.post(
    "/admin/consentements/{consentement_id}/retirer",
    summary="Retirer un consentement à la demande du producteur (admin) : accès coupé immédiatement",
)
def retirer_consentement(
    consentement_id: uuid.UUID,
    request: Request,
    ctx: Contexte = Depends(exiger_roles("admin")),
    session: Session = Depends(obtenir_session),
):
    c = session.get(Consentement, consentement_id)
    if c is None:
        raise introuvable("Consentement")
    if c.retire_le is not None:
        raise ErreurMetier(409, "deja_retire", "Consentement déjà retiré")
    c.retire_le = datetime.now(UTC)
    notifier_organisations(
        session,
        [c.producteur_org_id, c.beneficiaire_org_id],
        type_="consentement",
        titre="Consentement retiré",
        contenu=f"Le partage « {c.portee} » a été retiré par l'administration à la demande du producteur.",
        lien="/financement",
        objet_id=str(c.id),
    )
    journaliser(
        session, "consentement_retire_admin", ctx.utilisateur, "consentement", c.id, {}, ip_client(request)
    )
    return {"actif": False, "retire_le": c.retire_le}


@routeur.get(
    "/admin/statistiques", summary="Vue d'ensemble de la console (utilisateurs, rôles, litiges, nœuds)"
)
def statistiques(
    _: Contexte = Depends(exiger_roles("admin", "auditeur")), session: Session = Depends(obtenir_session)
):
    return {
        "utilisateurs": session.scalar(select(func.count()).select_from(Utilisateur)),
        "utilisateurs_actifs": session.scalar(select(func.count()).where(Utilisateur.actif.is_(True))),
        "organisations": session.scalar(select(func.count()).select_from(Organisation)),
        "litiges_ouverts": session.scalar(
            select(func.count()).where(Litige.statut.in_(("ouvert", "en_instruction")))
        ),
        "noeuds_actifs": session.scalar(select(func.count()).where(Noeud.actif.is_(True))),
        "consentements_actifs": session.scalar(select(func.count()).where(Consentement.retire_le.is_(None))),
    }
