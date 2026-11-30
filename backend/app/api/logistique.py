"""Stocks et entrepôts, transferts à double signature, transports, GPS, IoT [SIMULÉ], alertes."""

import uuid
from datetime import UTC, date, datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import Contexte, contexte_courant, ip_client
from app.api.lots import lot_lisible, peut_lire_lot
from app.core.erreurs import ErreurMetier, interdit, introuvable
from app.db import obtenir_session
from app.modeles import (
    Alerte,
    Entrepot,
    Lot,
    MesureIot,
    MouvementStock,
    Organisation,
    PointGps,
    Transfert,
    Transport,
)
from app.services import chaine
from app.services.acces import ROLES_SAISIE, organisations_visibles
from app.services.alertes import verifier_peremptions
from app.services.geo import lat_lon, points_ligne, wkt_point
from app.services.journal import journaliser
from app.simulateurs.trajet import ITINERAIRES, simuler_mesures, simuler_trajet

routeur = APIRouter(tags=["Logistique"])


def _org(ctx: Contexte) -> Organisation:
    if ctx.utilisateur.organisation is None:
        raise interdit("Utilisateur sans organisation")
    return ctx.utilisateur.organisation


# --- Entrepôts et stocks (A4.6) ---------------------------------------------------------------------------


class EntrepotEcriture(BaseModel):
    nom: str = Field(min_length=2, max_length=200)
    commune: str | None = None
    lat: float | None = None
    lon: float | None = None
    capacite_kg: float | None = Field(default=None, gt=0)


class EntrepotSortie(BaseModel):
    id: uuid.UUID
    organisation_id: uuid.UUID
    nom: str
    commune: str | None
    position: tuple[float, float] | None
    capacite_kg: float | None
    stock_kg: float


def _stock_par_lot(session: Session, entrepot_id: uuid.UUID) -> dict[uuid.UUID, float]:
    """Stock = Σ entrées − Σ sorties, par lot."""
    signe = case(
        (MouvementStock.sens == "entree", MouvementStock.quantite_kg), else_=-MouvementStock.quantite_kg
    )
    lignes = session.execute(
        select(MouvementStock.lot_id, func.sum(signe))
        .where(MouvementStock.entrepot_id == entrepot_id)
        .group_by(MouvementStock.lot_id)
    ).all()
    return {lot_id: float(q) for lot_id, q in lignes}


def _sortie_entrepot(session: Session, e: Entrepot) -> EntrepotSortie:
    return EntrepotSortie(
        id=e.id,
        organisation_id=e.organisation_id,
        nom=e.nom,
        commune=e.commune,
        position=lat_lon(session, e.geom),
        capacite_kg=e.capacite_kg,
        stock_kg=round(sum(_stock_par_lot(session, e.id).values()), 3),
    )


def _entrepot(session: Session, ctx: Contexte, entrepot_id: uuid.UUID) -> Entrepot:
    e = session.get(Entrepot, entrepot_id)
    if e is None:
        raise introuvable("Entrepôt")
    visibles = organisations_visibles(session, ctx)
    if visibles is not None and e.organisation_id not in visibles:
        raise interdit("Entrepôt d'une autre organisation")
    return e


@routeur.post("/entrepots", response_model=EntrepotSortie, status_code=201, summary="Créer un entrepôt")
def creer_entrepot(
    donnees: EntrepotEcriture,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    if not ctx.a_role("gestionnaire_org", "producteur"):
        raise interdit("Rôle requis : gestionnaire")
    org = _org(ctx)
    e = Entrepot(
        organisation_id=org.id,
        nom=donnees.nom,
        commune=donnees.commune,
        capacite_kg=donnees.capacite_kg,
        geom=wkt_point(donnees.lat, donnees.lon)
        if donnees.lat is not None and donnees.lon is not None
        else None,
    )
    session.add(e)
    session.flush()
    journaliser(session, "entrepot_cree", ctx.utilisateur, "entrepot", e.id)
    return _sortie_entrepot(session, e)


@routeur.get("/entrepots", response_model=list[EntrepotSortie], summary="Entrepôts visibles")
def lister_entrepots(ctx: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)):
    requete = select(Entrepot).order_by(Entrepot.nom)
    visibles = organisations_visibles(session, ctx)
    if visibles is not None:
        requete = requete.where(Entrepot.organisation_id.in_(visibles))
    return [_sortie_entrepot(session, e) for e in session.scalars(requete).all()]


@routeur.patch("/entrepots/{entrepot_id}", response_model=EntrepotSortie, summary="Modifier un entrepôt")
def modifier_entrepot(
    entrepot_id: uuid.UUID,
    donnees: EntrepotEcriture,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    e = _entrepot(session, ctx, entrepot_id)
    if e.organisation_id != ctx.utilisateur.organisation_id and "admin" not in ctx.roles:
        raise interdit()
    e.nom, e.commune, e.capacite_kg = donnees.nom, donnees.commune, donnees.capacite_kg
    if donnees.lat is not None and donnees.lon is not None:
        e.geom = wkt_point(donnees.lat, donnees.lon)
    session.flush()
    return _sortie_entrepot(session, e)


@routeur.get("/entrepots/{entrepot_id}/stock", summary="Stock de l'entrepôt par lot (Σ entrées − Σ sorties)")
def stock(
    entrepot_id: uuid.UUID,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    e = _entrepot(session, ctx, entrepot_id)
    par_lot = _stock_par_lot(session, e.id)
    lots = {lot.id: lot for lot in session.scalars(select(Lot).where(Lot.id.in_(par_lot))).all()}
    lignes = [
        {"lot_id": i, "code": lots[i].code, "filiere": lots[i].filiere, "quantite_kg": round(q, 3)}
        for i, q in par_lot.items()
        if abs(q) > 1e-9
    ]
    total = round(sum(par_lot.values()), 3)
    return {
        "entrepot": e.nom,
        "capacite_kg": e.capacite_kg,
        "stock_kg": total,
        "taux_remplissage": round(total / e.capacite_kg, 4) if e.capacite_kg else None,
        "lots": sorted(lignes, key=lambda x: x["code"]),
    }


class MouvementEcriture(BaseModel):
    entrepot_id: uuid.UUID
    lot: str = Field(description="Code ou identifiant du lot")
    sens: Literal["entree", "sortie"]
    quantite_kg: float = Field(gt=0)
    date: datetime | None = None


@routeur.post("/mouvements", status_code=201, summary="Entrée ou sortie de stock")
def mouvement(
    donnees: MouvementEcriture,
    request: Request,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    if not ctx.a_role(*ROLES_SAISIE):
        raise interdit()
    e = _entrepot(session, ctx, donnees.entrepot_id)
    if e.organisation_id != ctx.utilisateur.organisation_id and "admin" not in ctx.roles:
        raise interdit("Seule l'organisation de l'entrepôt enregistre ses mouvements")
    lot = lot_lisible(session, ctx, donnees.lot)
    par_lot = _stock_par_lot(session, e.id)
    if donnees.sens == "entree":
        if lot.detenteur_org_id != e.organisation_id:
            raise ErreurMetier(409, "lot_non_detenu", "On ne stocke que des lots dont on a la garde")
        if e.capacite_kg and sum(par_lot.values()) + donnees.quantite_kg > e.capacite_kg + 1e-6:
            raise ErreurMetier(409, "capacite_depassee", "Capacité de l'entrepôt dépassée")
    elif donnees.quantite_kg > par_lot.get(lot.id, 0.0) + 1e-6:
        raise ErreurMetier(
            409,
            "stock_insuffisant",
            f"Stock du lot {lot.code} dans cet entrepôt : {par_lot.get(lot.id, 0.0):.1f} kg",
        )
    m = MouvementStock(
        entrepot_id=e.id,
        lot_id=lot.id,
        sens=donnees.sens,
        quantite_kg=donnees.quantite_kg,
        date=donnees.date or datetime.now(UTC),
        saisi_par=ctx.utilisateur.id,
    )
    session.add(m)
    session.flush()
    journaliser(
        session,
        f"stock_{donnees.sens}",
        ctx.utilisateur,
        "lot",
        lot.id,
        {"kg": donnees.quantite_kg},
        ip_client(request),
    )
    return {"id": m.id, "stock_lot_kg": round(_stock_par_lot(session, e.id).get(lot.id, 0.0), 3)}


# --- Transferts (A5.2) ------------------------------------------------------------------------------------


class TransfertCreation(BaseModel):
    lot: str
    vers_org_id: uuid.UUID
    type: Literal["propriete", "garde"]


class TransfertSortie(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    lot_id: uuid.UUID
    de_org_id: uuid.UUID
    vers_org_id: uuid.UUID
    type: str
    statut: str
    message_signe: dict
    signature_cedant: str | None
    signature_cessionnaire: str | None
    effectif_le: datetime | None
    cree_le: datetime
    lot_code: str | None = None
    de_nom: str | None = None
    vers_nom: str | None = None


def _sortie_transfert(session: Session, t: Transfert) -> TransfertSortie:
    return TransfertSortie.model_validate(t).model_copy(
        update={
            "lot_code": session.get(Lot, t.lot_id).code,
            "de_nom": session.get(Organisation, t.de_org_id).nom,
            "vers_nom": session.get(Organisation, t.vers_org_id).nom,
        }
    )


@routeur.post(
    "/transferts", response_model=TransfertSortie, status_code=201, summary="Proposer un transfert (signé)"
)
def proposer_transfert(
    donnees: TransfertCreation,
    request: Request,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    if not ctx.a_role(*ROLES_SAISIE, "acheteur"):
        raise interdit()
    cedant = _org(ctx)
    lot = lot_lisible(session, ctx, donnees.lot)
    vers = session.get(Organisation, donnees.vers_org_id)
    if vers is None:
        raise introuvable("Organisation destinataire")
    t = chaine.creer_transfert(session, lot, cedant, vers, donnees.type)
    journaliser(
        session,
        "transfert_propose",
        ctx.utilisateur,
        "transfert",
        t.id,
        {"lot": lot.code},
        ip_client(request),
    )
    return _sortie_transfert(session, t)


@routeur.post(
    "/transferts/{transfert_id}/signer", response_model=TransfertSortie, summary="Contresigner (cessionnaire)"
)
def signer_transfert(
    transfert_id: uuid.UUID,
    request: Request,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    t = session.get(Transfert, transfert_id)
    if t is None:
        raise introuvable("Transfert")
    if not ctx.a_role(*ROLES_SAISIE, "acheteur"):
        raise interdit()
    chaine.signer_transfert(session, t, _org(ctx), ctx.utilisateur)
    journaliser(session, "transfert_effectif", ctx.utilisateur, "transfert", t.id, ip=ip_client(request))
    return _sortie_transfert(session, t)


@routeur.post(
    "/transferts/{transfert_id}/refuser", response_model=TransfertSortie, summary="Refuser ou annuler"
)
def refuser_transfert(
    transfert_id: uuid.UUID,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    t = session.get(Transfert, transfert_id)
    if t is None:
        raise introuvable("Transfert")
    if ctx.utilisateur.organisation_id not in (t.de_org_id, t.vers_org_id):
        raise interdit()
    if t.statut != "en_attente":
        raise ErreurMetier(409, "transfert_clos", f"Transfert déjà {t.statut}")
    t.statut = "refuse"
    journaliser(session, "transfert_refuse", ctx.utilisateur, "transfert", t.id)
    return _sortie_transfert(session, t)


@routeur.get("/transferts", response_model=list[TransfertSortie], summary="Mes transferts (reçus et envoyés)")
def lister_transferts(
    statut: str | None = None,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    org = ctx.utilisateur.organisation_id
    requete = select(Transfert)
    if not ctx.roles.intersection({"admin", "auditeur"}):
        requete = requete.where(or_(Transfert.de_org_id == org, Transfert.vers_org_id == org))
    if statut:
        requete = requete.where(Transfert.statut == statut)
    return [
        _sortie_transfert(session, t)
        for t in session.scalars(requete.order_by(Transfert.cree_le.desc()).limit(200))
    ]


@routeur.get(
    "/organisations-annuaire", summary="Annuaire minimal des organisations (pour choisir un destinataire)"
)
def annuaire(
    type_acteur: str | None = None,
    _: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    requete = select(Organisation).where(Organisation.kyc_statut == "verifie").order_by(Organisation.nom)
    if type_acteur:
        requete = requete.where(Organisation.type_acteur == type_acteur)
    return [
        {"id": o.id, "nom": o.nom, "type_acteur": o.type_acteur, "commune": o.commune, "did": o.did}
        for o in session.scalars(requete.limit(500)).all()
    ]


# --- Transports (A5.3, A5.5, A5.6) ---------------------------------------------------------------------------


class TransportCreation(BaseModel):
    lot: str
    vehicule: str = Field(min_length=2, max_length=50)
    chauffeur: str = Field(min_length=2, max_length=200)
    transporteur_org_id: uuid.UUID | None = None
    itineraire: list[tuple[float, float]] | None = Field(default=None, description="Points [lat, lon]")
    itineraire_predefini: str | None = Field(default=None, description="ex. savalou-cotonou")
    origine: str | None = None
    destination: str | None = None
    depart_le: datetime | None = None

    @model_validator(mode="after")
    def _itineraire(self):
        if not self.itineraire and not self.itineraire_predefini:
            raise ValueError("fournir itineraire ou itineraire_predefini")
        return self


class TransportSortie(BaseModel):
    id: uuid.UUID
    lot_id: uuid.UUID
    lot_code: str
    transporteur_org_id: uuid.UUID
    vehicule: str
    chauffeur: str
    origine: str | None
    destination: str | None
    statut: str
    depart_le: datetime | None
    arrivee_le: datetime | None
    itineraire: list[tuple[float, float]]
    preuve_livraison: dict | None


def _sortie_transport(session: Session, t: Transport) -> TransportSortie:
    return TransportSortie(
        id=t.id,
        lot_id=t.lot_id,
        lot_code=session.get(Lot, t.lot_id).code,
        transporteur_org_id=t.transporteur_org_id,
        vehicule=t.vehicule,
        chauffeur=t.chauffeur,
        origine=t.origine,
        destination=t.destination,
        statut=t.statut,
        depart_le=t.depart_le,
        arrivee_le=t.arrivee_le,
        itineraire=points_ligne(session, t.itineraire_prevu),
        preuve_livraison=t.preuve_livraison,
    )


def _transport_lisible(session: Session, ctx: Contexte, transport_id: uuid.UUID) -> Transport:
    t = chaine.transport_de(session, transport_id)
    lot = session.get(Lot, t.lot_id)
    if ctx.utilisateur.organisation_id != t.transporteur_org_id and not peut_lire_lot(session, ctx, lot):
        raise interdit("Vous n'avez pas accès à ce transport")
    return t


@routeur.get("/itineraires", summary="Itinéraires prédéfinis (démo)")
def itineraires(_: Contexte = Depends(contexte_courant)):
    return [{"code": c, "nom": v["nom"], "points": v["points"]} for c, v in ITINERAIRES.items()]


@routeur.post(
    "/transports", response_model=TransportSortie, status_code=201, summary="Organiser un transport"
)
def creer_transport(
    donnees: TransportCreation,
    request: Request,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    if not ctx.a_role(*ROLES_SAISIE):
        raise interdit()
    org = _org(ctx)
    lot = lot_lisible(session, ctx, donnees.lot)
    itineraire = donnees.itineraire
    if not itineraire:
        if donnees.itineraire_predefini not in ITINERAIRES:
            raise ErreurMetier(422, "itineraire_inconnu", "Itinéraire prédéfini inconnu")
        itineraire = ITINERAIRES[donnees.itineraire_predefini]["points"]
    transporteur = (
        session.get(Organisation, donnees.transporteur_org_id) if donnees.transporteur_org_id else org
    )
    if transporteur is None:
        raise introuvable("Transporteur")
    t = chaine.creer_transport(
        session,
        lot,
        org,
        ctx.utilisateur,
        transporteur=transporteur,
        vehicule=donnees.vehicule,
        chauffeur=donnees.chauffeur,
        itineraire=[tuple(p) for p in itineraire],
        origine=donnees.origine,
        destination=donnees.destination,
        depart_le=donnees.depart_le,
    )
    journaliser(
        session, "transport_cree", ctx.utilisateur, "transport", t.id, {"lot": lot.code}, ip_client(request)
    )
    return _sortie_transport(session, t)


@routeur.get("/transports", response_model=list[TransportSortie], summary="Transports visibles")
def lister_transports(
    statut: str | None = None,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    requete = select(Transport).order_by(Transport.cree_le.desc())
    visibles = organisations_visibles(session, ctx)
    if visibles is not None:
        requete = requete.join(Lot, Lot.id == Transport.lot_id).where(
            or_(Transport.transporteur_org_id.in_(visibles), Lot.detenteur_org_id.in_(visibles))
        )
    if statut:
        requete = requete.where(Transport.statut == statut)
    return [_sortie_transport(session, t) for t in session.scalars(requete.limit(200)).all()]


@routeur.get("/transports/{transport_id}", summary="Transport : itinéraire, trace GPS, mesures, alertes")
def detail_transport(
    transport_id: uuid.UUID,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    t = _transport_lisible(session, ctx, transport_id)
    points = session.scalars(
        select(PointGps).where(PointGps.transport_id == t.id).order_by(PointGps.horodatage)
    ).all()
    mesures = session.scalars(
        select(MesureIot).where(MesureIot.transport_id == t.id).order_by(MesureIot.horodatage)
    ).all()
    alertes = session.scalars(
        select(Alerte)
        .where(Alerte.objet_type == "transport", Alerte.objet_id == str(t.id))
        .order_by(Alerte.cree_le)
    ).all()
    return {
        **_sortie_transport(session, t).model_dump(),
        "trace": [
            {
                "horodatage": p.horodatage,
                "position": lat_lon(session, p.geom),
                "distance_km": p.distance_itineraire_km,
                "simule": p.simule,
            }
            for p in points
        ],
        "mesures": [
            {
                "type": m.type,
                "valeur": m.valeur,
                "horodatage": m.horodatage,
                "capteur": m.capteur,
                "simule": m.simule,
            }
            for m in mesures
        ],
        "alertes": [
            {"id": a.id, "type": a.type, "message": a.message, "gravite": a.gravite} for a in alertes
        ],
    }


class PointGpsEntree(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    horodatage: datetime | None = None


@routeur.post("/transports/{transport_id}/gps", summary="Positions GPS du véhicule (contrôle de déviation)")
def envoyer_gps(
    transport_id: uuid.UUID,
    points: list[PointGpsEntree],
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    t = chaine.transport_de(session, transport_id)
    chaine.exiger_acteur_transport(session, t, ctx.utilisateur.organisation_id, "admin" in ctx.roles)
    return chaine.enregistrer_points_gps(
        session, t, [(p.lat, p.lon, p.horodatage or datetime.now(UTC)) for p in points]
    )


class MesureEntree(BaseModel):
    type: Literal["temperature", "humidite", "choc", "ouverture"]
    valeur: float
    horodatage: datetime | None = None
    capteur: str = "capteur-simule"


class MesuresIot(BaseModel):
    transport_id: uuid.UUID | None = None
    entrepot_id: uuid.UUID | None = None
    mesures: list[MesureEntree] = Field(min_length=1)

    @model_validator(mode="after")
    def _cible(self):
        if (self.transport_id is None) == (self.entrepot_id is None):
            raise ValueError("fournir transport_id ou entrepot_id")
        return self


@routeur.post("/iot/mesures", summary="Mesures de capteurs IoT [SIMULÉ] (froid, humidité, chocs, ouverture)")
def mesures_iot(
    donnees: MesuresIot,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    transport = None
    if donnees.transport_id:
        transport = chaine.transport_de(session, donnees.transport_id)
        chaine.exiger_acteur_transport(
            session, transport, ctx.utilisateur.organisation_id, "admin" in ctx.roles
        )
    else:
        _entrepot(session, ctx, donnees.entrepot_id)
    resultat = chaine.enregistrer_mesures(
        session,
        transport=transport,
        entrepot_id=donnees.entrepot_id,
        mesures=[(m.type, m.valeur, m.horodatage or datetime.now(UTC), m.capteur) for m in donnees.mesures],
    )
    return {**resultat, "simule": True}


class Livraison(BaseModel):
    code_scanne: str = Field(min_length=5)
    signature_nom: str = Field(min_length=2, max_length=200)
    signature_image: str | None = Field(default=None, description="Signature manuscrite (image data URL)")
    photo_fichier_id: uuid.UUID | None = None
    lat: float | None = None
    lon: float | None = None
    horodatage: datetime | None = None


@routeur.post(
    "/transports/{transport_id}/livraison", response_model=TransportSortie, summary="Preuve de livraison"
)
def livraison(
    transport_id: uuid.UUID,
    donnees: Livraison,
    request: Request,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    t = chaine.transport_de(session, transport_id)
    chaine.exiger_acteur_transport(session, t, ctx.utilisateur.organisation_id, "admin" in ctx.roles)
    if donnees.signature_image and len(donnees.signature_image) > 200_000:
        raise ErreurMetier(413, "signature_trop_lourde", "Image de signature trop lourde")
    chaine.livrer(
        session,
        t,
        _org(ctx),
        ctx.utilisateur,
        code_scanne=donnees.code_scanne,
        signature_nom=donnees.signature_nom,
        signature_image=donnees.signature_image,
        photo_fichier_id=donnees.photo_fichier_id,
        position=(donnees.lat, donnees.lon) if donnees.lat is not None and donnees.lon is not None else None,
        horodatage=donnees.horodatage,
    )
    journaliser(session, "livraison", ctx.utilisateur, "transport", t.id, ip=ip_client(request))
    return _sortie_transport(session, t)


class Simulation(BaseModel):
    nb_points: int = Field(30, ge=2, le=500)
    vitesse_kmh: float = Field(50, gt=0, le=130)
    deviation_km: float = Field(0, ge=0, le=100)
    rupture_froid: bool = False


@routeur.post(
    "/simulateurs/transports/{transport_id}/trajet",
    summary="SIMULÉ : génère la trace GPS (et les mesures de température) d'un trajet, avec déviation en option",
)
def simuler(
    transport_id: uuid.UUID,
    donnees: Simulation,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    t = chaine.transport_de(session, transport_id)
    chaine.exiger_acteur_transport(session, t, ctx.utilisateur.organisation_id, "admin" in ctx.roles)
    itineraire = points_ligne(session, t.itineraire_prevu)
    depart = t.depart_le or datetime.now(UTC)
    points = simuler_trajet(
        itineraire,
        depart,
        nb_points=donnees.nb_points,
        vitesse_kmh=donnees.vitesse_kmh,
        deviation_km=donnees.deviation_km,
    )
    gps = chaine.enregistrer_points_gps(session, t, points, simule=True)
    mesures = chaine.enregistrer_mesures(
        session,
        transport=t,
        entrepot_id=None,
        mesures=simuler_mesures(points[0][2], points[-1][2], rupture_froid=donnees.rupture_froid),
    )
    return {"simule": True, "gps": gps, "iot": mesures, "fin_prevue": points[-1][2]}


# --- Alertes (A5.5, A5.7, A4.8) ---------------------------------------------------------------------------------


class AlerteSortie(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    type: str
    gravite: str
    message: str
    organisation_id: uuid.UUID | None
    lot_id: uuid.UUID | None
    objet_type: str | None
    objet_id: str | None
    details: dict
    statut: str
    cree_le: datetime
    traitee_le: datetime | None


@routeur.get("/alertes", response_model=list[AlerteSortie], summary="Alertes de mon périmètre")
def lister_alertes(
    statut: str | None = "ouverte",
    type: str | None = None,
    lot: str | None = None,
    page: int = Query(1, ge=1),
    taille: int = Query(50, ge=1, le=200),
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    requete = select(Alerte)
    visibles = organisations_visibles(session, ctx)
    if visibles is not None:
        requete = requete.where(Alerte.organisation_id.in_(visibles))
    if statut:
        requete = requete.where(Alerte.statut == statut)
    if type:
        requete = requete.where(Alerte.type == type)
    if lot:
        requete = requete.where(Alerte.lot_id == lot_lisible(session, ctx, lot).id)
    return session.scalars(
        requete.order_by(Alerte.cree_le.desc()).offset((page - 1) * taille).limit(taille)
    ).all()


@routeur.post(
    "/alertes/{alerte_id}/traiter", response_model=AlerteSortie, summary="Marquer une alerte traitée"
)
def traiter_alerte(
    alerte_id: uuid.UUID,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    a = session.get(Alerte, alerte_id)
    if a is None:
        raise introuvable("Alerte")
    visibles = organisations_visibles(session, ctx)
    if visibles is not None and a.organisation_id not in visibles:
        raise interdit()
    a.statut = "traitee"
    a.traitee_le = datetime.now(UTC)
    journaliser(session, "alerte_traitee", ctx.utilisateur, "alerte", a.id)
    return a


@routeur.post(
    "/alertes/verifier-peremptions", summary="Générer les alertes de péremption J-7 (tâche quotidienne)"
)
def verifier(
    jour: date | None = None,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    creees = verifier_peremptions(session, jour or date.today())
    visibles = organisations_visibles(session, ctx)
    return {"crees": len([a for a in creees if visibles is None or a.organisation_id in visibles])}
