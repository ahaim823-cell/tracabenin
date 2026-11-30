"""Acteurs (P1) : fichiers déposés, KYC, adhésions producteur ↔ coopérative, identité décentralisée (DID)."""

import uuid
from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, Integer, LargeBinary, String, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.modeles.base import AvecDates, AvecId, Base


class Fichier(AvecId, Base):
    """Fichier déposé (pièce KYC, photo, preuve de livraison). Contenu stocké en base : simple et portable."""

    __tablename__ = "fichier"

    nom: Mapped[str] = mapped_column(String(255))
    type_mime: Mapped[str] = mapped_column(String(100))
    taille: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    contenu: Mapped[bytes] = mapped_column(LargeBinary)
    cree_par: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class KycDocument(AvecId, AvecDates, Base):
    __tablename__ = "kyc_document"

    organisation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organisation.id"), index=True)
    type: Mapped[str] = mapped_column(String(30))  # piece_identite / attestation_coop / telephone
    fichier_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("fichier.id"))
    statut: Mapped[str] = mapped_column(String(20), default="en_attente")  # en_attente / verifie / rejete
    motif: Mapped[str | None] = mapped_column(String(500))
    verifie_par: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("utilisateur.id"))
    verifie_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Adhesion(AvecId, AvecDates, Base):
    """Rattachement d'un producteur à une coopérative ; date_fin nulle = adhésion en cours (historique conservé)."""

    __tablename__ = "adhesion"

    producteur_org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organisation.id"), index=True)
    cooperative_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organisation.id"), index=True)
    date_debut: Mapped[date] = mapped_column(Date)
    date_fin: Mapped[date | None] = mapped_column(Date)


class DidDocument(AvecId, AvecDates, Base):
    """Identité décentralisée W3C : did:tracabenin:<empreinte de la clé publique>.

    La clé privée ECDSA (P-256) de l'organisation sert à signer les transferts ; elle est chiffrée au repos.
    """

    __tablename__ = "did_document"

    did: Mapped[str] = mapped_column(String(120), unique=True)
    organisation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organisation.id"), unique=True)
    cle_publique: Mapped[str] = mapped_column(String(2000))  # PEM
    cle_privee_chiffree: Mapped[str] = mapped_column(String(4000))
    document: Mapped[dict] = mapped_column(JSONB)
    hash_document: Mapped[str] = mapped_column(String(64))
    # Transaction d'ancrage de l'empreinte du document sur la blockchain (P2)
    hash_ancre: Mapped[str | None] = mapped_column(String(66))
    # Compte Ethereum de l'organisation (détenteur de ses jetons ERC-721), clé chiffrée au repos
    adresse_eth: Mapped[str | None] = mapped_column(String(42))
    cle_eth_chiffree: Mapped[str | None] = mapped_column(String(500))
