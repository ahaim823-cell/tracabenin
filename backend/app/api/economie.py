"""Valeur économique (§10, §11, A9.8, A19.2) : annuaire, annonces, enchères, mise en relation, contrats signés,
séquestre sur la blockchain, commandes et factures, paiements mobile money [SIMULÉ] avec webhook signé, prix de
référence, consentements, profil financier, crédits, assurance indicielle [SIMULÉ], subventions, simulateur."""

import uuid
from datetime import date, datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import Contexte, contexte_courant, exiger_roles, ip_client
from app.blockchain.client import BlockchainIndisponible, client_partage
from app.blockchain.service import integrite_locale
from app.core.erreurs import ErreurMetier, interdit, introuvable
from app.db import obtenir_session
from app.economie import contrats as service_contrats
from app.economie import finance, marche, paiements
from app.economie.regles import valeur_captee
from app.modeles import (
    Annonce,
    Commande,
    Consentement,
    Contrat,
    Credit,
    Facture,
    Lot,
    OffreEnchere,
    Organisation,
    Paiement,
    PoliceAssurance,
    Subvention,
    Transfert,
)
from app.services import lots as service_lots
from app.services.journal import journaliser

routeur = APIRouter(tags=["Place de marché et financement"])

Filiere = Literal["anacarde", "ananas", "soja", "karite"]
ROLES_MARCHE = ("producteur", "gestionnaire_org", "acheteur", "agent_terrain")


def _org(ctx: Contexte) -> Organisation:
    if ctx.utilisateur.organisation is None:
        raise interdit("Utilisateur sans organisation")
    return ctx.utilisateur.organisation


def _client():
    return client_partage()


def _nom(session: Session, org_id) -> str | None:
    return session.get(Organisation, org_id).nom if org_id else None


# --- Annuaire et annonces (A10.1-A10.3, A10.5) ---------------------------------------------------------------------


@routeur.get(
    "/annuaire", summary="Annuaire des vendeurs : filière, grade, certification, région, volume disponible"
)
def annuaire(
    filiere: Filiere | None = None,
    grade: Literal["A", "B", "C"] | None = None,
    certification: str | None = None,
    region: str | None = None,
    volume_min: float | None = Query(None, ge=0),
    _: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    return marche.annuaire(
        session,
        filiere=filiere,
        grade=grade,
        certification=certification,
        region=region,
        volume_min=volume_min,
    )


class AnnonceEntree(BaseModel):
    type: Literal["offre", "demande"]
    filiere: Filiere
    lot: str | None = Field(None, description="Code du lot mis en vente (offre)")
    quantite_kg: float = Field(gt=0)
    prix_fcfa_kg: float = Field(gt=0)
    grade_min: Literal["A", "B", "C"] | None = None
    certifications: list[str] = []
    description: str | None = Field(None, max_length=1000)
    enchere: bool = False
    date_fin: datetime | None = None
    prix_reserve: float | None = Field(None, gt=0)


def _sortie_annonce(session: Session, a: Annonce, details: bool = False) -> dict:
    lot = session.get(Lot, a.lot_id) if a.lot_id else None
    meilleure = marche.meilleure_offre(session, a) if a.enchere else None
    d = {
        "id": str(a.id),
        "type": a.type,
        "filiere": a.filiere,
        "lot": lot.code if lot else None,
        "grade": lot.grade if lot else a.grade_min,
        "quantite_kg": a.quantite_kg,
        "prix_fcfa_kg": a.prix_fcfa_kg,
        "grade_min": a.grade_min,
        "certifications": a.certifications,
        "commune": a.commune,
        "departement": a.departement,
        "description": a.description,
        "auteur": _nom(session, a.auteur_org_id),
        "auteur_org_id": str(a.auteur_org_id),
        "statut": a.statut,
        "enchere": a.enchere,
        "date_fin": a.date_fin,
        "prix_reserve_atteint": (meilleure.montant_fcfa_kg >= a.prix_reserve)
        if meilleure and a.prix_reserve
        else (None if a.prix_reserve else bool(meilleure)),
        "meilleure_offre_fcfa_kg": meilleure.montant_fcfa_kg if meilleure else None,
        "cree_le": a.cree_le,
    }
    if details:
        if lot is not None:
            d["lot_detail"] = {
                "code": lot.code,
                "statut": lot.statut,
                "quantite_kg": lot.quantite_kg_courante,
                "grade": lot.grade,
                "communes": sorted(
                    {o["commune"] for o in service_lots.origine_parcellaire(session, lot) if o["commune"]}
                ),
                "chaine_integre": integrite_locale(session, lot),
            }
        d["offres_enchere"] = [
            {
                "auteur": _nom(session, o.auteur_org_id),
                "montant_fcfa_kg": o.montant_fcfa_kg,
                "cree_le": o.cree_le,
            }
            for o in session.scalars(
                select(OffreEnchere)
                .where(OffreEnchere.annonce_id == a.id)
                .order_by(OffreEnchere.montant_fcfa_kg.desc())
            ).all()
        ]
        d["correspondances"] = [
            {**_sortie_annonce(session, r["annonce"]), "score": r["score"], "criteres": r["criteres"]}
            for r in marche.correspondances(session, a)
        ]
    return d


@routeur.post("/annonces", status_code=201, summary="Publier une offre de vente (lot) ou une demande d'achat")
def creer_annonce(
    donnees: AnnonceEntree,
    request: Request,
    ctx: Contexte = Depends(exiger_roles(*ROLES_MARCHE)),
    session: Session = Depends(obtenir_session),
):
    org = _org(ctx)
    lot = service_lots.lot_par_code_ou_id(session, donnees.lot) if donnees.lot else None
    a = marche.creer_annonce(session, org, donnees.model_dump(), lot)
    journaliser(
        session, "annonce_creee", ctx.utilisateur, "annonce", a.id, {"type": a.type}, ip_client(request)
    )
    return _sortie_annonce(session, a, details=True)


@routeur.get("/annonces", summary="Annonces (filtres : type, filière, statut, les miennes)")
def lister_annonces(
    type: Literal["offre", "demande"] | None = None,
    filiere: Filiere | None = None,
    statut: Literal["ouverte", "attribuee", "close"] | None = "ouverte",
    lot: str | None = None,
    mes: bool = False,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    q = select(Annonce).order_by(Annonce.cree_le.desc())
    if type:
        q = q.where(Annonce.type == type)
    if filiere:
        q = q.where(Annonce.filiere == filiere)
    if statut:
        q = q.where(Annonce.statut == statut)
    if lot:
        q = q.join(Lot, Lot.id == Annonce.lot_id).where(Lot.code == lot.strip().upper())
    if mes:
        q = q.where(Annonce.auteur_org_id == ctx.utilisateur.organisation_id)
    return [_sortie_annonce(session, a) for a in session.scalars(q.limit(200)).all()]


def _annonce(session: Session, annonce_id: uuid.UUID) -> Annonce:
    a = session.get(Annonce, annonce_id)
    if a is None:
        raise introuvable("Annonce")
    return a


@routeur.get("/annonces/{annonce_id}", summary="Détail d'une annonce, offres d'enchère et correspondances")
def detail_annonce(
    annonce_id: uuid.UUID,
    _: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    return _sortie_annonce(session, _annonce(session, annonce_id), details=True)


class Enchere(BaseModel):
    montant_fcfa_kg: float = Field(gt=0)


@routeur.post("/annonces/{annonce_id}/encheres", status_code=201, summary="Enchérir (prix par kg)")
def encherir(
    annonce_id: uuid.UUID,
    donnees: Enchere,
    request: Request,
    ctx: Contexte = Depends(exiger_roles("acheteur", "gestionnaire_org")),
    session: Session = Depends(obtenir_session),
):
    o = marche.encherir(session, _annonce(session, annonce_id), _org(ctx), donnees.montant_fcfa_kg)
    journaliser(
        session,
        "enchere",
        ctx.utilisateur,
        "annonce",
        annonce_id,
        {"montant": o.montant_fcfa_kg},
        ip_client(request),
    )
    return _sortie_annonce(session, _annonce(session, annonce_id), details=True)


@routeur.post(
    "/annonces/{annonce_id}/cloturer", summary="Clôturer l'enchère échue : contrat proposé au gagnant"
)
def cloturer(
    annonce_id: uuid.UUID,
    request: Request,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    a = _annonce(session, annonce_id)
    if "admin" not in ctx.roles and ctx.utilisateur.organisation_id != a.auteur_org_id:
        raise interdit("Seul le vendeur clôture son enchère")
    c = marche.cloturer_enchere(session, a)
    journaliser(
        session,
        "enchere_cloturee",
        ctx.utilisateur,
        "annonce",
        a.id,
        {"contrat": c.numero if c else None},
        ip_client(request),
    )
    return {"annonce": _sortie_annonce(session, a), "contrat_id": str(c.id) if c else None}


@routeur.post("/annonces/{annonce_id}/fermer", summary="Retirer une annonce")
def fermer(
    annonce_id: uuid.UUID,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    a = _annonce(session, annonce_id)
    if "admin" not in ctx.roles and ctx.utilisateur.organisation_id != a.auteur_org_id:
        raise interdit("Seul l'auteur retire son annonce")
    if a.statut != "ouverte":
        raise ErreurMetier(409, "annonce_fermee", "Annonce déjà fermée")
    a.statut = "close"
    return _sortie_annonce(session, a)


@routeur.get(
    "/prix", summary="Prix de référence bord-champ [DÉMO] et prix observés sur la plateforme (A10.9)"
)
def prix(
    filiere: Filiere,
    mois: int = Query(36, ge=6, le=120),
    _: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    return marche.prix(session, filiere, mois)


# --- Contrats, commandes, factures, séquestre (A10.4, A10.6, A10.8) -----------------------------------------------


class ContratEntree(BaseModel):
    annonce_id: uuid.UUID | None = None
    lot: str | None = None
    contrepartie_org_id: uuid.UUID | None = Field(None, description="Sans annonce : l'autre partie")
    role: Literal["vendeur", "acheteur"] | None = Field(None, description="Sans annonce : mon rôle")
    quantite_kg: float | None = Field(None, gt=0)
    prix_fcfa_kg: float | None = Field(None, gt=0)
    mode_paiement: Literal["sequestre", "mobile_money", "virement"] = "mobile_money"
    incoterm: str = Field("FCA", max_length=10)
    date_livraison: date | None = None
    lieu_livraison: str | None = Field(None, max_length=200)


def _sortie_contrat(session: Session, c: Contrat, details: bool = False) -> dict:
    lot = session.get(Lot, c.lot_id) if c.lot_id else None
    d = {
        "id": str(c.id),
        "numero": c.numero,
        "vendeur": _nom(session, c.vendeur_org_id),
        "vendeur_org_id": str(c.vendeur_org_id),
        "acheteur": _nom(session, c.acheteur_org_id),
        "acheteur_org_id": str(c.acheteur_org_id),
        "lot": lot.code if lot else None,
        "filiere": c.filiere,
        "quantite_kg": c.quantite_kg,
        "prix_fcfa_kg": c.prix_fcfa_kg,
        "montant_fcfa": c.montant_fcfa,
        "conditions": c.conditions,
        "statut": c.statut,
        "signe_vendeur": bool(c.signature_vendeur),
        "signe_acheteur": bool(c.signature_acheteur),
        "escrow_etat": c.escrow_etat,
        "escrow_tx": c.escrow_tx,
        "liberation_tx": c.liberation_tx,
        "signe_le": c.signe_le,
        "cree_le": c.cree_le,
    }
    if details:
        d["signatures_valides"] = service_contrats.signatures_valides(session, c)
        d["message_signe"] = c.message_signe
        commande = session.scalar(select(Commande).where(Commande.contrat_id == c.id))
        facture = service_contrats.facture_de(session, c)
        d["commande"] = {"statut": commande.statut} if commande else None
        d["facture"] = (
            {
                "id": str(facture.id),
                "numero": facture.numero,
                "montant_fcfa": facture.montant_fcfa,
                "echeance": facture.echeance,
                "statut": facture.statut,
                "pdf": f"/api/v1/factures/{facture.id}.pdf",
            }
            if facture
            else None
        )
        ids = [str(c.id)] + ([str(facture.id)] if facture else [])
        d["paiements"] = [
            _sortie_paiement(session, p)
            for p in session.scalars(
                select(Paiement).where(Paiement.objet_id.in_(ids)).order_by(Paiement.cree_le)
            ).all()
        ]
        d["livraison_en_attente"] = (
            lot is not None
            and session.scalar(
                select(Transfert.id).where(
                    Transfert.lot_id == lot.id,
                    Transfert.statut == "en_attente",
                    Transfert.vers_org_id == c.acheteur_org_id,
                )
            )
            is not None
        )
        try:
            d["sequestre"] = service_contrats.etat_sequestre(session, _client(), c)
        except Exception:  # noqa: BLE001 — l'état on-chain est informatif ; la page reste lisible sans nœud
            d["sequestre"] = None
    return d


def _contrat(session: Session, ctx: Contexte, contrat_id: uuid.UUID) -> Contrat:
    c = session.get(Contrat, contrat_id)
    if c is None:
        raise introuvable("Contrat")
    if not ctx.a_role("auditeur") and ctx.utilisateur.organisation_id not in (
        c.vendeur_org_id,
        c.acheteur_org_id,
    ):
        raise interdit("Contrat d'autres organisations")
    return c


@routeur.post("/contrats", status_code=201, summary="Proposer un contrat (signé par le proposant)")
def proposer_contrat(
    donnees: ContratEntree,
    request: Request,
    ctx: Contexte = Depends(exiger_roles(*ROLES_MARCHE)),
    session: Session = Depends(obtenir_session),
):
    org = _org(ctx)
    annonce = _annonce(session, donnees.annonce_id) if donnees.annonce_id else None
    lot = service_lots.lot_par_code_ou_id(session, donnees.lot) if donnees.lot else None
    if annonce is not None:
        if annonce.statut != "ouverte":
            raise ErreurMetier(409, "annonce_fermee", "Annonce fermée")
        if annonce.enchere:
            raise ErreurMetier(
                409, "enchere", "Annonce aux enchères : enchérissez, le contrat suit la clôture"
            )
        auteur = session.get(Organisation, annonce.auteur_org_id)
        if annonce.type == "offre":
            vendeur, acheteur = auteur, org
            lot = session.get(Lot, annonce.lot_id) if annonce.lot_id else lot
        else:
            vendeur, acheteur = org, auteur
        filiere = annonce.filiere
        quantite = donnees.quantite_kg or annonce.quantite_kg
        prix_kg = donnees.prix_fcfa_kg or annonce.prix_fcfa_kg
    else:
        if not (
            donnees.contrepartie_org_id and donnees.role and donnees.quantite_kg and donnees.prix_fcfa_kg
        ):
            raise ErreurMetier(422, "champs", "Sans annonce : contrepartie, rôle, quantité et prix requis")
        autre = session.get(Organisation, donnees.contrepartie_org_id)
        if autre is None:
            raise introuvable("Organisation")
        vendeur, acheteur = (org, autre) if donnees.role == "vendeur" else (autre, org)
        if lot is None:
            raise ErreurMetier(422, "lot_requis", "Indiquez le lot vendu")
        filiere, quantite, prix_kg = lot.filiere, donnees.quantite_kg, donnees.prix_fcfa_kg
    conditions = {
        "mode_paiement": donnees.mode_paiement,
        "incoterm": donnees.incoterm,
        "date_livraison": donnees.date_livraison.isoformat() if donnees.date_livraison else None,
        "lieu_livraison": donnees.lieu_livraison,
    }
    c = service_contrats.proposer(
        session, org, vendeur=vendeur, acheteur=acheteur, filiere=filiere, quantite_kg=quantite, prix_fcfa_kg=prix_kg,
        conditions=conditions, lot=lot, annonce=annonce,
    )  # fmt: skip
    journaliser(
        session, "contrat_propose", ctx.utilisateur, "contrat", c.id, {"numero": c.numero}, ip_client(request)
    )
    return _sortie_contrat(session, c, details=True)


@routeur.get("/contrats", summary="Mes contrats (vendeur ou acheteur)")
def lister_contrats(ctx: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)):
    org = ctx.utilisateur.organisation_id
    q = select(Contrat).order_by(Contrat.cree_le.desc())
    if not ctx.a_role("auditeur"):
        q = q.where(or_(Contrat.vendeur_org_id == org, Contrat.acheteur_org_id == org))
    return [_sortie_contrat(session, c) for c in session.scalars(q.limit(200)).all()]


@routeur.get(
    "/contrats/{contrat_id}", summary="Contrat : signatures, commande, facture, paiements, séquestre"
)
def detail_contrat(
    contrat_id: uuid.UUID,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    return _sortie_contrat(session, _contrat(session, ctx, contrat_id), details=True)


@routeur.post(
    "/contrats/{contrat_id}/signer", summary="Signer le contrat (ECDSA) ; commande et facture créées"
)
def signer(
    contrat_id: uuid.UUID,
    request: Request,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    c = service_contrats.signer_contrat(session, _contrat(session, ctx, contrat_id), _org(ctx))
    journaliser(
        session, "contrat_signe", ctx.utilisateur, "contrat", c.id, {"statut": c.statut}, ip_client(request)
    )
    return _sortie_contrat(session, c, details=True)


@routeur.post("/contrats/{contrat_id}/annuler", summary="Annuler un contrat non encore signé")
def annuler(
    contrat_id: uuid.UUID,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    c = _contrat(session, ctx, contrat_id)
    if c.statut != "propose":
        raise ErreurMetier(
            409, "contrat_signe", "Un contrat signé ne s'annule pas unilatéralement (litige : P6)"
        )
    c.statut = "annule"
    return _sortie_contrat(session, c)


@routeur.post(
    "/contrats/{contrat_id}/sequestre", summary="Acheteur : déposer les fonds dans le contrat Sequestre"
)
def sequestre(
    contrat_id: uuid.UUID,
    request: Request,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    c = _contrat(session, ctx, contrat_id)
    try:
        service_contrats.deposer_sequestre(session, _client(), c, _org(ctx))
    except BlockchainIndisponible as e:
        raise ErreurMetier(503, "blockchain_indisponible", str(e)) from e
    journaliser(
        session, "sequestre_depose", ctx.utilisateur, "contrat", c.id, {"tx": c.escrow_tx}, ip_client(request)
    )
    return _sortie_contrat(session, c, details=True)


@routeur.post(
    "/contrats/{contrat_id}/livraison",
    summary="Vendeur : déclarer la livraison (transfert de propriété proposé)",
)
def livraison(
    contrat_id: uuid.UUID,
    request: Request,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    c = _contrat(session, ctx, contrat_id)
    service_contrats.declarer_livraison(session, c, _org(ctx))
    journaliser(session, "livraison_declaree", ctx.utilisateur, "contrat", c.id, None, ip_client(request))
    return _sortie_contrat(session, c, details=True)


@routeur.post(
    "/contrats/{contrat_id}/reception",
    summary="Acheteur : réceptionner (transferts signés, livraison ancrée)",
)
def reception(
    contrat_id: uuid.UUID,
    request: Request,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    c = _contrat(session, ctx, contrat_id)
    evt = service_contrats.confirmer_reception(session, c, _org(ctx), ctx.utilisateur)
    journaliser(
        session,
        "livraison_receptionnee",
        ctx.utilisateur,
        "contrat",
        c.id,
        {"evenement": evt.sequence},
        ip_client(request),
    )
    return _sortie_contrat(session, c, details=True)


@routeur.post(
    "/contrats/{contrat_id}/liberer",
    summary="Libérer le séquestre (vérifié sur la chaîne : livraison validée)",
)
def liberer(
    contrat_id: uuid.UUID,
    request: Request,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    c = _contrat(session, ctx, contrat_id)
    try:
        service_contrats.liberer(session, _client(), c)
    except BlockchainIndisponible as e:
        raise ErreurMetier(503, "blockchain_indisponible", str(e)) from e
    journaliser(
        session,
        "sequestre_libere",
        ctx.utilisateur,
        "contrat",
        c.id,
        {"tx": c.liberation_tx},
        ip_client(request),
    )
    return _sortie_contrat(session, c, details=True)


@routeur.get("/factures/{facture_id}.pdf", summary="Facture PDF")
def facture_pdf(
    facture_id: uuid.UUID,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    f = session.get(Facture, facture_id)
    if f is None:
        raise introuvable("Facture")
    _contrat(session, ctx, session.get(Commande, f.commande_id).contrat_id)
    return Response(
        service_contrats.pdf_facture(session, f),
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="facture_{f.numero}.pdf"'},
    )


# --- Paiements [SIMULÉ] (A10.7) ------------------------------------------------------------------------------------


def _sortie_paiement(session: Session, p: Paiement) -> dict:
    return {
        "id": str(p.id),
        "reference": p.reference,
        "objet_type": p.objet_type,
        "objet_id": p.objet_id,
        "canal": p.canal,
        "canal_libelle": paiements.CANAUX[p.canal],
        "montant_fcfa": p.montant_fcfa,
        "telephone": p.telephone_masque,
        "statut": p.statut,
        "motif_echec": p.motif_echec,
        "payeur": _nom(session, p.payeur_org_id),
        "beneficiaire": _nom(session, p.beneficiaire_org_id),
        "simule": p.simule,
        "cree_le": p.cree_le,
        "maj_le": p.maj_le,
    }


class PaiementEntree(BaseModel):
    objet_type: Literal["facture", "remboursement"]
    objet_id: uuid.UUID
    canal: Literal["mtn", "moov", "celtiis", "virement"]
    telephone: str | None = Field(None, pattern=r"^\+?\d{8,15}$")
    montant_fcfa: float | None = Field(None, gt=0, description="Remboursement : montant versé")


@routeur.post(
    "/paiements", status_code=201, summary="Payer une facture ou rembourser un crédit (mobile money SIMULÉ)"
)
def payer(
    donnees: PaiementEntree,
    request: Request,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    org = _org(ctx)
    if donnees.objet_type == "facture":
        f = session.get(Facture, donnees.objet_id)
        if f is None:
            raise introuvable("Facture")
        c = session.get(Contrat, session.get(Commande, f.commande_id).contrat_id)
        if org.id != c.acheteur_org_id:
            raise interdit("Seul l'acheteur paie la facture")
        if f.statut == "payee":
            raise ErreurMetier(409, "deja_payee", "Facture déjà payée")
        if c.conditions.get("mode_paiement") == "sequestre":
            raise ErreurMetier(409, "sequestre", "Ce contrat est payé par séquestre")
        montant, beneficiaire = f.montant_fcfa, c.vendeur_org_id
    else:
        cr = session.get(Credit, donnees.objet_id)
        if cr is None:
            raise introuvable("Crédit")
        if org.id != cr.demandeur_org_id:
            raise interdit("Seul l'emprunteur rembourse")
        if cr.statut != "accorde":
            raise ErreurMetier(409, "credit_statut", f"Crédit {cr.statut}")
        if not donnees.montant_fcfa:
            raise ErreurMetier(422, "montant", "Indiquez le montant du remboursement")
        montant, beneficiaire = donnees.montant_fcfa, cr.financeur_org_id
    p = paiements.creer(
        session,
        objet_type=donnees.objet_type,
        objet_id=donnees.objet_id,
        canal=donnees.canal,
        montant_fcfa=montant,
        payeur_org_id=org.id,
        beneficiaire_org_id=beneficiaire,
        telephone=donnees.telephone,
    )
    journaliser(
        session, "paiement_cree", ctx.utilisateur, "paiement", p.id, {"canal": p.canal}, ip_client(request)
    )
    return _sortie_paiement(session, p)


@routeur.post(
    "/paiements/webhook-simule",
    summary="Notification de l'opérateur (signature HMAC-SHA256 dans X-Signature)",
)
async def webhook(request: Request, session: Session = Depends(obtenir_session)):
    corps = await request.body()
    return paiements.traiter_notification(session, corps, request.headers.get("x-signature"))


class IssueOperateur(BaseModel):
    issue: Literal["succes", "echec"] = "succes"
    motif: str | None = Field(None, max_length=200)


@routeur.post(
    "/simulateurs/paiements/{reference}", summary="SIMULÉ : l'opérateur confirme ou refuse le paiement"
)
def simuler_operateur(
    reference: str,
    donnees: IssueOperateur,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    p = session.scalar(select(Paiement).where(Paiement.reference == reference))
    if p is None:
        raise introuvable("Paiement")
    if "admin" not in ctx.roles and ctx.utilisateur.organisation_id not in (
        p.payeur_org_id,
        p.beneficiaire_org_id,
    ):
        raise interdit("Paiement d'autres organisations")
    resultat = paiements.simuler_operateur(session, reference, donnees.issue, donnees.motif)
    return {**resultat, "paiement": _sortie_paiement(session, p)}


@routeur.get("/paiements", summary="Mes paiements (émis ou reçus)")
def mes_paiements(ctx: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)):
    org = ctx.utilisateur.organisation_id
    q = select(Paiement).order_by(Paiement.cree_le.desc())
    if not ctx.a_role("auditeur"):
        q = q.where(or_(Paiement.payeur_org_id == org, Paiement.beneficiaire_org_id == org))
    return [_sortie_paiement(session, p) for p in session.scalars(q.limit(200)).all()]


# --- Consentements et profil financier (A11.1, A11.2) ---------------------------------------------------------------


class ConsentementEntree(BaseModel):
    beneficiaire_org_id: uuid.UUID
    portee: Literal["score_credit", "donnees_production"]


def _sortie_consentement(session: Session, c: Consentement) -> dict:
    return {
        "id": str(c.id),
        "producteur": _nom(session, c.producteur_org_id),
        "beneficiaire": _nom(session, c.beneficiaire_org_id),
        "beneficiaire_org_id": str(c.beneficiaire_org_id),
        "portee": c.portee,
        "accorde_le": c.accorde_le,
        "retire_le": c.retire_le,
        "actif": c.retire_le is None,
    }


@routeur.get("/financeurs", summary="Banques et institutions de microfinance")
def financeurs(_: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)):
    return [
        {"id": str(o.id), "nom": o.nom, "commune": o.commune}
        for o in session.scalars(
            select(Organisation).where(Organisation.type_acteur == "banque").order_by(Organisation.nom)
        ).all()
    ]


@routeur.post(
    "/consentements", status_code=201, summary="Producteur : autoriser un financeur à consulter ses données"
)
def accorder_consentement(
    donnees: ConsentementEntree,
    request: Request,
    ctx: Contexte = Depends(exiger_roles("producteur", "gestionnaire_org")),
    session: Session = Depends(obtenir_session),
):
    beneficiaire = session.get(Organisation, donnees.beneficiaire_org_id)
    if beneficiaire is None:
        raise introuvable("Organisation")
    c = finance.accorder(session, _org(ctx), beneficiaire, donnees.portee)
    journaliser(
        session,
        "consentement_accorde",
        ctx.utilisateur,
        "consentement",
        c.id,
        {"portee": c.portee},
        ip_client(request),
    )
    return _sortie_consentement(session, c)


@routeur.get("/consentements", summary="Consentements donnés (producteur) ou reçus (financeur)")
def lister_consentements(
    ctx: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)
):
    org = ctx.utilisateur.organisation_id
    return [
        _sortie_consentement(session, c)
        for c in session.scalars(
            select(Consentement)
            .where(or_(Consentement.producteur_org_id == org, Consentement.beneficiaire_org_id == org))
            .order_by(Consentement.accorde_le.desc())
        ).all()
    ]


@routeur.post(
    "/consentements/{consentement_id}/retirer",
    summary="Retirer un consentement (accès révoqué immédiatement)",
)
def retirer_consentement(
    consentement_id: uuid.UUID,
    request: Request,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    c = session.get(Consentement, consentement_id)
    if c is None:
        raise introuvable("Consentement")
    finance.retirer(session, c, _org(ctx))
    journaliser(
        session, "consentement_retire", ctx.utilisateur, "consentement", c.id, None, ip_client(request)
    )
    return _sortie_consentement(session, c)


@routeur.get(
    "/finance/profil/{organisation_id}", summary="Profil financier depuis l'historique vérifié (consentement)"
)
def profil_financier(
    organisation_id: uuid.UUID,
    request: Request,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    org = session.get(Organisation, organisation_id)
    if org is None:
        raise introuvable("Organisation")
    soi = "admin" in ctx.roles or ctx.utilisateur.organisation_id == org.id
    viewer = ctx.utilisateur.organisation_id
    production = finance.acces_financeur(session, viewer, org.id, "donnees_production")
    score = finance.acces_financeur(session, viewer, org.id, "score_credit")
    if not (soi or production or score):
        raise interdit("Profil accessible au producteur, ou à un financeur avec son consentement actif")
    journaliser(
        session,
        "profil_financier_consulte",
        ctx.utilisateur,
        "organisation",
        org.id,
        None,
        ip_client(request),
    )
    return finance.profil(session, org, avec_score=soi or score)


# --- Crédits (A11.3, A11.4, A11.6) ----------------------------------------------------------------------------------


class CreditEntree(BaseModel):
    financeur_org_id: uuid.UUID
    type: Literal["microcredit", "prefinancement", "sur_contrat"]
    montant_fcfa: float = Field(gt=0)
    duree_mois: int = Field(ge=1, le=60)
    objet: str = Field(min_length=3, max_length=500)
    contrat_id: uuid.UUID | None = None


@routeur.post(
    "/credits",
    status_code=201,
    summary="Demander un microcrédit, un préfinancement ou un financement sur contrat",
)
def demander_credit(
    donnees: CreditEntree,
    request: Request,
    ctx: Contexte = Depends(exiger_roles("producteur", "gestionnaire_org")),
    session: Session = Depends(obtenir_session),
):
    financeur = session.get(Organisation, donnees.financeur_org_id)
    if financeur is None:
        raise introuvable("Financeur")
    contrat = session.get(Contrat, donnees.contrat_id) if donnees.contrat_id else None
    c = finance.demander_credit(
        session, _org(ctx), financeur, type_=donnees.type, montant=donnees.montant_fcfa, duree_mois=donnees.duree_mois,
        objet=donnees.objet, contrat=contrat,
    )  # fmt: skip
    journaliser(
        session,
        "credit_demande",
        ctx.utilisateur,
        "credit",
        c.id,
        {"montant": c.montant_fcfa},
        ip_client(request),
    )
    return finance.etat_credit(session, c)


@routeur.get("/credits", summary="Mes crédits (emprunteur ou financeur)")
def lister_credits(ctx: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)):
    org = ctx.utilisateur.organisation_id
    q = select(Credit).order_by(Credit.cree_le.desc())
    if "admin" not in ctx.roles:
        q = q.where(or_(Credit.demandeur_org_id == org, Credit.financeur_org_id == org))
    return [finance.etat_credit(session, c) for c in session.scalars(q.limit(200)).all()]


def _credit(session: Session, ctx: Contexte, credit_id: uuid.UUID) -> Credit:
    c = session.get(Credit, credit_id)
    if c is None:
        raise introuvable("Crédit")
    if "admin" not in ctx.roles and ctx.utilisateur.organisation_id not in (
        c.demandeur_org_id,
        c.financeur_org_id,
    ):
        raise interdit("Crédit d'autres organisations")
    return c


@routeur.get("/credits/{credit_id}", summary="Crédit et échéancier")
def detail_credit(
    credit_id: uuid.UUID,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    return finance.etat_credit(session, _credit(session, ctx, credit_id))


class DecisionCredit(BaseModel):
    accorde: bool
    taux_annuel: float | None = Field(None, ge=0, le=0.5)
    motif: str | None = Field(None, max_length=500)


@routeur.post(
    "/credits/{credit_id}/decision",
    summary="Financeur : accorder (échéancier, décaissement SIMULÉ) ou refuser",
)
def decider_credit(
    credit_id: uuid.UUID,
    donnees: DecisionCredit,
    request: Request,
    ctx: Contexte = Depends(exiger_roles("financeur")),
    session: Session = Depends(obtenir_session),
):
    c = finance.decider_credit(
        session,
        _credit(session, ctx, credit_id),
        _org(ctx),
        donnees.accorde,
        donnees.taux_annuel,
        donnees.motif,
    )
    journaliser(
        session, "credit_decide", ctx.utilisateur, "credit", c.id, {"statut": c.statut}, ip_client(request)
    )
    return finance.etat_credit(session, c)


@routeur.get("/finance/tableau", summary="Tableau de bord du financeur (A11.7)")
def tableau_financeur(
    ctx: Contexte = Depends(exiger_roles("financeur")), session: Session = Depends(obtenir_session)
):
    return finance.tableau_financeur(session, _org(ctx))


# --- Assurance indicielle (A11.5) -----------------------------------------------------------------------------------


class PoliceEntree(BaseModel):
    filiere: Filiere
    commune: str
    periode_debut: date
    periode_fin: date
    seuil_mm: float = Field(gt=0)
    indemnite_fcfa: float = Field(gt=0)


def _sortie_police(session: Session, p: PoliceAssurance) -> dict:
    from app.modeles import Declenchement

    d = session.scalar(select(Declenchement).where(Declenchement.police_id == p.id))
    fin_mesure = min(p.periode_fin, date.today())
    return {
        "id": str(p.id),
        "producteur": _nom(session, p.producteur_org_id),
        "filiere": p.filiere,
        "commune": p.commune,
        "indice": p.indice,
        "periode_debut": p.periode_debut,
        "periode_fin": p.periode_fin,
        "seuil_mm": p.seuil_mm,
        "indemnite_fcfa": p.indemnite_fcfa,
        "prime_fcfa": p.prime_fcfa,
        "statut": p.statut,
        "pluie_cumulee_mm": finance.pluie_cumulee(p.commune, p.periode_debut, fin_mesure)
        if fin_mesure >= p.periode_debut
        else 0.0,
        "declenchement": {"date": d.date, "valeur_indice": d.valeur_indice, "montant_fcfa": d.montant_fcfa}
        if d
        else None,
        "simule": True,
    }


@routeur.post(
    "/assurances", status_code=201, summary="Souscrire une assurance indicielle (pluie cumulée SIMULÉE)"
)
def souscrire(
    donnees: PoliceEntree,
    request: Request,
    ctx: Contexte = Depends(exiger_roles("producteur", "gestionnaire_org")),
    session: Session = Depends(obtenir_session),
):
    p = finance.souscrire(
        session, _org(ctx), filiere=donnees.filiere, commune=donnees.commune, debut=donnees.periode_debut,
        fin=donnees.periode_fin, seuil_mm=donnees.seuil_mm, indemnite=donnees.indemnite_fcfa,
    )  # fmt: skip
    journaliser(session, "assurance_souscrite", ctx.utilisateur, "police", p.id, None, ip_client(request))
    return _sortie_police(session, p)


@routeur.get(
    "/assurances", summary="Mes polices d'assurance (toutes pour l'administration et les financeurs)"
)
def lister_polices(ctx: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)):
    q = select(PoliceAssurance).order_by(PoliceAssurance.cree_le.desc())
    if not ctx.a_role("financeur", "auditeur"):
        q = q.where(PoliceAssurance.producteur_org_id == ctx.utilisateur.organisation_id)
    return [_sortie_police(session, p) for p in session.scalars(q.limit(200)).all()]


@routeur.post(
    "/assurances/evaluer", summary="Évaluer les polices échues : indemnité automatique sous le seuil"
)
def evaluer(
    aujourd_hui: date | None = None,
    _: Contexte = Depends(exiger_roles("financeur", "auditeur")),
    session: Session = Depends(obtenir_session),
):
    return finance.evaluer_polices(session, aujourd_hui)


# --- Subventions (A11.8) -----------------------------------------------------------------------------------------------


@routeur.get(
    "/subventions/programmes",
    summary="Programmes de démonstration (fictifs) et éligibilité de mon organisation",
)
def programmes(ctx: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)):
    org = ctx.utilisateur.organisation
    return [
        {
            "code": code,
            **p,
            "eligibilite": finance.eligibilite(session, org, code) if org else None,
            "demo": True,
        }
        for code, p in finance.PROGRAMMES.items()
    ]


def _sortie_subvention(session: Session, s: Subvention) -> dict:
    return {
        "id": str(s.id),
        "programme": s.programme,
        "programme_nom": finance.PROGRAMMES[s.programme]["nom"],
        "beneficiaire": _nom(session, s.beneficiaire_org_id),
        "montant_fcfa": s.montant_fcfa,
        "statut": s.statut,
        "criteres": s.criteres,
        "cree_le": s.cree_le,
    }


class SubventionEntree(BaseModel):
    programme: str


@routeur.post("/subventions", status_code=201, summary="Candidater (éligibilité contrôlée automatiquement)")
def candidater(
    donnees: SubventionEntree,
    request: Request,
    ctx: Contexte = Depends(exiger_roles("producteur", "gestionnaire_org")),
    session: Session = Depends(obtenir_session),
):
    s = finance.candidater(session, _org(ctx), donnees.programme)
    journaliser(
        session,
        "subvention_demandee",
        ctx.utilisateur,
        "subvention",
        s.id,
        {"statut": s.statut},
        ip_client(request),
    )
    return _sortie_subvention(session, s)


@routeur.get("/subventions", summary="Mes candidatures (toutes pour l'institution)")
def lister_subventions(
    ctx: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)
):
    q = select(Subvention).order_by(Subvention.cree_le.desc())
    if not ctx.a_role("auditeur"):
        q = q.where(Subvention.beneficiaire_org_id == ctx.utilisateur.organisation_id)
    return [_sortie_subvention(session, s) for s in session.scalars(q.limit(300)).all()]


class DecisionSubvention(BaseModel):
    accorde: bool
    telephone: str | None = Field(None, pattern=r"^\+?\d{8,15}$")


@routeur.post(
    "/subventions/{subvention_id}/decision", summary="Institution : accorder (versement SIMULÉ) ou refuser"
)
def decider_subvention(
    subvention_id: uuid.UUID,
    donnees: DecisionSubvention,
    request: Request,
    ctx: Contexte = Depends(exiger_roles("auditeur")),
    session: Session = Depends(obtenir_session),
):
    s = session.get(Subvention, subvention_id)
    if s is None:
        raise introuvable("Subvention")
    finance.decider_subvention(session, s, donnees.accorde, ctx.utilisateur, donnees.telephone)
    journaliser(
        session,
        "subvention_decidee",
        ctx.utilisateur,
        "subvention",
        s.id,
        {"statut": s.statut},
        ip_client(request),
    )
    return _sortie_subvention(session, s)


# --- Simulateur de valeur captée (A19.2, public) -------------------------------------------------------------------


class SimulationValeur(BaseModel):
    filiere: Filiere = "anacarde"
    quantite_kg: float = Field(1000, gt=0, le=10_000_000)
    prix_base_fcfa_kg: float | None = Field(None, gt=0)
    prime_qualite: float = Field(0.08, ge=0, le=1)
    prime_certification: float = Field(0.05, ge=0, le=1)
    part_intermediaires_sans: float = Field(0.25, ge=0, lt=1)
    part_intermediaires_avec: float = Field(0.10, ge=0, lt=1)
    cout_tracabilite_fcfa_kg: float = Field(5, ge=0)


@routeur.post(
    "/simulateur-valeur",
    summary="Valeur captée par le producteur avec et sans traçabilité (hypothèses affichées)",
)
def simulateur_valeur(donnees: SimulationValeur, session: Session = Depends(obtenir_session)):
    base = donnees.prix_base_fcfa_kg
    source_prix = "saisi"
    if base is None:
        p = marche.prix(session, donnees.filiere, 12)
        base = p["dernier_prix"]
        source_prix = "dernier prix de référence bord-champ [DÉMO, série simulée]"
    r = valeur_captee(
        donnees.quantite_kg,
        base,
        donnees.prime_qualite,
        donnees.prime_certification,
        donnees.part_intermediaires_sans,
        donnees.part_intermediaires_avec,
        donnees.cout_tracabilite_fcfa_kg,
    )
    return {
        **r,
        "hypotheses": {
            "prix_base_fcfa_kg": base,
            "source_prix": source_prix,
            "prime_qualite": donnees.prime_qualite,
            "prime_certification": donnees.prime_certification,
            "part_intermediaires_sans": donnees.part_intermediaires_sans,
            "part_intermediaires_avec": donnees.part_intermediaires_avec,
            "cout_tracabilite_fcfa_kg": donnees.cout_tracabilite_fcfa_kg,
        },
        "formule": "sans = q × p × (1 − i_sans) ; avec = q × [p × (1 + prime_qualité + prime_certification) × "
        "(1 − i_avec) − coût_traçabilité]",
        "avertissement": "Hypothèses de démonstration modifiables : à remplacer par des données de terrain.",
    }
