"""Conformité et environnement (§8, §9 enrichi, §13) : normes et check-list, certifications et audit,
analyses de laboratoire, documents d'export, passeport numérique, EPCIS, non-conformités, rappels,
notifications, empreinte carbone, indicateurs environnementaux, avis des consommateurs."""

import hashlib
import time
import uuid
from datetime import UTC, date, datetime
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.acteurs import enregistrer_fichier
from app.api.deps import Contexte, contexte_courant, exiger_roles, ip_client
from app.api.lots import lot_lisible
from app.blockchain import service as bc
from app.blockchain.client import BlockchainIndisponible, client_partage
from app.conformite import carbone as service_carbone
from app.conformite import certifications as service_certif
from app.conformite import documents, environnement, etats, labo, rappels
from app.conformite.checklist import checklist
from app.conformite.public import resume_avis
from app.conformite.referentiel import DOCUMENTS, EXIGENCES, LIMITES_LABO, MARCHES, STANDARDS
from app.conformite.regles import statut_expiration
from app.core.erreurs import ErreurMetier, interdit, introuvable
from app.db import obtenir_session
from app.modeles import (
    AnalyseLabo,
    Audit,
    AvisProduit,
    Certification,
    DocumentExport,
    Fichier,
    Lot,
    NonConformite,
    Notification,
    Organisation,
    Parcelle,
    Rappel,
    Standard,
)
from app.services import lots as service_lots
from app.services.acces import exiger_visible, organisations_visibles
from app.services.journal import journaliser

routeur = APIRouter(tags=["Conformité et environnement"])

Marche = Literal["UE", "USA", "ASIE"]
ROLES_CONTROLE = ("auditeur", "validateur")


def _client():
    return client_partage()


def _exiger_acteur_lot(ctx: Contexte, lot: Lot) -> None:
    """Écriture sur un lot : son propriétaire, son détenteur ou un administrateur."""
    if "admin" in ctx.roles:
        return
    if ctx.utilisateur.organisation_id not in (lot.proprietaire_org_id, lot.detenteur_org_id):
        raise interdit("Seuls le propriétaire et le détenteur du lot peuvent faire cette opération")


# --- Référentiel et check-list (A8.1, A8.2) -------------------------------------------------------------------


@routeur.get("/conformite/standards", summary="Les 7 normes et leurs exigences par filière × marché")
def lister_standards(_: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)):
    return {
        "marches": MARCHES,
        "exigences": EXIGENCES,
        "standards": [
            {
                "code": s.code,
                "nom": s.nom,
                "organisme": s.organisme,
                "description": s.description,
                "duree_validite_mois": s.duree_validite_mois,
                "exigences": s.exigences,
            }
            for s in session.scalars(select(Standard).order_by(Standard.code)).all()
        ],
        "limites_labo": LIMITES_LABO,
    }


@routeur.get("/conformite/checklist", summary="Exigences remplies / manquantes d'un lot pour un marché")
def get_checklist(
    lot: str = Query(..., description="Code ou identifiant du lot"),
    marche: Marche = Query("UE"),
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    return checklist(session, lot_lisible(session, ctx, lot), marche)


# --- Certifications et workflow d'audit (A8.3, A8.4, A8.6) ------------------------------------------------------


def _sortie_certif(session: Session, c: Certification, details: bool = False) -> dict:
    titulaire = session.get(Organisation, c.organisation_id) if c.organisation_id else None
    lot = session.get(Lot, c.lot_id) if c.lot_id else None
    d = {
        "id": str(c.id),
        "standard": c.standard,
        "standard_nom": STANDARDS[c.standard]["nom"],
        "statut": c.statut,
        "numero": c.numero,
        "titulaire": titulaire.nom if titulaire else None,
        "organisation_id": str(c.organisation_id) if c.organisation_id else None,
        "lot": lot.code if lot else None,
        "certificateur": session.get(Organisation, c.certificateur_org_id).nom,
        "certificateur_org_id": str(c.certificateur_org_id),
        "emise_le": c.emise_le,
        "expire_le": c.expire_le,
        "etat_validite": statut_expiration(c.expire_le, date.today()) if c.statut == "emise" else c.statut,
        "fichier_id": str(c.fichier_id) if c.fichier_id else None,
        "certificat_pdf": f"/api/v1/certifications/{c.id}/certificat.pdf" if c.certificat_pdf_id else None,
        "jeton_id": str(c.jeton_id) if c.jeton_id else None,
        "actions_possibles": etats.actions_possibles(c.statut),
        "cree_le": c.cree_le,
    }
    if details:
        d["audits"] = [
            {
                "etape": a.etape,
                "de": a.de_statut,
                "vers": a.vers_statut,
                "rapport": a.rapport,
                "date": a.date,
            }
            for a in session.scalars(
                select(Audit).where(Audit.certification_id == c.id).order_by(Audit.date)
            ).all()
        ]
    return d


@routeur.get(
    "/certificateurs", summary="Organismes certificateurs et laboratoires (choix dans les formulaires)"
)
def lister_certificateurs(
    _: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)
):
    orgs = session.scalars(
        select(Organisation)
        .where(Organisation.type_acteur.in_(("certificateur", "laboratoire")))
        .order_by(Organisation.nom)
    ).all()
    return [{"id": str(o.id), "nom": o.nom, "type_acteur": o.type_acteur} for o in orgs]


@routeur.post(
    "/certifications", status_code=201, summary="Demander une certification (certificat existant joint)"
)
def demander_certification(
    request: Request,
    standard: str = Form(...),
    certificateur_id: uuid.UUID = Form(...),
    lot: str | None = Form(None),
    fichier: UploadFile | None = File(None),
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    if not ctx.a_role("producteur", "gestionnaire_org", "agent_terrain"):
        raise interdit("Rôle requis : producteur ou gestionnaire")
    certificateur = session.get(Organisation, certificateur_id)
    if certificateur is None:
        raise introuvable("Certificateur")
    objet_lot = None
    if lot:
        objet_lot = lot_lisible(session, ctx, lot)
        _exiger_acteur_lot(ctx, objet_lot)
    f = enregistrer_fichier(session, fichier, ctx.utilisateur) if fichier is not None else None
    c = service_certif.demander(
        session,
        ctx.utilisateur,
        standard,
        certificateur,
        organisation_id=None if objet_lot else ctx.utilisateur.organisation_id,
        lot=objet_lot,
        fichier_id=f.id if f else None,
    )
    journaliser(
        session,
        "certification_demandee",
        ctx.utilisateur,
        "certification",
        c.id,
        {"standard": standard},
        ip_client(request),
    )
    return _sortie_certif(session, c, details=True)


@routeur.get("/certifications", summary="Certifications visibles (titulaire, certificateur, auditeur)")
def lister_certifications(
    statut: str | None = None,
    standard: str | None = None,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    q = select(Certification).order_by(Certification.cree_le.desc())
    if statut:
        q = q.where(Certification.statut == statut)
    if standard:
        q = q.where(Certification.standard == standard)
    if not ctx.a_role("auditeur"):
        org = ctx.utilisateur.organisation_id
        lots_org = select(Lot.id).where(or_(Lot.proprietaire_org_id == org, Lot.detenteur_org_id == org))
        q = q.where(
            or_(
                Certification.organisation_id == org,
                Certification.certificateur_org_id == org,
                Certification.lot_id.in_(lots_org),
            )
        )
    return [_sortie_certif(session, c) for c in session.scalars(q.limit(300)).all()]


def _certification(session: Session, ctx: Contexte | None, certification_id: uuid.UUID) -> Certification:
    c = session.get(Certification, certification_id)
    if c is None:
        raise introuvable("Certification")
    if ctx is not None and not ctx.a_role("auditeur"):
        org = ctx.utilisateur.organisation_id
        lot = session.get(Lot, c.lot_id) if c.lot_id else None
        if org not in (
            c.organisation_id,
            c.certificateur_org_id,
            lot.proprietaire_org_id if lot else None,
            lot.detenteur_org_id if lot else None,
        ):
            raise interdit("Vous n'avez pas accès à cette certification")
    return c


@routeur.get("/certifications/{certification_id}", summary="Détail d'une certification et historique d'audit")
def detail_certification(
    certification_id: uuid.UUID,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    return _sortie_certif(session, _certification(session, ctx, certification_id), details=True)


class ActionAudit(BaseModel):
    action: Literal["inspecter", "valider", "refuser", "emettre", "suspendre", "retablir"]
    rapport: dict = Field(default_factory=dict, description="Constats de l'inspecteur, conforme: true/false…")


@routeur.post(
    "/certifications/{certification_id}/audit",
    summary="Faire avancer le workflow (demande → inspection → validation → émission) ; transitions contrôlées",
)
def action_audit(
    certification_id: uuid.UUID,
    donnees: ActionAudit,
    request: Request,
    ctx: Contexte = Depends(exiger_roles("validateur")),
    session: Session = Depends(obtenir_session),
):
    c = _certification(session, None, certification_id)
    if "admin" not in ctx.roles and ctx.utilisateur.organisation_id != c.certificateur_org_id:
        raise interdit("Seul l'organisme certificateur désigné instruit cette demande")
    service_certif.appliquer_action(session, c, donnees.action, ctx.utilisateur, donnees.rapport)
    if donnees.action == "emettre":
        f = documents.certificat_pdf(session, c)
        c.certificat_pdf_id = f.id
        session.flush()
    journaliser(
        session,
        f"certification_{donnees.action}",
        ctx.utilisateur,
        "certification",
        c.id,
        {"statut": c.statut},
        ip_client(request),
    )
    return _sortie_certif(session, c, details=True)


@routeur.post(
    "/certifications/{certification_id}/jeton", summary="Jeton ERC-721 « Certification » du titulaire"
)
def jeton_certification(
    certification_id: uuid.UUID,
    request: Request,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    c = _certification(session, ctx, certification_id)
    if c.statut != "emise" or c.certificat_pdf_id is None:
        raise ErreurMetier(
            409, "certificat_non_emis", "Seul un certificat émis peut être représenté par un jeton"
        )
    if c.jeton_id is not None:
        raise ErreurMetier(409, "jeton_existant", "Ce certificat a déjà son jeton")
    pdf = session.get(Fichier, c.certificat_pdf_id)
    try:
        j = bc.emettre_jeton_certification(
            session, _client(), c, pdf.sha256, documents.url_front(f"/certificat/{c.id}")
        )
    except BlockchainIndisponible as e:
        raise ErreurMetier(503, "blockchain_indisponible", str(e)) from e
    c.jeton_id = j.id
    journaliser(
        session,
        "jeton_certification",
        ctx.utilisateur,
        "certification",
        c.id,
        {"token_id": j.token_id},
        ip_client(request),
    )
    return {
        "token_id": j.token_id,
        "contrat": j.contrat,
        "proprietaire": j.proprietaire,
        "tx_hash": j.tx_hash,
    }


@routeur.get(
    "/certifications/{certification_id}/certificat.pdf", summary="Certificat émis (PDF non officiel, public)"
)
def certificat_pdf(certification_id: uuid.UUID, session: Session = Depends(obtenir_session)):
    c = _certification(session, None, certification_id)
    if c.certificat_pdf_id is None:
        raise introuvable("Certificat")
    f = session.get(Fichier, c.certificat_pdf_id)
    return Response(
        f.contenu,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{f.nom}"'},
    )


@routeur.get(
    "/certifications/{certification_id}/public", summary="Validité d'un certificat (page publique du QR)"
)
def certification_publique(certification_id: uuid.UUID, session: Session = Depends(obtenir_session)):
    c = _certification(session, None, certification_id)
    pdf = session.get(Fichier, c.certificat_pdf_id) if c.certificat_pdf_id else None
    d = _sortie_certif(session, c)
    return {
        **{
            k: d[k]
            for k in (
                "standard",
                "standard_nom",
                "statut",
                "numero",
                "titulaire",
                "lot",
                "certificateur",
                "emise_le",
                "expire_le",
                "etat_validite",
            )
        },
        "valide": c.statut == "emise" and d["etat_validite"] != "expiree",
        "sha256": pdf.sha256 if pdf else None,
        "horodatage_chaine": bc.horodatage_fichier(session, pdf.sha256) if pdf else None,
        "mention": documents.MENTION,
    }


@routeur.post("/certifications/verifier-expirations", summary="Expiration automatique et rappels J-30")
def verifier_expirations(
    aujourd_hui: date | None = None,
    _: Contexte = Depends(exiger_roles("admin")),
    session: Session = Depends(obtenir_session),
):
    return service_certif.verifier_expirations(session, aujourd_hui)


# --- Analyses de laboratoire (A8.3) ---------------------------------------------------------------------------


def _sortie_analyse(session: Session, a: AnalyseLabo) -> dict:
    return {
        "id": str(a.id),
        "lot": session.get(Lot, a.lot_id).code,
        "laboratoire": session.get(Organisation, a.laboratoire_org_id).nom,
        "type": a.type,
        "resultat": a.resultat,
        "limite": a.limite,
        "unite": a.unite,
        "conforme": a.conforme,
        "reference_limite": a.reference_limite,
        "simule": a.simule,
        "fichier_id": str(a.fichier_id) if a.fichier_id else None,
        "preleve_le": a.preleve_le,
        "cree_le": a.cree_le,
    }


class AnalyseEntree(BaseModel):
    lot: str
    type: Literal["residus_pesticides", "aflatoxines", "humidite"]
    resultat: float = Field(ge=0)
    preleve_le: date | None = None
    fichier_id: uuid.UUID | None = None


@routeur.post(
    "/analyses-labo", status_code=201, summary="Résultat d'analyse saisi par un laboratoire (limite UE)"
)
def saisir_analyse(
    donnees: AnalyseEntree,
    request: Request,
    ctx: Contexte = Depends(exiger_roles("validateur")),
    session: Session = Depends(obtenir_session),
):
    org = ctx.utilisateur.organisation
    if "admin" not in ctx.roles and (org is None or org.type_acteur != "laboratoire"):
        raise interdit("Seul un laboratoire enregistre un résultat d'analyse")
    lot = service_lots.lot_par_code_ou_id(session, donnees.lot)
    if donnees.fichier_id and session.get(Fichier, donnees.fichier_id) is None:
        raise introuvable("Fichier")
    a = labo.enregistrer_analyse(
        session,
        lot,
        org,
        donnees.type,
        donnees.resultat,
        utilisateur=ctx.utilisateur,
        fichier_id=donnees.fichier_id,
        preleve_le=donnees.preleve_le,
    )
    journaliser(
        session,
        "analyse_labo",
        ctx.utilisateur,
        "lot",
        lot.id,
        {"type": a.type, "conforme": a.conforme},
        ip_client(request),
    )
    return _sortie_analyse(session, a)


class SimulationLabo(BaseModel):
    lot: str
    types: list[Literal["residus_pesticides", "aflatoxines", "humidite"]] = Field(
        default_factory=lambda: ["residus_pesticides", "aflatoxines", "humidite"]
    )
    depassement: list[str] = Field(
        default_factory=list, description="Types à faire dépasser la limite (démo)"
    )


@routeur.post(
    "/simulateurs/laboratoire",
    status_code=201,
    summary="SIMULÉ : analyses par le laboratoire fictif de démonstration (résultats déterministes)",
)
def simuler_labo(
    donnees: SimulationLabo,
    request: Request,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    lot = lot_lisible(session, ctx, donnees.lot)
    org = ctx.utilisateur.organisation
    if not (ctx.a_role("validateur") and org is not None and org.type_acteur == "laboratoire"):
        _exiger_acteur_lot(ctx, lot)
    laboratoire = (
        org
        if org is not None and org.type_acteur == "laboratoire"
        else session.scalar(
            select(Organisation)
            .where(Organisation.type_acteur == "laboratoire")
            .order_by(Organisation.cree_le)
            .limit(1)
        )
    )
    if laboratoire is None:
        raise ErreurMetier(409, "aucun_laboratoire", "Aucun laboratoire inscrit")
    resultats = []
    for t in donnees.types:
        valeur = labo.resultat_simule(lot.code, t, lot.filiere, t in donnees.depassement)
        a = labo.enregistrer_analyse(
            session,
            lot,
            laboratoire,
            t,
            valeur,
            utilisateur=ctx.utilisateur,
            simule=True,
            preleve_le=date.today(),
        )
        resultats.append(_sortie_analyse(session, a))
    journaliser(
        session,
        "analyse_labo_simulee",
        ctx.utilisateur,
        "lot",
        lot.id,
        {"types": donnees.types},
        ip_client(request),
    )
    return {"simule": True, "analyses": resultats}


@routeur.get("/analyses-labo", summary="Analyses de laboratoire d'un lot")
def lister_analyses(
    lot: str,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    x = lot_lisible(session, ctx, lot)
    ids = [x.id] + [a.id for a in service_lots.ascendants(session, x)]
    return [
        _sortie_analyse(session, a)
        for a in session.scalars(
            select(AnalyseLabo).where(AnalyseLabo.lot_id.in_(ids)).order_by(AnalyseLabo.cree_le.desc())
        ).all()
    ]


# --- Documents d'export, passeport, EPCIS (A8.5, A8.7) -----------------------------------------------------------


def _sortie_document(d: DocumentExport) -> dict:
    return {
        "id": str(d.id),
        "type": d.type,
        "libelle": DOCUMENTS[d.type],
        "numero": d.numero,
        "sha256": d.hash,
        "pdf": f"/api/v1/documents/{d.id}.pdf",
        "verification": f"/document/{d.id}",
        "cree_le": d.cree_le,
    }


@routeur.post(
    "/lots/{identifiant}/documents/{type_document}",
    status_code=201,
    summary="Générer un document d'export PDF (non officiel) avec empreinte ancrée et QR de vérification",
)
def generer_document(
    identifiant: str,
    type_document: Literal[
        "certificat_origine", "phytosanitaire", "fiche_tracabilite", "declaration_conformite"
    ],
    request: Request,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    lot = lot_lisible(session, ctx, identifiant)
    _exiger_acteur_lot(ctx, lot)
    d = documents.generer(session, lot, type_document, ctx.utilisateur)
    journaliser(
        session,
        "document_export",
        ctx.utilisateur,
        "lot",
        lot.id,
        {"type": d.type, "sha256": d.hash},
        ip_client(request),
    )
    return _sortie_document(d)


@routeur.get("/lots/{identifiant}/documents", summary="Documents d'export générés pour un lot")
def lister_documents(
    identifiant: str, ctx: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)
):
    lot = lot_lisible(session, ctx, identifiant)
    return [
        _sortie_document(d)
        for d in session.scalars(
            select(DocumentExport)
            .where(DocumentExport.lot_id == lot.id)
            .order_by(DocumentExport.cree_le.desc())
        ).all()
    ]


@routeur.get("/documents/{document_id}.pdf", summary="Télécharger un document d'export")
def telecharger_document(
    document_id: uuid.UUID,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    d = session.get(DocumentExport, document_id)
    if d is None:
        raise introuvable("Document")
    lot_lisible(session, ctx, str(d.lot_id))
    f = session.get(Fichier, d.fichier_id)
    return Response(
        f.contenu,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{f.nom}"'},
    )


@routeur.get("/documents/{document_id}/verification", summary="Vérification publique d'un document (QR)")
def verifier_document(document_id: uuid.UUID, session: Session = Depends(obtenir_session)):
    d = session.get(DocumentExport, document_id)
    if d is None:
        raise introuvable("Document")
    f = session.get(Fichier, d.fichier_id)
    integre = hashlib.sha256(f.contenu).hexdigest() == d.hash
    return {
        "type": d.type,
        "libelle": DOCUMENTS[d.type],
        "numero": d.numero,
        "lot": session.get(Lot, d.lot_id).code,
        "cree_le": d.cree_le,
        "sha256": d.hash,
        "integre": integre,
        "horodatage_chaine": bc.horodatage_fichier(session, d.hash),
        "mention": documents.MENTION,
        "consigne": "Déposez le PDF reçu sur cette page : son empreinte doit être identique.",
    }


@routeur.get("/passeport/{code}", summary="Passeport numérique du produit (JSON-LD, public)")
def passeport(code: str, session: Session = Depends(obtenir_session)):
    lot = session.scalar(select(Lot).where(Lot.code == code.strip().upper()))
    if lot is None:
        raise introuvable("Lot")
    return JSONResponse(documents.passeport(session, lot), media_type="application/ld+json")


@routeur.get("/export/epcis/{code}", summary="Événements du lot au format EPCIS 2.0 (JSON-LD)")
def export_epcis(
    code: str, ctx: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)
):
    return JSONResponse(
        documents.epcis(session, lot_lisible(session, ctx, code)), media_type="application/ld+json"
    )


# --- Non-conformités (A8.8) ------------------------------------------------------------------------------------


def _sortie_nc(session: Session, nc: NonConformite) -> dict:
    return {
        "id": str(nc.id),
        "objet_type": nc.objet_type,
        "objet_id": nc.objet_id,
        "lot": session.get(Lot, nc.lot_id).code if nc.lot_id else None,
        "organisation": session.get(Organisation, nc.organisation_id).nom,
        "organisation_id": str(nc.organisation_id),
        "description": nc.description,
        "gravite": nc.gravite,
        "action_corrective": nc.action_corrective,
        "statut": nc.statut,
        "echeance": nc.echeance,
        "en_retard": nc.statut != "cloturee" and nc.echeance < date.today(),
        "origine": nc.origine,
        "cree_le": nc.cree_le,
        "cloturee_le": nc.cloturee_le,
    }


class NonConformiteEntree(BaseModel):
    lot: str | None = None
    organisation_id: uuid.UUID | None = None
    description: str = Field(min_length=5, max_length=1000)
    gravite: Literal["mineure", "majeure", "critique"]
    echeance: date | None = None
    action_corrective: str | None = Field(default=None, max_length=1000)


@routeur.post("/non-conformites", status_code=201, summary="Ouvrir une non-conformité (auditeur, validateur)")
def creer_nc(
    donnees: NonConformiteEntree,
    request: Request,
    ctx: Contexte = Depends(exiger_roles(*ROLES_CONTROLE)),
    session: Session = Depends(obtenir_session),
):
    if donnees.lot:
        lot = service_lots.lot_par_code_ou_id(session, donnees.lot)
        objet_type, objet_id, org_id = "lot", str(lot.id), lot.proprietaire_org_id
    elif donnees.organisation_id:
        if session.get(Organisation, donnees.organisation_id) is None:
            raise introuvable("Organisation")
        lot, objet_type, objet_id, org_id = (
            None,
            "organisation",
            str(donnees.organisation_id),
            donnees.organisation_id,
        )
    else:
        raise ErreurMetier(422, "objet_requis", "Indiquez un lot ou une organisation")
    if donnees.echeance and donnees.echeance < date.today():
        raise ErreurMetier(422, "echeance_passee", "L'échéance doit être dans le futur")
    nc = labo.ouvrir_non_conformite(
        session,
        objet_type=objet_type,
        objet_id=objet_id,
        lot_id=lot.id if lot else None,
        organisation_id=org_id,
        description=donnees.description,
        gravite=donnees.gravite,
        echeance=donnees.echeance,
        action_corrective=donnees.action_corrective,
        utilisateur=ctx.utilisateur,
    )
    journaliser(
        session,
        "non_conformite",
        ctx.utilisateur,
        "non_conformite",
        nc.id,
        {"gravite": nc.gravite},
        ip_client(request),
    )
    return _sortie_nc(session, nc)


@routeur.get("/non-conformites", summary="Non-conformités (de son organisation ; toutes pour le contrôle)")
def lister_nc(
    statut: str | None = None,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    q = select(NonConformite).order_by(NonConformite.cree_le.desc())
    if statut:
        q = q.where(NonConformite.statut == statut)
    if not ctx.a_role(*ROLES_CONTROLE):
        q = q.where(NonConformite.organisation_id == ctx.utilisateur.organisation_id)
    return [_sortie_nc(session, nc) for nc in session.scalars(q.limit(300)).all()]


class NonConformiteMaj(BaseModel):
    action_corrective: str | None = Field(default=None, max_length=1000)
    statut: Literal["ouverte", "en_cours", "cloturee"] | None = None
    echeance: date | None = None


@routeur.patch("/non-conformites/{nc_id}", summary="Action corrective, suivi ; clôture par le contrôle")
def maj_nc(
    nc_id: uuid.UUID,
    donnees: NonConformiteMaj,
    request: Request,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    nc = session.get(NonConformite, nc_id)
    if nc is None:
        raise introuvable("Non-conformité")
    controle = ctx.a_role(*ROLES_CONTROLE)
    if not controle and ctx.utilisateur.organisation_id != nc.organisation_id:
        raise interdit("Non-conformité d'une autre organisation")
    if nc.statut == "cloturee":
        raise ErreurMetier(409, "nc_cloturee", "Non-conformité déjà clôturée")
    if donnees.statut == "cloturee":
        if not controle:
            raise interdit("La clôture est prononcée par un auditeur ou un validateur après vérification")
        if not (donnees.action_corrective or nc.action_corrective):
            raise ErreurMetier(
                422, "action_requise", "Une action corrective doit être décrite avant la clôture"
            )
    if donnees.echeance is not None and not controle:
        raise interdit("Seul le contrôle modifie l'échéance")
    if donnees.action_corrective is not None:
        nc.action_corrective = donnees.action_corrective
        if nc.statut == "ouverte" and donnees.statut is None:
            nc.statut = "en_cours"
    if donnees.statut is not None:
        nc.statut = donnees.statut
        if donnees.statut == "cloturee":
            nc.cloturee_le = datetime.now(UTC)
    if donnees.echeance is not None:
        nc.echeance = donnees.echeance
    session.flush()
    journaliser(
        session,
        "non_conformite_maj",
        ctx.utilisateur,
        "non_conformite",
        nc.id,
        {"statut": nc.statut},
        ip_client(request),
    )
    return _sortie_nc(session, nc)


# --- Rappels (A8.9) -------------------------------------------------------------------------------------------


def _exiger_rappel(ctx: Contexte, lot: Lot) -> None:
    if ctx.a_role(*ROLES_CONTROLE):
        return
    if ctx.a_role("gestionnaire_org") and ctx.utilisateur.organisation_id == lot.proprietaire_org_id:
        return
    raise interdit("Rappel réservé au contrôle (auditeur, validateur) ou au propriétaire du lot")


@routeur.get("/rappels/apercu", summary="Lots qui seraient concernés par un rappel (généalogie, parcelles)")
def apercu_rappel(
    lot: str, ctx: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)
):
    debut = time.perf_counter()
    x = service_lots.lot_par_code_ou_id(session, lot)
    _exiger_rappel(ctx, x)
    raisons, duree_selection = rappels.apercu(session, x)
    # Colonnes seules (pas d'objets ORM) : la liste de 1 000 lots reste rapide
    lignes = session.execute(
        select(Lot.id, Lot.code, Lot.statut, Lot.quantite_kg_courante).where(Lot.id.in_(list(raisons)))
    ).all()
    # Réponse sérialisée directement (types simples) : évite l'encodeur générique, coûteux sur 1 000 lots
    return JSONResponse(
        {
            "lot": x.code,
            "duree_selection_ms": round(duree_selection, 1),
            "nombre": len(raisons),
            "lots": [
                {"code": code, "raison": raisons[i], "statut": statut, "quantite_kg": quantite}
                for i, code, statut, quantite in lignes
            ],
            "duree_ms": round((time.perf_counter() - debut) * 1000, 1),
        }
    )


class RappelEntree(BaseModel):
    lot: str
    motif: str = Field(min_length=5, max_length=500)


def _sortie_rappel(session: Session, r: Rappel, details: bool = False) -> dict:
    d = {
        "id": str(r.id),
        "motif": r.motif,
        "lot_origine": session.get(Lot, r.lot_origine_id).code,
        "nombre_lots": len(r.lots_concernes),
        "statut": r.statut,
        "notifie_le": r.notifie_le,
        "cree_le": r.cree_le,
        "duree_selection_ms": (r.details or {}).get("duree_selection_ms"),
        "organisations_notifiees": (r.details or {}).get("organisations_notifiees"),
    }
    if details:
        d["lots"] = [
            {"code": code, "raison": raison} for code, raison in (r.details or {}).get("raisons", {}).items()
        ]
    return d


@routeur.post("/rappels", status_code=201, summary="Lancer un rappel : lots liés + notifications des acteurs")
def lancer_rappel(
    donnees: RappelEntree,
    request: Request,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    lot = service_lots.lot_par_code_ou_id(session, donnees.lot)
    _exiger_rappel(ctx, lot)
    if ctx.utilisateur.organisation_id is None:
        raise interdit("Utilisateur sans organisation")
    r = rappels.lancer(session, lot, donnees.motif, ctx.utilisateur)
    journaliser(
        session,
        "rappel_lance",
        ctx.utilisateur,
        "rappel",
        r.id,
        {"lots": len(r.lots_concernes)},
        ip_client(request),
    )
    return _sortie_rappel(session, r, details=True)


@routeur.get("/rappels", summary="Rappels de produits (information publique de sécurité)")
def lister_rappels(_: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)):
    return [
        _sortie_rappel(session, r)
        for r in session.scalars(select(Rappel).order_by(Rappel.cree_le.desc()).limit(100)).all()
    ]


@routeur.get("/rappels/{rappel_id}", summary="Détail d'un rappel et lots concernés")
def detail_rappel(
    rappel_id: uuid.UUID, _: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)
):
    r = session.get(Rappel, rappel_id)
    if r is None:
        raise introuvable("Rappel")
    return _sortie_rappel(session, r, details=True)


@routeur.post("/rappels/{rappel_id}/clore", summary="Clore un rappel (contrôle)")
def clore_rappel(
    rappel_id: uuid.UUID,
    request: Request,
    ctx: Contexte = Depends(exiger_roles(*ROLES_CONTROLE)),
    session: Session = Depends(obtenir_session),
):
    r = session.get(Rappel, rappel_id)
    if r is None:
        raise introuvable("Rappel")
    r.statut = "clos"
    journaliser(session, "rappel_clos", ctx.utilisateur, "rappel", r.id, None, ip_client(request))
    return _sortie_rappel(session, r)


# --- Notifications ----------------------------------------------------------------------------------------------


@routeur.get("/notifications", summary="Mes notifications (les plus récentes d'abord)")
def mes_notifications(
    non_lues: bool = False,
    limite: int = Query(50, ge=1, le=200),
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    q = select(Notification).where(Notification.utilisateur_id == ctx.utilisateur.id)
    if non_lues:
        q = q.where(Notification.lu.is_(False))
    total_non_lues = len(
        session.scalars(
            select(Notification.id).where(
                Notification.utilisateur_id == ctx.utilisateur.id, Notification.lu.is_(False)
            )
        ).all()
    )
    return {
        "non_lues": total_non_lues,
        "notifications": [
            {
                "id": str(n.id),
                "type": n.type,
                "canal": n.canal,
                "titre": n.titre,
                "contenu": n.contenu,
                "lien": n.lien,
                "lu": n.lu,
                "envoye_le": n.envoye_le,
            }
            for n in session.scalars(q.order_by(Notification.envoye_le.desc()).limit(limite)).all()
        ],
    }


@routeur.post(
    "/notifications/{notification_id}/lu", status_code=204, summary="Marquer une notification comme lue"
)
def marquer_lue(
    notification_id: uuid.UUID,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    n = session.get(Notification, notification_id)
    if n is None or n.utilisateur_id != ctx.utilisateur.id:
        raise introuvable("Notification")
    n.lu = True


@routeur.post("/notifications/tout-lu", status_code=204, summary="Tout marquer comme lu")
def tout_lu(ctx: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)):
    for n in session.scalars(
        select(Notification).where(
            Notification.utilisateur_id == ctx.utilisateur.id, Notification.lu.is_(False)
        )
    ).all():
        n.lu = True


# --- Environnement (§13) ----------------------------------------------------------------------------------------


@routeur.get(
    "/lots/{identifiant}/carbone", summary="Empreinte carbone du lot par étape et par poste (formule 9)"
)
def carbone_lot(
    identifiant: str, ctx: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)
):
    return service_carbone.calculer(session, lot_lisible(session, ctx, identifiant))


def _parcelle(session: Session, ctx: Contexte, parcelle_id: uuid.UUID) -> Parcelle:
    p = session.get(Parcelle, parcelle_id)
    if p is None:
        raise introuvable("Parcelle")
    exiger_visible(session, ctx, p.organisation_id, "cette parcelle")
    return p


@routeur.get(
    "/parcelles/{parcelle_id}/environnement", summary="Eau, intrants chimiques, biodiversité, agroforesterie"
)
def environnement_parcelle(
    parcelle_id: uuid.UUID,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    return environnement.indicateurs(session, _parcelle(session, ctx, parcelle_id))


@routeur.get(
    "/parcelles/{parcelle_id}/deforestation", summary="Preuve « zéro déforestation » (EUDR, imagerie SIMULÉE)"
)
def deforestation_parcelle(
    parcelle_id: uuid.UUID,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    return environnement.preuve_deforestation(session, _parcelle(session, ctx, parcelle_id))


# --- Avis des consommateurs (A9.6, public) ----------------------------------------------------------------------


class AvisEntree(BaseModel):
    note: int = Field(ge=1, le=5)
    commentaire: str | None = Field(default=None, max_length=500)
    langue: Literal["fr", "en", "fon", "yo"] = "fr"
    appareil: str | None = Field(
        default=None, max_length=100, description="Identifiant anonyme de l'appareil"
    )


@routeur.post(
    "/scan/{code}/avis",
    status_code=201,
    summary="Donner un avis (1 à 5 étoiles), un par appareil et par jour",
)
def donner_avis(
    code: str, donnees: AvisEntree, request: Request, session: Session = Depends(obtenir_session)
):
    lot = session.scalar(select(Lot).where(Lot.code == code.strip().upper()))
    if lot is None:
        raise introuvable("Lot")
    # Appareil = identifiant anonyme fourni par le navigateur, à défaut adresse IP + navigateur ; seule l'empreinte est gardée
    source = donnees.appareil or f"{ip_client(request)}|{request.headers.get('user-agent', '')}"
    avis = AvisProduit(
        lot_id=lot.id,
        note=donnees.note,
        commentaire=(donnees.commentaire or "").strip() or None,
        langue=donnees.langue,
        appareil_hash=hashlib.sha256(source.encode()).hexdigest(),
        jour=date.today(),
    )
    try:
        with session.begin_nested():
            session.add(avis)
            session.flush()
    except IntegrityError:
        raise ErreurMetier(
            409, "avis_deja_donne", "Un seul avis par appareil et par jour pour ce produit"
        ) from None
    return {"enregistre": True, "avis": resume_avis(session, lot)}


@routeur.get("/organisations/{organisation_id}/certifications", summary="Certifications d'une organisation")
def certifications_organisation(
    organisation_id: uuid.UUID,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    visibles = organisations_visibles(session, ctx)
    if visibles is not None and organisation_id not in visibles:
        raise interdit("Organisation non visible")
    return [
        _sortie_certif(session, c)
        for c in session.scalars(
            select(Certification).where(Certification.organisation_id == organisation_id)
        ).all()
    ]
