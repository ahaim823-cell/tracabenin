"""Exploitations et parcelles (PostGIS) : polygone GeoJSON ou marche GPS, chevauchement, carte, photos."""

import io
import uuid
from datetime import UTC, date, datetime
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Query, Request, Response, UploadFile
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.api.acteurs import enregistrer_fichier
from app.api.deps import Contexte, contexte_courant, ip_client
from app.core.erreurs import ErreurMetier, introuvable
from app.db import obtenir_session
from app.modeles import (
    CultureHistorique,
    Exploitation,
    LotParcelle,
    Organisation,
    Parcelle,
    Photo,
)
from app.services.acces import exiger_saisie_pour, exiger_visible, organisations_visibles
from app.services.alertes import valeur_parametre
from app.services.geo import anneau_depuis_geojson, chevauchements, geojson, mesurer, wkt_polygone
from app.services.journal import journaliser

routeur = APIRouter(tags=["Exploitations et parcelles"])

Mode = Literal["conventionnel", "conversion_bio", "bio"]


# --- Exploitations (A2.1) -----------------------------------------------------------------------------


class ExploitationEcriture(BaseModel):
    organisation_id: uuid.UUID | None = None
    nom: str = Field(min_length=2, max_length=200)
    commune: str | None = None
    superficie_ha: float | None = Field(default=None, ge=0)
    cultures: list[str] = []
    historique: dict = {}


class ExploitationSortie(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    organisation_id: uuid.UUID
    nom: str
    commune: str | None
    superficie_ha: float | None
    cultures: list
    historique: dict
    superficie_mesuree_ha: float = 0
    nb_parcelles: int = 0
    varietes: list[str] = []


def _sortie_exploitation(session: Session, e: Exploitation) -> ExploitationSortie:
    parcelles = session.scalars(select(Parcelle).where(Parcelle.exploitation_id == e.id)).all()
    return ExploitationSortie.model_validate(e).model_copy(
        update={
            "superficie_mesuree_ha": round(sum(p.superficie_ha for p in parcelles), 4),
            "nb_parcelles": len(parcelles),
            "varietes": sorted({v for p in parcelles for v in (p.varietes or [])}),
        }
    )


@routeur.post(
    "/exploitations", response_model=ExploitationSortie, status_code=201, summary="Créer une exploitation"
)
def creer_exploitation(
    donnees: ExploitationEcriture,
    request: Request,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    org_id = donnees.organisation_id or ctx.utilisateur.organisation_id
    org = session.get(Organisation, org_id) if org_id else None
    if org is None:
        raise introuvable("Organisation")
    exiger_saisie_pour(session, ctx, org.id)
    e = Exploitation(**donnees.model_dump(exclude={"organisation_id"}), organisation_id=org.id)
    session.add(e)
    session.flush()
    journaliser(session, "exploitation_creee", ctx.utilisateur, "exploitation", e.id, ip=ip_client(request))
    return _sortie_exploitation(session, e)


@routeur.get("/exploitations", response_model=list[ExploitationSortie], summary="Exploitations visibles")
def lister_exploitations(
    organisation_id: uuid.UUID | None = None,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    requete = select(Exploitation).order_by(Exploitation.nom)
    visibles = organisations_visibles(session, ctx)
    if visibles is not None:
        requete = requete.where(Exploitation.organisation_id.in_(visibles))
    if organisation_id:
        requete = requete.where(Exploitation.organisation_id == organisation_id)
    return [_sortie_exploitation(session, e) for e in session.scalars(requete.limit(500)).all()]


def _exploitation(session: Session, ctx: Contexte, exploitation_id: uuid.UUID) -> Exploitation:
    e = session.get(Exploitation, exploitation_id)
    if e is None:
        raise introuvable("Exploitation")
    exiger_visible(session, ctx, e.organisation_id, "cette exploitation")
    return e


@routeur.get(
    "/exploitations/{exploitation_id}", response_model=ExploitationSortie, summary="Fiche exploitation"
)
def detail_exploitation(
    exploitation_id: uuid.UUID,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    return _sortie_exploitation(session, _exploitation(session, ctx, exploitation_id))


@routeur.patch("/exploitations/{exploitation_id}", response_model=ExploitationSortie, summary="Modifier")
def modifier_exploitation(
    exploitation_id: uuid.UUID,
    donnees: ExploitationEcriture,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    e = _exploitation(session, ctx, exploitation_id)
    exiger_saisie_pour(session, ctx, e.organisation_id)
    for champ, valeur in donnees.model_dump(exclude={"organisation_id"}, exclude_unset=True).items():
        setattr(e, champ, valeur)
    journaliser(session, "exploitation_modifiee", ctx.utilisateur, "exploitation", e.id)
    return _sortie_exploitation(session, e)


# --- Parcelles (A2.2, A2.5, A2.6) -------------------------------------------------------------------------


class Geometrie(BaseModel):
    """Soit un polygone GeoJSON, soit une « marche » : suite de points GPS [lat, lon] relevés en marchant."""

    geojson: dict | None = None
    points_marche: list[tuple[float, float]] | None = None

    @model_validator(mode="after")
    def _une_source(self):
        if (self.geojson is None) == (self.points_marche is None):
            raise ValueError("fournir soit geojson, soit points_marche")
        return self

    def points(self) -> list[tuple[float, float]]:
        return anneau_depuis_geojson(self.geojson) if self.geojson else list(self.points_marche or [])


class ParcelleCreation(Geometrie):
    exploitation_id: uuid.UUID
    nom: str = Field(min_length=1, max_length=200)
    filiere: str
    varietes: list[str] = []
    commune: str | None = None
    departement: str | None = None
    statut_foncier: str | None = Field(default=None, max_length=50)
    mode: Mode = "conventionnel"
    date_conversion: date | None = None


class ParcelleModification(BaseModel):
    nom: str | None = None
    varietes: list[str] | None = None
    statut_foncier: str | None = None
    mode: Mode | None = None
    date_conversion: date | None = None
    geojson: dict | None = None
    points_marche: list[tuple[float, float]] | None = None
    # Agroforesterie et biodiversité (A13.2, A13.5)
    arbres_par_ha: float | None = Field(default=None, ge=0, le=2000)
    especes_arbres: list[str] | None = Field(default=None, max_length=30)


class ParcelleSortie(BaseModel):
    id: uuid.UUID
    exploitation_id: uuid.UUID
    organisation_id: uuid.UUID
    nom: str
    filiere: str
    varietes: list[str]
    superficie_ha: float
    commune: str | None
    departement: str | None
    statut_foncier: str | None
    mode: str
    date_conversion: date | None
    methode_saisie: str
    arbres_par_ha: float | None = None
    especes_arbres: list[str] = []
    geojson: dict | None = None


def sortie_parcelle(session: Session, p: Parcelle, avec_geometrie: bool = True) -> ParcelleSortie:
    return ParcelleSortie(
        id=p.id,
        exploitation_id=p.exploitation_id,
        organisation_id=p.organisation_id,
        nom=p.nom,
        filiere=p.filiere,
        varietes=list(p.varietes or []),
        superficie_ha=round(p.superficie_ha, 4),
        commune=p.commune,
        departement=p.departement,
        statut_foncier=p.statut_foncier,
        mode=p.mode,
        date_conversion=p.date_conversion,
        methode_saisie=p.methode_saisie,
        arbres_par_ha=p.arbres_par_ha,
        especes_arbres=list(p.especes_arbres or []),
        geojson=geojson(session, p.geom) if avec_geometrie else None,
    )


def _controler_geometrie(
    session: Session,
    points: list[tuple[float, float]],
    organisation_id: uuid.UUID,
    exclure: uuid.UUID | None = None,
) -> tuple[str, float]:
    wkt = wkt_polygone(points)
    valide, superficie = mesurer(session, wkt)
    if not valide:
        raise ErreurMetier(422, "polygone_invalide", "Le contour se croise lui-même : retracez la parcelle")
    if superficie <= 0:
        raise ErreurMetier(422, "polygone_invalide", "Superficie nulle")
    seuil = float(valeur_parametre(session, "chevauchement_max", 0.05))
    conflits = [c for c in chevauchements(session, wkt, organisation_id, exclure) if c["part"] > seuil]
    if conflits:
        pire = max(conflits, key=lambda c: c["part"])
        raise ErreurMetier(
            409,
            "chevauchement",
            f"Cette parcelle recouvre {pire['part'] * 100:.0f} % de la parcelle « {pire['nom']} » d'un autre "
            f"producteur (maximum autorisé : {seuil * 100:.0f} %). Vérifiez le contour.",
            {"conflits": conflits, "seuil": seuil},
        )
    return wkt, superficie


def _parcelle(session: Session, ctx: Contexte, parcelle_id: uuid.UUID) -> Parcelle:
    p = session.get(Parcelle, parcelle_id)
    if p is None:
        raise introuvable("Parcelle")
    exiger_visible(session, ctx, p.organisation_id, "cette parcelle")
    return p


@routeur.post("/parcelles", response_model=ParcelleSortie, status_code=201, summary="Créer une parcelle")
def creer_parcelle(
    donnees: ParcelleCreation,
    request: Request,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    e = session.get(Exploitation, donnees.exploitation_id)
    if e is None:
        raise introuvable("Exploitation")
    exiger_saisie_pour(session, ctx, e.organisation_id)
    from app.services.lots import filiere_de

    filiere_de(session, donnees.filiere)
    if donnees.mode == "conversion_bio" and donnees.date_conversion is None:
        raise ErreurMetier(422, "date_conversion_requise", "Indiquez la date de début de conversion bio")
    wkt, superficie = _controler_geometrie(session, donnees.points(), e.organisation_id)
    p = Parcelle(
        exploitation_id=e.id,
        organisation_id=e.organisation_id,
        nom=donnees.nom,
        filiere=donnees.filiere,
        varietes=donnees.varietes,
        geom=wkt,
        superficie_ha=superficie,
        commune=donnees.commune or e.commune,
        departement=donnees.departement,
        statut_foncier=donnees.statut_foncier,
        mode=donnees.mode,
        date_conversion=donnees.date_conversion,
        methode_saisie="marche" if donnees.points_marche else "polygone",
    )
    session.add(p)
    session.flush()
    journaliser(
        session,
        "parcelle_creee",
        ctx.utilisateur,
        "parcelle",
        p.id,
        {"superficie_ha": round(superficie, 4), "methode": p.methode_saisie},
        ip_client(request),
    )
    return sortie_parcelle(session, p)


@routeur.post(
    "/parcelles/verifier-chevauchement",
    summary="Tester un contour avant enregistrement : superficie et recouvrements avec d'autres producteurs",
)
def verifier_chevauchement(
    donnees: Geometrie,
    organisation_id: uuid.UUID | None = None,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    org = organisation_id or ctx.utilisateur.organisation_id
    wkt = wkt_polygone(donnees.points())
    valide, superficie = mesurer(session, wkt)
    seuil = float(valeur_parametre(session, "chevauchement_max", 0.05))
    conflits = chevauchements(session, wkt, org) if valide else []
    return {
        "valide": valide,
        "superficie_ha": round(superficie, 4),
        "seuil": seuil,
        "conflits": conflits,
        "accepte": valide and all(c["part"] <= seuil for c in conflits),
    }


@routeur.get("/parcelles", response_model=list[ParcelleSortie], summary="Parcelles visibles (paginé)")
def lister_parcelles(
    response: Response,
    filiere: str | None = None,
    commune: str | None = None,
    exploitation_id: uuid.UUID | None = None,
    page: int = Query(1, ge=1),
    taille: int = Query(50, ge=1, le=500),
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    requete = select(Parcelle)
    visibles = organisations_visibles(session, ctx)
    if visibles is not None:
        requete = requete.where(Parcelle.organisation_id.in_(visibles))
    if filiere:
        requete = requete.where(Parcelle.filiere == filiere)
    if commune:
        requete = requete.where(Parcelle.commune == commune)
    if exploitation_id:
        requete = requete.where(Parcelle.exploitation_id == exploitation_id)
    response.headers["X-Total"] = str(session.scalar(select(func.count()).select_from(requete.subquery())))
    lignes = session.scalars(requete.order_by(Parcelle.nom).offset((page - 1) * taille).limit(taille)).all()
    return [sortie_parcelle(session, p, avec_geometrie=False) for p in lignes]


@routeur.get("/parcelles/carte", summary="Carte des parcelles : GeoJSON FeatureCollection (filtre bbox)")
def carte(
    bbox: str | None = Query(None, description="lon_min,lat_min,lon_max,lat_max"),
    filiere: str | None = None,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    conditions = ["TRUE"]
    valeurs: dict = {}
    visibles = organisations_visibles(session, ctx)
    if visibles is not None:
        if not visibles:
            return {"type": "FeatureCollection", "features": []}
        conditions.append("p.organisation_id = ANY(:orgs)")
        valeurs["orgs"] = list(visibles)
    if bbox:
        try:
            x1, y1, x2, y2 = (float(v) for v in bbox.split(","))
        except ValueError as e:
            raise ErreurMetier(422, "bbox_invalide", "bbox = lon_min,lat_min,lon_max,lat_max") from e
        conditions.append("p.geom && ST_MakeEnvelope(:x1, :y1, :x2, :y2, 4326)")
        valeurs.update(x1=x1, y1=y1, x2=x2, y2=y2)
    if filiere:
        conditions.append("p.filiere = :filiere")
        valeurs["filiere"] = filiere
    # Une seule requête SQL qui produit directement le GeoJSON : la carte des 400 parcelles de démo se charge
    # en quelques dizaines de millisecondes (A2.4), sans conversion intermédiaire en objets Python
    collection = session.scalar(
        text(
            "SELECT json_build_object('type', 'FeatureCollection', 'features', COALESCE(json_agg(json_build_object("
            "'type', 'Feature', 'geometry', ST_AsGeoJSON(p.geom, 6)::json, 'properties', json_build_object("
            "'id', p.id, 'nom', p.nom, 'filiere', p.filiere, 'commune', p.commune, "
            "'superficie_ha', round(p.superficie_ha::numeric, 3), 'mode', p.mode, 'producteur', o.nom))), '[]'::json))::text"
            " FROM (SELECT * FROM parcelle p WHERE " + " AND ".join(conditions) + " LIMIT 5000) p"
            " JOIN organisation o ON o.id = p.organisation_id"
        ),
        valeurs,
    )
    return Response(content=collection, media_type="application/json")


@routeur.get(
    "/parcelles/{parcelle_id}", response_model=ParcelleSortie, summary="Détail d'une parcelle (GeoJSON)"
)
def detail_parcelle(
    parcelle_id: uuid.UUID,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    return sortie_parcelle(session, _parcelle(session, ctx, parcelle_id))


@routeur.patch(
    "/parcelles/{parcelle_id}", response_model=ParcelleSortie, summary="Modifier (dont conversion bio)"
)
def modifier_parcelle(
    parcelle_id: uuid.UUID,
    donnees: ParcelleModification,
    request: Request,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    p = _parcelle(session, ctx, parcelle_id)
    exiger_saisie_pour(session, ctx, p.organisation_id)
    changements = donnees.model_dump(exclude_unset=True, exclude={"geojson", "points_marche"})
    mode = changements.get("mode", p.mode)
    date_conv = changements.get("date_conversion", p.date_conversion)
    if mode == "conversion_bio" and date_conv is None:
        raise ErreurMetier(422, "date_conversion_requise", "Indiquez la date de début de conversion bio")
    for champ, valeur in changements.items():
        setattr(p, champ, valeur)
    if donnees.geojson is not None or donnees.points_marche is not None:
        g = Geometrie(geojson=donnees.geojson, points_marche=donnees.points_marche)
        wkt, superficie = _controler_geometrie(session, g.points(), p.organisation_id, exclure=p.id)
        p.geom = wkt
        p.superficie_ha = superficie
        changements["geometrie"] = True
    session.flush()
    journaliser(
        session,
        "parcelle_modifiee",
        ctx.utilisateur,
        "parcelle",
        p.id,
        {"champs": sorted(changements)},
        ip_client(request),
    )
    return sortie_parcelle(session, p)


@routeur.delete("/parcelles/{parcelle_id}", status_code=204, summary="Supprimer une parcelle sans lot")
def supprimer_parcelle(
    parcelle_id: uuid.UUID,
    request: Request,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    p = _parcelle(session, ctx, parcelle_id)
    exiger_saisie_pour(session, ctx, p.organisation_id)
    if session.scalar(select(func.count()).select_from(LotParcelle).where(LotParcelle.parcelle_id == p.id)):
        raise ErreurMetier(
            409, "parcelle_tracee", "Des lots proviennent de cette parcelle : suppression impossible"
        )
    from app.modeles import ActiviteCulturale, Intrant, Recolte

    activites = session.scalars(
        select(ActiviteCulturale.id).where(ActiviteCulturale.parcelle_id == p.id)
    ).all()
    for modele, condition in (
        (Recolte, Recolte.parcelle_id == p.id),
        (Intrant, Intrant.activite_id.in_(activites)),
        (ActiviteCulturale, ActiviteCulturale.parcelle_id == p.id),
        (CultureHistorique, CultureHistorique.parcelle_id == p.id),
    ):
        for obj in session.scalars(select(modele).where(condition)).all():
            session.delete(obj)
        # Pas de relation ORM entre ces tables : on vide dans l'ordre des clés étrangères
        session.flush()
    session.delete(p)
    journaliser(
        session, "parcelle_supprimee", ctx.utilisateur, "parcelle", parcelle_id, ip=ip_client(request)
    )
    return Response(status_code=204)


# --- Historique des cultures (A2.6) -------------------------------------------------------------------------


class HistoriqueEcriture(BaseModel):
    campagne: str = Field(pattern=r"^\d{4}(-\d{4})?$")
    filiere: str
    rendement_t_ha: float | None = Field(default=None, ge=0)


class HistoriqueSortie(HistoriqueEcriture):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID


@routeur.get(
    "/parcelles/{parcelle_id}/historique", response_model=list[HistoriqueSortie], summary="Cultures passées"
)
def lire_historique(
    parcelle_id: uuid.UUID,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    _parcelle(session, ctx, parcelle_id)
    return session.scalars(
        select(CultureHistorique)
        .where(CultureHistorique.parcelle_id == parcelle_id)
        .order_by(CultureHistorique.campagne)
    ).all()


@routeur.post(
    "/parcelles/{parcelle_id}/historique", response_model=HistoriqueSortie, status_code=201, summary="Ajouter"
)
def ajouter_historique(
    parcelle_id: uuid.UUID,
    donnees: HistoriqueEcriture,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    p = _parcelle(session, ctx, parcelle_id)
    exiger_saisie_pour(session, ctx, p.organisation_id)
    h = CultureHistorique(parcelle_id=p.id, **donnees.model_dump())
    session.add(h)
    session.flush()
    return h


# --- Photos géolocalisées (A2.3) ---------------------------------------------------------------------------


class PhotoSortie(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    objet_type: str
    objet_id: uuid.UUID
    fichier_id: uuid.UUID
    lat: float | None
    lon: float | None
    prise_le: datetime | None
    source_position: str


def _exif(contenu: bytes) -> tuple[float | None, float | None, datetime | None]:
    """Position et date de prise de vue lues dans les métadonnées EXIF, si présentes."""
    try:
        from PIL import Image

        image = Image.open(io.BytesIO(contenu))
        exif = image.getexif()
        gps = exif.get_ifd(0x8825)
        lat = lon = None
        if gps and 2 in gps and 4 in gps:

            def degres(valeurs, ref) -> float:
                d, m, s = (float(v) for v in valeurs)
                signe = -1 if ref in ("S", "W") else 1
                return signe * (d + m / 60 + s / 3600)

            lat = degres(gps[2], gps.get(1, "N"))
            lon = degres(gps[4], gps.get(3, "E"))
        brut = exif.get_ifd(0x8769).get(36867) or exif.get(306)
        prise = datetime.strptime(brut, "%Y:%m:%d %H:%M:%S").replace(tzinfo=UTC) if brut else None
        return lat, lon, prise
    except Exception:  # noqa: BLE001 — une image sans EXIF lisible n'est pas une erreur
        return None, None, None


@routeur.post(
    "/photos", response_model=PhotoSortie, status_code=201, summary="Photo géolocalisée (EXIF ou navigateur)"
)
def ajouter_photo(
    request: Request,
    objet_type: Literal["parcelle", "recolte", "lot", "transport", "exploitation"] = Form(...),
    objet_id: uuid.UUID = Form(...),
    lat: float | None = Form(None),
    lon: float | None = Form(None),
    prise_le: datetime | None = Form(None),
    fichier: UploadFile = File(...),
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    f = enregistrer_fichier(session, fichier, ctx.utilisateur)
    if not f.type_mime.startswith("image/"):
        raise ErreurMetier(415, "type_fichier", "Une photo est attendue")
    source = "navigateur" if lat is not None and lon is not None else "aucune"
    exif_lat, exif_lon, exif_date = _exif(f.contenu)
    if source == "aucune" and exif_lat is not None:
        lat, lon, source = exif_lat, exif_lon, "exif"
    photo = Photo(
        objet_type=objet_type,
        objet_id=objet_id,
        fichier_id=f.id,
        lat=lat,
        lon=lon,
        prise_le=prise_le or exif_date or datetime.now(UTC),
        source_position=source,
    )
    session.add(photo)
    session.flush()
    journaliser(
        session,
        "photo_ajoutee",
        ctx.utilisateur,
        objet_type,
        objet_id,
        {"source": source},
        ip_client(request),
    )
    return photo


@routeur.get("/photos", response_model=list[PhotoSortie], summary="Photos d'un objet")
def lister_photos(
    objet_type: str,
    objet_id: uuid.UUID,
    _: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    return session.scalars(
        select(Photo)
        .where(Photo.objet_type == objet_type, Photo.objet_id == objet_id)
        .order_by(Photo.cree_le)
    ).all()
