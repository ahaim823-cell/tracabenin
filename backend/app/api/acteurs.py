"""Acteurs (P1) : KYC, identité décentralisée (DID), adhésions producteur ↔ coopérative, fichiers."""

import hashlib
import uuid
from datetime import UTC, date, datetime
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Request, Response, UploadFile
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import Contexte, contexte_courant, exiger_roles, ip_client
from app.blockchain.service import mettre_en_file_fichier
from app.core.erreurs import ErreurMetier, interdit, introuvable
from app.db import obtenir_session
from app.modeles import Adhesion, DidDocument, Fichier, KycDocument, Organisation, Utilisateur
from app.services.acces import exiger_lecture_organisation
from app.services.identite_numerique import did_de
from app.services.journal import journaliser

routeur = APIRouter(tags=["Acteurs"])

TAILLE_MAX = 10 * 1024 * 1024
TYPES_AUTORISES = ("image/jpeg", "image/png", "image/webp", "application/pdf")
TYPES_KYC = ("piece_identite", "attestation_coop", "telephone")


def enregistrer_fichier(session: Session, fichier: UploadFile, utilisateur: Utilisateur | None) -> Fichier:
    contenu = fichier.file.read(TAILLE_MAX + 1)
    if len(contenu) > TAILLE_MAX:
        raise ErreurMetier(413, "fichier_trop_gros", "Fichier limité à 10 Mo")
    if not contenu:
        raise ErreurMetier(422, "fichier_vide", "Fichier vide")
    type_mime = fichier.content_type or "application/octet-stream"
    if type_mime not in TYPES_AUTORISES:
        raise ErreurMetier(415, "type_fichier", "Formats acceptés : JPEG, PNG, WebP, PDF")
    f = Fichier(
        nom=(fichier.filename or "fichier")[:255],
        type_mime=type_mime,
        taille=len(contenu),
        sha256=hashlib.sha256(contenu).hexdigest(),
        contenu=contenu,
        cree_par=utilisateur.id if utilisateur else None,
    )
    session.add(f)
    session.flush()
    # Fichier stocké hors chaîne ; seule son empreinte SHA-256 est ancrée (A6.6)
    mettre_en_file_fichier(session, f)
    return f


class FichierSortie(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    nom: str
    type_mime: str
    taille: int
    sha256: str


@routeur.post("/fichiers", response_model=FichierSortie, status_code=201, summary="Déposer un fichier")
def deposer(
    fichier: UploadFile = File(...),
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    return enregistrer_fichier(session, fichier, ctx.utilisateur)


@routeur.get("/fichiers/{fichier_id}", summary="Télécharger un fichier (pièces KYC : accès restreint)")
def telecharger(
    fichier_id: uuid.UUID,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    f = session.get(Fichier, fichier_id)
    if f is None:
        raise introuvable("Fichier")
    kyc = session.scalar(select(KycDocument).where(KycDocument.fichier_id == f.id))
    if kyc is not None and not ctx.a_role("validateur", "auditeur"):
        # Une pièce d'identité n'est visible que par son organisation, les validateurs et l'admin
        exiger_lecture_organisation(ctx, kyc.organisation_id)
    return Response(
        content=f.contenu, media_type=f.type_mime, headers={"Cache-Control": "private, max-age=3600"}
    )


# --- KYC (A1.3) -----------------------------------------------------------------------------------------


class KycSortie(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    organisation_id: uuid.UUID
    type: str
    fichier_id: uuid.UUID
    statut: str
    motif: str | None
    verifie_le: datetime | None
    cree_le: datetime
    organisation_nom: str | None = None


class DecisionKyc(BaseModel):
    decision: Literal["verifie", "rejete"]
    motif: str | None = Field(default=None, max_length=500)


@routeur.post(
    "/organisations/{organisation_id}/kyc",
    response_model=KycSortie,
    status_code=201,
    summary="Déposer une pièce KYC (pièce d'identité, attestation de coopérative, justificatif de téléphone)",
)
def deposer_kyc(
    organisation_id: uuid.UUID,
    request: Request,
    type: Literal["piece_identite", "attestation_coop", "telephone"] = Form(...),
    fichier: UploadFile = File(...),
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    # Tout membre de l'organisation peut déposer ses pièces (le gestionnaire n'est pas toujours désigné)
    if "admin" not in ctx.roles and ctx.utilisateur.organisation_id != organisation_id:
        raise interdit("Vous ne pouvez déposer des pièces que pour votre organisation")
    if session.get(Organisation, organisation_id) is None:
        raise introuvable("Organisation")
    f = enregistrer_fichier(session, fichier, ctx.utilisateur)
    doc = KycDocument(organisation_id=organisation_id, type=type, fichier_id=f.id, statut="en_attente")
    session.add(doc)
    session.flush()
    journaliser(
        session, "kyc_depose", ctx.utilisateur, "kyc_document", doc.id, {"type": type}, ip_client(request)
    )
    return doc


@routeur.get(
    "/organisations/{organisation_id}/kyc",
    response_model=list[KycSortie],
    summary="Pièces KYC d'une organisation",
)
def lister_kyc_organisation(
    organisation_id: uuid.UUID,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    if not ctx.a_role("validateur", "auditeur"):
        exiger_lecture_organisation(ctx, organisation_id)
    return session.scalars(
        select(KycDocument)
        .where(KycDocument.organisation_id == organisation_id)
        .order_by(KycDocument.cree_le)
    ).all()


@routeur.get("/kyc", response_model=list[KycSortie], summary="File de validation KYC (validateurs)")
def file_kyc(
    statut: str = "en_attente",
    _: Contexte = Depends(exiger_roles("validateur", "auditeur")),
    session: Session = Depends(obtenir_session),
):
    lignes = session.execute(
        select(KycDocument, Organisation.nom)
        .join(Organisation, KycDocument.organisation_id == Organisation.id)
        .where(KycDocument.statut == statut)
        .order_by(KycDocument.cree_le)
    ).all()
    return [KycSortie.model_validate(d).model_copy(update={"organisation_nom": nom}) for d, nom in lignes]


@routeur.post(
    "/kyc/{kyc_id}/valider", response_model=KycSortie, summary="Valider ou rejeter une pièce (validateur)"
)
def valider_kyc(
    kyc_id: uuid.UUID,
    decision: DecisionKyc,
    request: Request,
    ctx: Contexte = Depends(exiger_roles("validateur")),
    session: Session = Depends(obtenir_session),
):
    doc = session.get(KycDocument, kyc_id)
    if doc is None:
        raise introuvable("Pièce KYC")
    if doc.organisation_id == ctx.utilisateur.organisation_id and "admin" not in ctx.roles:
        raise interdit("Un validateur ne peut pas valider sa propre organisation")
    if decision.decision == "rejete" and not decision.motif:
        raise ErreurMetier(422, "motif_requis", "Indiquez le motif du rejet")
    doc.statut = decision.decision
    doc.motif = decision.motif
    doc.verifie_par = ctx.utilisateur.id
    doc.verifie_le = datetime.now(UTC)
    session.flush()
    org = session.get(Organisation, doc.organisation_id)
    # Règle : l'organisation est vérifiée dès qu'une pièce d'identité est validée
    pieces = session.scalars(select(KycDocument).where(KycDocument.organisation_id == org.id)).all()
    if any(p.type == "piece_identite" and p.statut == "verifie" for p in pieces):
        org.kyc_statut = "verifie"
    elif any(p.statut == "rejete" for p in pieces) and not any(p.statut == "en_attente" for p in pieces):
        org.kyc_statut = "rejete"
    journaliser(
        session,
        "kyc_" + decision.decision,
        ctx.utilisateur,
        "kyc_document",
        doc.id,
        {"organisation": str(org.id), "statut_organisation": org.kyc_statut},
        ip_client(request),
    )
    return doc


# --- DID (A1.2) -----------------------------------------------------------------------------------------


class DidSortie(BaseModel):
    did: str
    document: dict
    hash_document: str
    hash_ancre: str | None
    ancre: bool


@routeur.get(
    "/organisations/{organisation_id}/did",
    response_model=DidSortie,
    summary="Document DID W3C de l'organisation (public : aucune donnée privée)",
)
def did_organisation(organisation_id: uuid.UUID, session: Session = Depends(obtenir_session)):
    org = session.get(Organisation, organisation_id)
    if org is None:
        raise introuvable("Organisation")
    d = did_de(session, org)
    return DidSortie(
        did=d.did,
        document=d.document,
        hash_document=d.hash_document,
        hash_ancre=d.hash_ancre,
        ancre=bool(d.hash_ancre),
    )


@routeur.get("/did/{did}", response_model=DidSortie, summary="Résoudre un DID did:tracabenin:… (public)")
def resoudre_did(did: str, session: Session = Depends(obtenir_session)):
    d = session.scalar(select(DidDocument).where(DidDocument.did == did))
    if d is None:
        raise introuvable("DID")
    return DidSortie(
        did=d.did,
        document=d.document,
        hash_document=d.hash_document,
        hash_ancre=d.hash_ancre,
        ancre=bool(d.hash_ancre),
    )


# --- Adhésions (A1.5) -------------------------------------------------------------------------------------


class AdhesionCreation(BaseModel):
    producteur_org_id: uuid.UUID
    cooperative_id: uuid.UUID
    date_debut: date | None = None


class AdhesionSortie(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    producteur_org_id: uuid.UUID
    cooperative_id: uuid.UUID
    date_debut: date
    date_fin: date | None
    producteur_nom: str | None = None
    cooperative_nom: str | None = None


def _sortie_adhesion(session: Session, a: Adhesion) -> AdhesionSortie:
    return AdhesionSortie.model_validate(a).model_copy(
        update={
            "producteur_nom": session.get(Organisation, a.producteur_org_id).nom,
            "cooperative_nom": session.get(Organisation, a.cooperative_id).nom,
        }
    )


def _peut_gerer_adhesion(ctx: Contexte, a_producteur: uuid.UUID, a_coop: uuid.UUID) -> bool:
    org = ctx.utilisateur.organisation_id
    return "admin" in ctx.roles or (
        org in (a_producteur, a_coop) and bool(ctx.roles.intersection({"gestionnaire_org", "producteur"}))
    )


@routeur.post("/adhesions", response_model=AdhesionSortie, status_code=201, summary="Rattacher un producteur")
def adherer(
    donnees: AdhesionCreation,
    request: Request,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    prod = session.get(Organisation, donnees.producteur_org_id)
    coop = session.get(Organisation, donnees.cooperative_id)
    if prod is None or coop is None:
        raise introuvable("Organisation")
    if prod.type_acteur != "producteur" or coop.type_acteur != "cooperative":
        raise ErreurMetier(422, "adhesion_invalide", "Une adhésion relie un producteur à une coopérative")
    if not _peut_gerer_adhesion(ctx, prod.id, coop.id):
        raise interdit("Seuls le producteur, la coopérative ou l'admin gèrent l'adhésion")
    debut = donnees.date_debut or date.today()
    # Une seule adhésion en cours : l'ancienne est close (l'historique est conservé)
    for ancienne in session.scalars(
        select(Adhesion).where(Adhesion.producteur_org_id == prod.id, Adhesion.date_fin.is_(None))
    ):
        if ancienne.cooperative_id == coop.id:
            raise ErreurMetier(409, "deja_adherent", "Le producteur est déjà membre de cette coopérative")
        ancienne.date_fin = debut
    a = Adhesion(producteur_org_id=prod.id, cooperative_id=coop.id, date_debut=debut)
    session.add(a)
    session.flush()
    journaliser(
        session, "adhesion", ctx.utilisateur, "adhesion", a.id, {"cooperative": coop.nom}, ip_client(request)
    )
    return _sortie_adhesion(session, a)


@routeur.post(
    "/adhesions/{adhesion_id}/fin", response_model=AdhesionSortie, summary="Mettre fin à une adhésion"
)
def finir_adhesion(
    adhesion_id: uuid.UUID,
    request: Request,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    a = session.get(Adhesion, adhesion_id)
    if a is None:
        raise introuvable("Adhésion")
    if not _peut_gerer_adhesion(ctx, a.producteur_org_id, a.cooperative_id):
        raise interdit()
    if a.date_fin is not None:
        raise ErreurMetier(409, "adhesion_close", "Adhésion déjà terminée")
    a.date_fin = date.today()
    journaliser(session, "adhesion_fin", ctx.utilisateur, "adhesion", a.id, ip=ip_client(request))
    return _sortie_adhesion(session, a)


@routeur.get(
    "/organisations/{organisation_id}/adhesions",
    response_model=list[AdhesionSortie],
    summary="Historique des adhésions (en tant que producteur ou coopérative)",
)
def historique_adhesions(
    organisation_id: uuid.UUID,
    en_cours: bool = False,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    requete = select(Adhesion).where(
        or_(Adhesion.producteur_org_id == organisation_id, Adhesion.cooperative_id == organisation_id)
    )
    if (
        not ctx.roles.intersection({"admin", "auditeur"})
        and ctx.utilisateur.organisation_id != organisation_id
    ):
        # Une coopérative voit l'historique de ses adhérents
        requete = requete.where(Adhesion.cooperative_id == ctx.utilisateur.organisation_id)
    if en_cours:
        requete = requete.where(Adhesion.date_fin.is_(None))
    return [
        _sortie_adhesion(session, a) for a in session.scalars(requete.order_by(Adhesion.date_debut)).all()
    ]
