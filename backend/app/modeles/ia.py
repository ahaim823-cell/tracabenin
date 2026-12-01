"""IA (SPEC §3.6) : analyses qualité, anomalies, scores, prévisions, NDVI simulé, conversations du chatbot."""

import uuid
from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.modeles.base import AvecId, Base


class AnalyseQualite(AvecId, Base):
    """Résultat du classifieur d'images (grade A/B/C, défauts détectés, humidité estimée)."""

    __tablename__ = "analyse_qualite"

    lot_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("lot.id"), index=True)
    photo_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("fichier.id"))
    filiere: Mapped[str] = mapped_column(String(30))
    modele_version: Mapped[str] = mapped_column(String(80))
    classe: Mapped[str] = mapped_column(String(40))
    probabilites: Mapped[dict] = mapped_column(JSONB, default=dict)
    grade: Mapped[str] = mapped_column(String(2))
    humidite_estimee: Mapped[float | None] = mapped_column(Float)
    defauts: Mapped[dict] = mapped_column(JSONB, default=dict)
    mesures: Mapped[dict] = mapped_column(JSONB, default=dict)  # valeurs comparées aux seuils de la filière
    # True si le modèle est entraîné sur des données simulées (marqué [DÉMO] à l'écran)
    demo: Mapped[bool] = mapped_column(Boolean, default=False)
    organisation_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("organisation.id"), index=True)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Anomalie(AvecId, Base):
    """Anomalie détectée (règle ou modèle) : une seule ligne par (type, objet) pour que l'analyse soit rejouable."""

    __tablename__ = "anomalie"
    __table_args__ = (UniqueConstraint("type", "objet_type", "objet_id", name="anomalie_unique"),)

    type: Mapped[str] = mapped_column(String(30), index=True)
    objet_type: Mapped[str] = mapped_column(String(30))
    objet_id: Mapped[str] = mapped_column(String(64), index=True)
    lot_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("lot.id"), index=True)
    organisation_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("organisation.id"), index=True)
    score: Mapped[float] = mapped_column(Float)  # dans [0, 1]
    message: Mapped[str] = mapped_column(String(500))
    details: Mapped[dict] = mapped_column(JSONB, default=dict)
    statut: Mapped[str] = mapped_column(String(10), default="ouverte")  # ouverte / confirmee / rejetee
    detectee_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    traitee_par: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("utilisateur.id"))


class Score(AvecId, Base):
    """Dernier score calculé pour un objet (qualité de lot, conformité, risque, crédit) avec ses termes."""

    __tablename__ = "score"
    __table_args__ = (UniqueConstraint("objet_type", "objet_id", "type", name="score_unique"),)

    objet_type: Mapped[str] = mapped_column(String(30))
    objet_id: Mapped[str] = mapped_column(String(64), index=True)
    type: Mapped[str] = mapped_column(String(20))  # qualite_lot / conformite / risque / credit
    valeur: Mapped[float] = mapped_column(Float)
    details: Mapped[dict] = mapped_column(JSONB, default=dict)
    calcule_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Prevision(AvecId, Base):
    """Prévision de rendement ou de prix, avec les métriques du jeu de test (MAE, MAPE)."""

    __tablename__ = "prevision"
    __table_args__ = (UniqueConstraint("type", "filiere", "commune", name="prevision_unique"),)

    type: Mapped[str] = mapped_column(String(15))  # rendement / prix / demande
    filiere: Mapped[str] = mapped_column(String(30))
    commune: Mapped[str] = mapped_column(String(100), default="")  # vide = niveau national
    horizon: Mapped[int] = mapped_column()  # nombre de pas prévus (mois ou campagnes)
    valeurs: Mapped[dict] = mapped_column(JSONB)
    modele: Mapped[str] = mapped_column(String(80))
    demo: Mapped[bool] = mapped_column(Boolean, default=True)
    calcule_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class NdviMesure(AvecId, Base):
    """NDVI d'une parcelle à une date. SIMULÉ : réflectances générées, pas d'images Sentinel-2 réelles."""

    __tablename__ = "ndvi_mesure"
    __table_args__ = (UniqueConstraint("parcelle_id", "date", name="ndvi_par_date"),)

    parcelle_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("parcelle.id"), index=True)
    date: Mapped[date] = mapped_column(Date)
    nir: Mapped[float] = mapped_column(Float)
    rouge: Mapped[float] = mapped_column(Float)
    ndvi: Mapped[float] = mapped_column(Float)
    source: Mapped[str] = mapped_column(String(30), default="sentinel_simule")


class Conversation(AvecId, Base):
    """Historique du chatbot (utilisateur connecté ; les visiteurs ne sont pas enregistrés)."""

    __tablename__ = "conversation"

    utilisateur_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("utilisateur.id"), index=True)
    langue: Mapped[str] = mapped_column(String(5), default="fr")
    messages: Mapped[list] = mapped_column(JSONB, default=list)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    modifie_le: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
