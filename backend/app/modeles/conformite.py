"""Conformité et environnement (SPEC §3.7) : normes, certifications, audits, analyses de laboratoire,
non-conformités, rappels, documents d'export, empreinte carbone, notifications et avis des consommateurs."""

import uuid
from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.modeles.base import AvecId, Base


class Standard(Base):
    """Norme ou réglementation ; `exigences[filiere][marche]` = {obligatoire, exigences: [codes]}."""

    __tablename__ = "standard"

    code: Mapped[str] = mapped_column(String(20), primary_key=True)
    nom: Mapped[str] = mapped_column(String(200))
    organisme: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(String(1000))
    exigences: Mapped[dict] = mapped_column(JSONB, default=dict)
    duree_validite_mois: Mapped[int] = mapped_column(Integer, default=12)


class Certification(AvecId, Base):
    """Certificat d'une organisation ou d'un lot ; cycle de vie = machine à états (app/conformite/etats.py)."""

    __tablename__ = "certification"

    standard: Mapped[str] = mapped_column(ForeignKey("standard.code"), index=True)
    organisation_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("organisation.id"), index=True)
    lot_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("lot.id"), index=True)
    # demandee / inspection / validee / emise / expiree / suspendue / refusee
    statut: Mapped[str] = mapped_column(String(15), default="demandee", index=True)
    certificateur_org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organisation.id"), index=True)
    numero: Mapped[str | None] = mapped_column(String(40), unique=True)
    emise_le: Mapped[date | None] = mapped_column(Date)
    expire_le: Mapped[date | None] = mapped_column(Date, index=True)
    fichier_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("fichier.id"))  # certificat téléversé
    certificat_pdf_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("fichier.id"))  # certificat émis
    jeton_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("jeton.id"))
    rappel_j30_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    demandee_par: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("utilisateur.id"))
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Audit(AvecId, Base):
    """Étape du workflow d'une certification (une ligne par transition, avec le rapport de l'inspecteur)."""

    __tablename__ = "audit"

    certification_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("certification.id"), index=True)
    etape: Mapped[str] = mapped_column(String(15))  # action effectuée (inspecter, valider, emettre…)
    de_statut: Mapped[str] = mapped_column(String(15))
    vers_statut: Mapped[str] = mapped_column(String(15))
    inspecteur_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("utilisateur.id"))
    rapport: Mapped[dict] = mapped_column(JSONB, default=dict)
    date: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AnalyseLabo(AvecId, Base):
    """Résultat d'analyse de laboratoire comparé à la limite UE ; `simule` = laboratoire fictif [SIMULÉ]."""

    __tablename__ = "analyse_labo"

    lot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("lot.id"), index=True)
    laboratoire_org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organisation.id"), index=True)
    type: Mapped[str] = mapped_column(String(30))  # residus_pesticides / aflatoxines / humidite
    resultat: Mapped[float] = mapped_column(Float)
    limite: Mapped[float] = mapped_column(Float)
    unite: Mapped[str] = mapped_column(String(20))
    conforme: Mapped[bool] = mapped_column(Boolean)
    reference_limite: Mapped[str] = mapped_column(String(300))
    fichier_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("fichier.id"))
    simule: Mapped[bool] = mapped_column(Boolean, default=False)
    preleve_le: Mapped[date | None] = mapped_column(Date)
    saisi_par: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("utilisateur.id"))
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class NonConformite(AvecId, Base):
    """Non-conformité avec action corrective et échéance (ouverte → en_cours → cloturee)."""

    __tablename__ = "non_conformite"

    objet_type: Mapped[str] = mapped_column(String(20))  # lot / organisation / certification / parcelle
    objet_id: Mapped[str] = mapped_column(String(64), index=True)
    lot_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("lot.id"), index=True)
    organisation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organisation.id"), index=True)
    description: Mapped[str] = mapped_column(String(1000))
    gravite: Mapped[str] = mapped_column(String(10))  # mineure / majeure / critique
    action_corrective: Mapped[str | None] = mapped_column(String(1000))
    statut: Mapped[str] = mapped_column(String(10), default="ouverte", index=True)
    echeance: Mapped[date] = mapped_column(Date)
    origine: Mapped[str] = mapped_column(String(30), default="manuelle")  # manuelle / analyse_labo / audit
    creee_par: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("utilisateur.id"))
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    cloturee_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Rappel(AvecId, Base):
    """Rappel de produits : lot d'origine, lots concernés (généalogie) et notification des acteurs."""

    __tablename__ = "rappel"

    motif: Mapped[str] = mapped_column(String(500))
    lot_origine_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("lot.id"), index=True)
    lots_concernes: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)), default=list)
    details: Mapped[dict] = mapped_column(JSONB, default=dict)  # raison de chaque lot, durées mesurées
    statut: Mapped[str] = mapped_column(String(10), default="lance")  # lance / clos
    lance_par: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("utilisateur.id"))
    notifie_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DocumentExport(AvecId, Base):
    """Document d'export PDF de démonstration (non officiel), son empreinte SHA-256 étant ancrée."""

    __tablename__ = "document_export"

    lot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("lot.id"), index=True)
    # certificat_origine / phytosanitaire / fiche_tracabilite / declaration_conformite
    type: Mapped[str] = mapped_column(String(30))
    fichier_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("fichier.id"))
    hash: Mapped[str] = mapped_column(String(64), index=True)
    numero: Mapped[str] = mapped_column(String(40), unique=True)
    cree_par: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("utilisateur.id"))
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class EmpreinteCarbone(AvecId, Base):
    """Dernier calcul de l'empreinte carbone d'un lot (kg CO2e), détail par étape et par poste."""

    __tablename__ = "empreinte_carbone"

    lot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("lot.id"), unique=True)
    e_intrants: Mapped[float] = mapped_column(Float)
    e_transport: Mapped[float] = mapped_column(Float)
    e_transformation: Mapped[float] = mapped_column(Float)
    e_total: Mapped[float] = mapped_column(Float)
    details: Mapped[dict] = mapped_column(JSONB, default=dict)
    calcule_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Notification(AvecId, Base):
    """Notification d'un utilisateur. Canal « app » (dans l'application) réel ; « sms » [SIMULÉ] (sms_simule)."""

    __tablename__ = "notification"

    utilisateur_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("utilisateur.id"), index=True)
    canal: Mapped[str] = mapped_column(String(10), default="app")  # app / push / sms / email / whatsapp
    type: Mapped[str] = mapped_column(String(30), index=True)  # rappel / expiration / non_conformite…
    titre: Mapped[str] = mapped_column(String(200))
    contenu: Mapped[str] = mapped_column(String(1000))
    lien: Mapped[str | None] = mapped_column(String(300))
    objet_id: Mapped[str | None] = mapped_column(String(64))
    lu: Mapped[bool] = mapped_column(Boolean, default=False)
    envoye_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AvisProduit(AvecId, Base):
    """Avis d'un consommateur (1 à 5 étoiles), un seul par appareil, par lot et par jour (A9.6)."""

    __tablename__ = "avis_produit"
    __table_args__ = (UniqueConstraint("lot_id", "appareil_hash", "jour", name="avis_un_par_jour"),)

    lot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("lot.id"), index=True)
    note: Mapped[int] = mapped_column(Integer)
    commentaire: Mapped[str | None] = mapped_column(String(500))
    langue: Mapped[str] = mapped_column(String(5), default="fr")
    appareil_hash: Mapped[str] = mapped_column(String(64))
    jour: Mapped[date] = mapped_column(Date)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
