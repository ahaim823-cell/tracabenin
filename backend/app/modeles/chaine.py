"""Lots, généalogie, événements chaînés, stocks, transferts, transports, IoT, points de contrôle, alertes."""

import uuid
from datetime import date, datetime

from geoalchemy2 import Geometry
from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.modeles.base import AvecDates, AvecId, Base


class Lot(AvecId, AvecDates, Base):
    __tablename__ = "lot"

    code: Mapped[str] = mapped_column(String(30), unique=True)  # TB-<FIL>-<AAAA>-<6 car.>
    filiere: Mapped[str] = mapped_column(ForeignKey("filiere.code"), index=True)
    quantite_kg_initiale: Mapped[float] = mapped_column(Float)
    quantite_kg_courante: Mapped[float] = mapped_column(Float)
    # cree / en_transit / stocke / transforme / exporte / rappele / fusionne / divise
    statut: Mapped[str] = mapped_column(String(20), default="cree", index=True)
    detenteur_org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organisation.id"), index=True)
    proprietaire_org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organisation.id"), index=True)
    date_peremption: Mapped[date | None] = mapped_column(Date)
    grade: Mapped[str | None] = mapped_column(String(2))
    etape_courante: Mapped[str | None] = mapped_column(String(30))
    hash_courant: Mapped[str] = mapped_column(String(64))  # H_n
    dernier_ancrage_tx: Mapped[str | None] = mapped_column(String(66))
    nfc_id: Mapped[str | None] = mapped_column(String(64))  # [OPTION] identifiant RFID/NFC
    cree_par: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class LotParcelle(AvecId, Base):
    __tablename__ = "lot_parcelle"
    __table_args__ = (UniqueConstraint("lot_id", "parcelle_id", name="lot_parcelle_unique"),)

    lot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("lot.id"), index=True)
    parcelle_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("parcelle.id"), index=True)
    quantite_kg: Mapped[float] = mapped_column(Float)


class LotLien(AvecId, Base):
    """Généalogie : fusion (plusieurs parents → un enfant) et division (un parent → plusieurs enfants)."""

    __tablename__ = "lot_lien"

    parent_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("lot.id"), index=True)
    enfant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("lot.id"), index=True)
    type: Mapped[str] = mapped_column(String(10))  # fusion / division
    quantite_kg: Mapped[float] = mapped_column(Float)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Evenement(AvecId, Base):
    """Événement de la chaîne, immuable (trigger) et chaîné : hash = H_n = SHA-256(JSON_canonique || H_(n-1))."""

    __tablename__ = "evenement"
    __table_args__ = (UniqueConstraint("lot_id", "sequence", name="evenement_sequence"),)

    lot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("lot.id"), index=True)
    sequence: Mapped[int] = mapped_column(Integer)
    type: Mapped[str] = mapped_column(String(30))
    horodatage: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    acteur_org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organisation.id"))
    saisi_par: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    lieu = mapped_column(Geometry("POINT", srid=4326), nullable=True)
    point_controle_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("point_controle.id"))
    donnees: Mapped[dict] = mapped_column(JSONB, default=dict)
    quantite_entree_kg: Mapped[float | None] = mapped_column(Float)
    quantite_sortie_kg: Mapped[float | None] = mapped_column(Float)
    # Contenu exact qui a été haché (JSON canonique) : permet de recalculer la chaîne
    contenu_hache: Mapped[dict] = mapped_column(JSONB)
    hash_precedent: Mapped[str] = mapped_column(String(64))
    hash: Mapped[str] = mapped_column(String(64))
    signatures: Mapped[dict] = mapped_column(JSONB, default=dict)
    valide_par: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    # Rempli en P2 (ancrage blockchain)
    ancre: Mapped[bool] = mapped_column(Boolean, default=False)
    tx_hash: Mapped[str | None] = mapped_column(String(66))
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Entrepot(AvecId, AvecDates, Base):
    __tablename__ = "entrepot"

    organisation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organisation.id"), index=True)
    nom: Mapped[str] = mapped_column(String(200))
    commune: Mapped[str | None] = mapped_column(String(100))
    geom = mapped_column(Geometry("POINT", srid=4326), nullable=True)
    capacite_kg: Mapped[float | None] = mapped_column(Float)


class MouvementStock(AvecId, Base):
    __tablename__ = "mouvement_stock"

    entrepot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("entrepot.id"), index=True)
    lot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("lot.id"), index=True)
    sens: Mapped[str] = mapped_column(String(10))  # entree / sortie
    quantite_kg: Mapped[float] = mapped_column(Float)
    date: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    saisi_par: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class Transfert(AvecId, AvecDates, Base):
    """Transfert à double signature (ECDSA) : effectif seulement quand les deux parties ont signé."""

    __tablename__ = "transfert"

    lot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("lot.id"), index=True)
    de_org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organisation.id"), index=True)
    vers_org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organisation.id"), index=True)
    type: Mapped[str] = mapped_column(String(15))  # propriete / garde
    message_signe: Mapped[dict] = mapped_column(JSONB)
    signature_cedant: Mapped[str | None] = mapped_column(String(300))
    signature_cessionnaire: Mapped[str | None] = mapped_column(String(300))
    statut: Mapped[str] = mapped_column(String(15), default="en_attente")  # en_attente/effectif/refuse
    effectif_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Transport(AvecId, AvecDates, Base):
    __tablename__ = "transport"

    lot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("lot.id"), index=True)
    transporteur_org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organisation.id"), index=True)
    vehicule: Mapped[str] = mapped_column(String(50))
    chauffeur: Mapped[str] = mapped_column(String(200))
    origine: Mapped[str | None] = mapped_column(String(200))
    destination: Mapped[str | None] = mapped_column(String(200))
    itineraire_prevu = mapped_column(Geometry("LINESTRING", srid=4326))
    statut: Mapped[str] = mapped_column(String(15), default="planifie")  # planifie / en_cours / livre
    depart_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    arrivee_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    preuve_livraison: Mapped[dict | None] = mapped_column(JSONB)


class PointGps(Base):
    __tablename__ = "point_gps"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    transport_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("transport.id"), index=True)
    horodatage: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    geom = mapped_column(Geometry("POINT", srid=4326))
    distance_itineraire_km: Mapped[float | None] = mapped_column(Float)
    simule: Mapped[bool] = mapped_column(Boolean, default=False)


class MesureIot(Base):
    """SIMULÉ : mesures de capteurs (aucun capteur physique n'est connecté)."""

    __tablename__ = "mesure_iot"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    transport_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("transport.id"), index=True)
    entrepot_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("entrepot.id"), index=True)
    capteur: Mapped[str] = mapped_column(String(50), default="capteur-simule")
    type: Mapped[str] = mapped_column(String(15))  # temperature / humidite / choc / ouverture
    valeur: Mapped[float] = mapped_column(Float)
    horodatage: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    simule: Mapped[bool] = mapped_column(Boolean, default=True)


class PointControle(AvecId, Base):
    __tablename__ = "point_controle"

    nom: Mapped[str] = mapped_column(String(200), unique=True)
    type: Mapped[str] = mapped_column(String(30))  # port / aeroport / poste_frontiere / pesage
    commune: Mapped[str | None] = mapped_column(String(100))
    geom = mapped_column(Geometry("POINT", srid=4326))


class Alerte(AvecId, Base):
    """Alerte métier : deviation, froid, delai, peremption, rappel_pesticide, bilan_matiere, choc, ouverture."""

    __tablename__ = "alerte"

    type: Mapped[str] = mapped_column(String(30), index=True)
    gravite: Mapped[str] = mapped_column(String(10), default="moyenne")  # faible / moyenne / haute
    message: Mapped[str] = mapped_column(String(500))
    organisation_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("organisation.id"), index=True)
    lot_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("lot.id"), index=True)
    objet_type: Mapped[str | None] = mapped_column(String(30))
    objet_id: Mapped[str | None] = mapped_column(String(64))
    # Clé de déduplication : une même alerte n'est pas créée deux fois tant qu'elle est ouverte
    cle: Mapped[str | None] = mapped_column(String(200), index=True)
    details: Mapped[dict] = mapped_column(JSONB, default=dict)
    statut: Mapped[str] = mapped_column(String(10), default="ouverte")  # ouverte / traitee
    # P6 : l'alerte a été transmise en notification aux utilisateurs de l'organisation
    notifiee: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    traitee_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
