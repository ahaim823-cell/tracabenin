"""Exploitations, parcelles (PostGIS) et collecte de production."""

import uuid
from datetime import date, datetime

from geoalchemy2 import Geometry
from sqlalchemy import Date, DateTime, Float, ForeignKey, Integer, String, func
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.modeles.base import AvecDates, AvecId, Base


class Exploitation(AvecId, AvecDates, Base):
    __tablename__ = "exploitation"

    organisation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organisation.id"), index=True)
    nom: Mapped[str] = mapped_column(String(200))
    commune: Mapped[str | None] = mapped_column(String(100))
    # Superficie déclarée ; la superficie mesurée est la somme des parcelles
    superficie_ha: Mapped[float | None] = mapped_column(Float)
    cultures: Mapped[list] = mapped_column(JSONB, default=list)
    historique: Mapped[dict] = mapped_column(JSONB, default=dict)


class Parcelle(AvecId, AvecDates, Base):
    __tablename__ = "parcelle"

    exploitation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("exploitation.id"), index=True)
    # Organisation du producteur (dénormalisée : contrôle d'accès et chevauchement rapides)
    organisation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organisation.id"), index=True)
    nom: Mapped[str] = mapped_column(String(200))
    filiere: Mapped[str] = mapped_column(ForeignKey("filiere.code"), index=True)
    varietes: Mapped[list[str]] = mapped_column(ARRAY(String(100)), default=list)
    geom = mapped_column(Geometry("POLYGON", srid=4326, spatial_index=True))
    # Superficie calculée par PostGIS sur l'ellipsoïde (ST_Area(geography)) en hectares
    superficie_ha: Mapped[float] = mapped_column(Float)
    commune: Mapped[str | None] = mapped_column(String(100), index=True)
    departement: Mapped[str | None] = mapped_column(String(100))
    statut_foncier: Mapped[str | None] = mapped_column(String(50))
    mode: Mapped[str] = mapped_column(String(20), default="conventionnel")  # conventionnel/conversion_bio/bio
    date_conversion: Mapped[date | None] = mapped_column(Date)
    methode_saisie: Mapped[str] = mapped_column(String(20), default="polygone")  # polygone / marche
    # Agroforesterie et biodiversité (A13.2, A13.5) : arbres par hectare, espèces présentes
    arbres_par_ha: Mapped[float | None] = mapped_column(Float)
    especes_arbres: Mapped[list] = mapped_column(JSONB, default=list)


class Photo(AvecId, Base):
    __tablename__ = "photo"

    objet_type: Mapped[str] = mapped_column(String(30))
    objet_id: Mapped[uuid.UUID] = mapped_column(index=True)
    fichier_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("fichier.id"))
    lat: Mapped[float | None] = mapped_column(Float)
    lon: Mapped[float | None] = mapped_column(Float)
    prise_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source_position: Mapped[str] = mapped_column(
        String(20), default="navigateur"
    )  # exif / navigateur / aucune
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CultureHistorique(AvecId, Base):
    __tablename__ = "culture_historique"

    parcelle_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("parcelle.id"), index=True)
    campagne: Mapped[str] = mapped_column(String(20))  # ex. 2025-2026
    filiere: Mapped[str] = mapped_column(String(30))
    rendement_t_ha: Mapped[float | None] = mapped_column(Float)


class ActiviteCulturale(AvecId, AvecDates, Base):
    __tablename__ = "activite_culturale"

    parcelle_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("parcelle.id"), index=True)
    # semis / entretien / traitement / irrigation / recolte / pratique_durable
    type: Mapped[str] = mapped_column(String(30))
    date: Mapped[date] = mapped_column(Date, index=True)
    details: Mapped[dict] = mapped_column(JSONB, default=dict)
    saisi_par: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("utilisateur.id"))
    canal: Mapped[str] = mapped_column(String(20), default="web")  # web / hors_ligne / ussd / voix


class Intrant(AvecId, Base):
    __tablename__ = "intrant"

    activite_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("activite_culturale.id"), index=True)
    nom: Mapped[str] = mapped_column(String(200))
    categorie: Mapped[str] = mapped_column(String(20))  # engrais / pesticide / semence
    dose: Mapped[float] = mapped_column(Float)
    unite: Mapped[str] = mapped_column(String(20))
    fournisseur: Mapped[str | None] = mapped_column(String(200))
    # Délai avant récolte (pesticides) : sert au rappel J-1 (A3.9)
    delai_avant_recolte_j: Mapped[int | None] = mapped_column(Integer)


class Recolte(AvecId, AvecDates, Base):
    __tablename__ = "recolte"

    parcelle_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("parcelle.id"), index=True)
    activite_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("activite_culturale.id"))
    date: Mapped[date] = mapped_column(Date)
    quantite_kg: Mapped[float] = mapped_column(Float)
    # Rendement estimé en t/ha = quantité / superficie de la parcelle
    rendement_estime: Mapped[float | None] = mapped_column(Float)
