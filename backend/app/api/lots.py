"""Lots (§4) et événements de la chaîne (§5) : création, QR, étiquette, fusion, division, bilan, H_n."""

import uuid
from datetime import date, datetime

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import exists, func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import Contexte, contexte_courant, ip_client
from app.core.erreurs import ErreurMetier, interdit
from app.db import obtenir_session
from app.formules.chainage import H_0, chainer, premier_ecart
from app.modeles import Evenement, Lot, LotLien, Organisation, PointControle
from app.services import lots as service
from app.services.acces import ROLES_SAISIE, organisations_rattachees, organisations_visibles
from app.services.etiquettes import etiquette_pdf, qr_png, url_scan
from app.services.geo import lat_lon
from app.services.journal import journaliser

routeur = APIRouter(tags=["Lots et chaîne"])


class LigneParcelle(BaseModel):
    parcelle_id: uuid.UUID
    quantite_kg: float = Field(gt=0)


class LotCreation(BaseModel):
    filiere: str
    parcelles: list[LigneParcelle] = Field(min_length=1)
    horodatage: datetime | None = None
    lat: float | None = None
    lon: float | None = None
    donnees: dict = {}
    nfc_id: str | None = Field(default=None, max_length=64)


class LotSortie(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    code: str
    filiere: str
    quantite_kg_initiale: float
    quantite_kg_courante: float
    statut: str
    etape_courante: str | None
    detenteur_org_id: uuid.UUID
    proprietaire_org_id: uuid.UUID
    date_peremption: date | None
    grade: str | None
    hash_courant: str
    nfc_id: str | None
    cree_le: datetime
    url_scan: str = ""
    detenteur_nom: str | None = None
    proprietaire_nom: str | None = None


def sortie_lot(session: Session, lot: Lot) -> LotSortie:
    return LotSortie.model_validate(lot).model_copy(
        update={
            "url_scan": url_scan(lot.code),
            "detenteur_nom": session.get(Organisation, lot.detenteur_org_id).nom,
            "proprietaire_nom": session.get(Organisation, lot.proprietaire_org_id).nom,
        }
    )


def peut_lire_lot(session: Session, ctx: Contexte, lot: Lot) -> bool:
    """Détenteur, propriétaire, tout acteur ayant inscrit un événement (et sa coopérative), admin, auditeur."""
    visibles = organisations_visibles(session, ctx)
    if visibles is None:
        return True
    if lot.detenteur_org_id in visibles or lot.proprietaire_org_id in visibles:
        return True
    return bool(
        session.scalar(
            select(exists().where(Evenement.lot_id == lot.id, Evenement.acteur_org_id.in_(visibles)))
        )
    )


def lot_lisible(session: Session, ctx: Contexte, identifiant: str) -> Lot:
    lot = service.lot_par_code_ou_id(session, identifiant)
    if not peut_lire_lot(session, ctx, lot):
        raise interdit("Vous n'avez pas accès à ce lot")
    return lot


def _org_saisie(session: Session, ctx: Contexte) -> Organisation:
    if not ctx.a_role(*ROLES_SAISIE):
        raise interdit("Rôle requis : producteur, agent de terrain ou gestionnaire")
    org = ctx.utilisateur.organisation
    if org is None:
        raise interdit("Utilisateur sans organisation")
    return org


@routeur.post(
    "/lots", response_model=LotSortie, status_code=201, summary="Créer un lot à partir de 1..n parcelles"
)
def creer(
    donnees: LotCreation,
    request: Request,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    org = _org_saisie(session, ctx)
    lot = service.creer_lot(
        session,
        org,
        ctx.utilisateur,
        donnees.filiere,
        [(p.parcelle_id, p.quantite_kg) for p in donnees.parcelles],
        horodatage=donnees.horodatage,
        lieu=(donnees.lat, donnees.lon) if donnees.lat is not None and donnees.lon is not None else None,
        donnees=donnees.donnees,
        nfc_id=donnees.nfc_id,
        parcelles_autorisees=None if "admin" in ctx.roles else organisations_rattachees(session, org.id),
    )
    journaliser(session, "lot_cree", ctx.utilisateur, "lot", lot.id, {"code": lot.code}, ip_client(request))
    return sortie_lot(session, lot)


@routeur.get("/lots", response_model=list[LotSortie], summary="Lots visibles (paginé)")
def lister(
    response: Response,
    filiere: str | None = None,
    statut: str | None = None,
    recherche: str | None = Query(None, description="Début du code de lot"),
    page: int = Query(1, ge=1),
    taille: int = Query(50, ge=1, le=200),
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    requete = select(Lot)
    visibles = organisations_visibles(session, ctx)
    if visibles is not None:
        requete = requete.where(
            or_(
                Lot.detenteur_org_id.in_(visibles),
                Lot.proprietaire_org_id.in_(visibles),
                exists().where(Evenement.lot_id == Lot.id, Evenement.acteur_org_id.in_(visibles)),
            )
        )
    if filiere:
        requete = requete.where(Lot.filiere == filiere)
    if statut:
        requete = requete.where(Lot.statut == statut)
    if recherche:
        requete = requete.where(Lot.code.startswith(recherche.upper()))
    response.headers["X-Total"] = str(session.scalar(select(func.count()).select_from(requete.subquery())))
    lots = session.scalars(
        requete.order_by(Lot.cree_le.desc()).offset((page - 1) * taille).limit(taille)
    ).all()
    return [sortie_lot(session, lot) for lot in lots]


@routeur.get(
    "/lots/{identifiant}", response_model=LotSortie, summary="Détail d'un lot (par code ou identifiant)"
)
def detail(
    identifiant: str, ctx: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)
):
    return sortie_lot(session, lot_lisible(session, ctx, identifiant))


@routeur.get(
    "/lots/{identifiant}/qr.png",
    summary="QR code du lot (pointe vers /scan/{code})",
    responses={200: {"content": {"image/png": {}}}},
)
def qr(
    identifiant: str, ctx: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)
):
    lot = lot_lisible(session, ctx, identifiant)
    return Response(content=qr_png(lot.code), media_type="image/png")


@routeur.get(
    "/lots/{identifiant}/etiquette.pdf",
    summary="Étiquette imprimable (PDF A6) avec QR",
    responses={200: {"content": {"application/pdf": {}}}},
)
def etiquette(
    identifiant: str, ctx: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)
):
    lot = lot_lisible(session, ctx, identifiant)
    origines = service.origine_parcellaire(session, lot)
    communes = sorted({o["commune"] for o in origines if o["commune"]})
    pdf = etiquette_pdf(
        lot.code,
        lot.filiere,
        lot.quantite_kg_courante,
        ", ".join(communes) or "—",
        lot.date_peremption.strftime("%d/%m/%Y") if lot.date_peremption else None,
        session.get(Organisation, lot.detenteur_org_id).nom,
    )
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="etiquette-{lot.code}.pdf"'},
    )


@routeur.get("/lots/{identifiant}/bilan-matiere", summary="Bilan matière du lot (formule 3)")
def bilan(
    identifiant: str, ctx: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)
):
    return service.bilan_matiere(session, lot_lisible(session, ctx, identifiant))


@routeur.get("/lots/{identifiant}/origine", summary="Parcelles d'origine (y compris héritées) et généalogie")
def origine(
    identifiant: str, ctx: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)
):
    lot = lot_lisible(session, ctx, identifiant)
    liens = session.scalars(
        select(LotLien).where(or_(LotLien.parent_id == lot.id, LotLien.enfant_id == lot.id))
    ).all()
    codes = {
        lot_.id: lot_.code
        for lot_ in session.scalars(
            select(Lot).where(Lot.id.in_({x.parent_id for x in liens} | {x.enfant_id for x in liens}))
        )
    }
    return {
        "parcelles": service.origine_parcellaire(session, lot),
        "parents": [
            {"lot": codes[x.parent_id], "type": x.type, "quantite_kg": x.quantite_kg}
            for x in liens
            if x.enfant_id == lot.id
        ],
        "enfants": [
            {"lot": codes[x.enfant_id], "type": x.type, "quantite_kg": x.quantite_kg}
            for x in liens
            if x.parent_id == lot.id
        ],
        "ascendants": [a.code for a in service.ascendants(session, lot)],
        "descendants": [d.code for d in service.descendants(session, lot)],
    }


class Fusion(BaseModel):
    lots: list[str] = Field(min_length=2, description="Codes ou identifiants des lots à fusionner")


@routeur.post("/lots/fusion", response_model=LotSortie, status_code=201, summary="Fusionner des lots")
def fusion(
    donnees: Fusion,
    request: Request,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    org = _org_saisie(session, ctx)
    enfant = service.fusionner(session, org, ctx.utilisateur, donnees.lots)
    journaliser(
        session,
        "lots_fusionnes",
        ctx.utilisateur,
        "lot",
        enfant.id,
        {"parents": donnees.lots},
        ip_client(request),
    )
    return sortie_lot(session, enfant)


class Division(BaseModel):
    quantites_kg: list[float] = Field(min_length=2)


@routeur.post(
    "/lots/{identifiant}/division", response_model=list[LotSortie], status_code=201, summary="Diviser un lot"
)
def division(
    identifiant: str,
    donnees: Division,
    request: Request,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    org = _org_saisie(session, ctx)
    enfants = service.diviser(session, org, ctx.utilisateur, identifiant, donnees.quantites_kg)
    journaliser(
        session,
        "lot_divise",
        ctx.utilisateur,
        "lot",
        identifiant,
        {"enfants": [e.code for e in enfants]},
        ip_client(request),
    )
    return [sortie_lot(session, e) for e in enfants]


# --- Événements (A5.1, A4.5) --------------------------------------------------------------------------------


class EvenementCreation(BaseModel):
    type: str = Field(description="Étape (recolte … export) ou pesee, inspection, correction")
    horodatage: datetime | None = None
    lat: float | None = None
    lon: float | None = None
    point_controle_id: uuid.UUID | None = None
    donnees: dict = {}
    quantite_entree_kg: float | None = Field(default=None, ge=0)
    quantite_sortie_kg: float | None = Field(default=None, ge=0)


class EvenementSortie(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    sequence: int
    type: str
    horodatage: datetime
    acteur_org_id: uuid.UUID
    acteur_nom: str | None = None
    lieu: list[float] | None = None
    point_controle: str | None = None
    donnees: dict
    quantite_entree_kg: float | None
    quantite_sortie_kg: float | None
    contenu_hache: dict
    hash_precedent: str
    hash: str
    signatures: dict
    ancre: bool
    tx_hash: str | None


def sortie_evenement(session: Session, e: Evenement) -> EvenementSortie:
    lieu = lat_lon(session, e.lieu)
    pc = session.get(PointControle, e.point_controle_id) if e.point_controle_id else None
    # La colonne géométrique est convertie à part (lat, lon) : on ne passe pas l'objet ORM tel quel
    champs = {
        nom: getattr(e, nom) for nom in EvenementSortie.model_fields if hasattr(e, nom) and nom != "lieu"
    }
    return EvenementSortie(
        **champs,
        acteur_nom=session.get(Organisation, e.acteur_org_id).nom,
        lieu=list(lieu) if lieu else None,
        point_controle=pc.nom if pc else None,
    )


# Types réservés aux opérations dédiées (transfert, transport, fusion…)
TYPES_LIBRES = (*service.ETAPES, "pesee", "inspection", "correction")


@routeur.post(
    "/lots/{identifiant}/evenements",
    response_model=EvenementSortie,
    status_code=201,
    summary="Ajouter un événement",
)
def ajouter_evenement(
    identifiant: str,
    donnees: EvenementCreation,
    request: Request,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    org = _org_saisie(session, ctx)
    lot = service.lot_par_code_ou_id(session, identifiant)
    if lot.detenteur_org_id != org.id and "admin" not in ctx.roles:
        raise interdit("Seul le détenteur du lot peut y inscrire un événement")
    if donnees.type not in TYPES_LIBRES:
        raise ErreurMetier(
            422,
            "type_evenement",
            f"« {donnees.type} » passe par son opération dédiée (transfert, transport, fusion, division, rappel)",
        )
    if donnees.type == "correction" and not donnees.donnees.get("corrige_sequence"):
        raise ErreurMetier(
            422, "correction_invalide", "Une correction référence l'événement corrigé (corrige_sequence)"
        )
    evt = service.ajouter_evenement(
        session,
        lot,
        donnees.type,
        org,
        ctx.utilisateur,
        horodatage=donnees.horodatage,
        lieu=(donnees.lat, donnees.lon) if donnees.lat is not None and donnees.lon is not None else None,
        point_controle_id=donnees.point_controle_id,
        donnees=donnees.donnees,
        quantite_entree_kg=donnees.quantite_entree_kg,
        quantite_sortie_kg=donnees.quantite_sortie_kg,
    )
    journaliser(
        session,
        "evenement_ajoute",
        ctx.utilisateur,
        "lot",
        lot.id,
        {"type": evt.type, "sequence": evt.sequence},
        ip_client(request),
    )
    return sortie_evenement(session, evt)


@routeur.get(
    "/lots/{identifiant}/evenements", response_model=list[EvenementSortie], summary="Historique chaîné"
)
def lister_evenements(
    identifiant: str, ctx: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)
):
    lot = lot_lisible(session, ctx, identifiant)
    evts = session.scalars(
        select(Evenement).where(Evenement.lot_id == lot.id).order_by(Evenement.sequence)
    ).all()
    return [sortie_evenement(session, e) for e in evts]


@routeur.get(
    "/lots/{identifiant}/integrite",
    summary="Recalcule la chaîne H_0 → H_n depuis les événements stockés et la compare aux hash enregistrés",
)
def integrite(
    identifiant: str, ctx: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)
):
    lot = lot_lisible(session, ctx, identifiant)
    evts = session.scalars(
        select(Evenement).where(Evenement.lot_id == lot.id).order_by(Evenement.sequence)
    ).all()
    recalcules = chainer([e.contenu_hache for e in evts])
    ecart = premier_ecart([e.contenu_hache for e in evts], [e.hash for e in evts])
    return {
        "lot": lot.code,
        "H_0": H_0,
        "nb_evenements": len(evts),
        "hash_courant": lot.hash_courant,
        "hash_recalcule": recalcules[-1] if recalcules else H_0,
        "integre": ecart is None and (recalcules[-1] if recalcules else H_0) == lot.hash_courant,
        "premier_ecart_sequence": evts[ecart].sequence if ecart is not None and ecart < len(evts) else None,
    }


@routeur.get("/points-controle", summary="Points de contrôle (port, aéroport, postes frontière, pesage)")
def points_controle(_: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)):
    return [
        {"id": p.id, "nom": p.nom, "type": p.type, "commune": p.commune, "position": lat_lon(session, p.geom)}
        for p in session.scalars(select(PointControle).order_by(PointControle.nom)).all()
    ]
