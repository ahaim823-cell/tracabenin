"""Blockchain : contrats déployés, file d'ancrage, nœuds validateurs, jetons ERC-721, scans de QR."""

import uuid
from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.modeles.base import AvecId, Base


class ContratBlockchain(AvecId, Base):
    """Adresse d'un contrat déployé sur un réseau (chain_id). Redéployé si le nœud local a été réinitialisé."""

    __tablename__ = "contrat_blockchain"
    __table_args__ = (UniqueConstraint("nom", "chain_id", name="contrat_par_reseau"),)

    nom: Mapped[str] = mapped_column(String(50))
    chain_id: Mapped[int] = mapped_column(BigInteger)
    adresse: Mapped[str] = mapped_column(String(42))
    tx_hash: Mapped[str | None] = mapped_column(String(66))
    # Empreinte du bytecode déployé : une nouvelle version des contrats déclenche un redéploiement
    empreinte_code: Mapped[str | None] = mapped_column(String(64))
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Ancrage(AvecId, Base):
    """Empreinte en file d'attente ou ancrée : H_n d'un lot (+ racine de Merkle), fichier ou document DID."""

    __tablename__ = "ancrage"

    objet_type: Mapped[str] = mapped_column(String(10), index=True)  # lot / fichier / did
    objet_id: Mapped[str] = mapped_column(String(64), index=True)
    lot_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("lot.id"), index=True)
    hash: Mapped[str] = mapped_column(String(64))
    racine_merkle: Mapped[str | None] = mapped_column(String(64))
    sequence: Mapped[int | None] = mapped_column(Integer)
    livraison: Mapped[bool] = mapped_column(Boolean, default=False)
    raison: Mapped[str] = mapped_column(String(30))  # type d'événement clé, « demande », « fichier »…
    statut: Mapped[str] = mapped_column(
        String(12), default="en_attente", index=True
    )  # en_attente/confirme/echec
    tentatives: Mapped[int] = mapped_column(Integer, default=0)
    erreur: Mapped[str | None] = mapped_column(String(500))
    tx_hash: Mapped[str | None] = mapped_column(String(66))
    bloc: Mapped[int | None] = mapped_column(BigInteger)
    index_chaine: Mapped[int | None] = mapped_column(
        Integer
    )  # position dans l'historique du lot sur la chaîne
    horodatage_chaine: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # block.timestamp
    contrat: Mapped[str | None] = mapped_column(String(42))  # adresse du registre utilisé
    chain_id: Mapped[int | None] = mapped_column(BigInteger)
    reseau: Mapped[str | None] = mapped_column(String(20))
    # clock_timestamp() et non now() : des ancrages créés dans une même transaction gardent leur ordre de création
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.clock_timestamp())
    prochain_essai: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Noeud(AvecId, Base):
    """Nœud validateur du consortium (coopérative, ministère, laboratoire). Multi-nœuds réel : SIMULÉ."""

    __tablename__ = "noeud"

    organisation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organisation.id"), unique=True)
    adresse: Mapped[str] = mapped_column(String(42), unique=True)
    cle_chiffree: Mapped[str] = mapped_column(String(500))
    role: Mapped[str] = mapped_column(String(20), default="validateur")
    actif: Mapped[bool] = mapped_column(Boolean, default=True)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Jeton(AvecId, Base):
    __tablename__ = "jeton"

    type: Mapped[str] = mapped_column(String(15))  # lot / certification / badge
    token_id: Mapped[int] = mapped_column(BigInteger)
    contrat: Mapped[str] = mapped_column(String(42))
    chain_id: Mapped[int] = mapped_column(BigInteger)
    objet_id: Mapped[str] = mapped_column(String(64), index=True)
    proprietaire: Mapped[str] = mapped_column(String(42))
    organisation_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("organisation.id"))
    tx_hash: Mapped[str] = mapped_column(String(66))
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class QrScan(AvecId, Base):
    """Scan public d'un QR (anti-contrefaçon, SPEC §5.14). L'IP et le navigateur ne sont gardés qu'en empreinte."""

    __tablename__ = "qr_scan"

    lot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("lot.id"), index=True)
    horodatage: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    ip_hash: Mapped[str | None] = mapped_column(String(64))
    user_agent_hash: Mapped[str | None] = mapped_column(String(64))
    pays: Mapped[str | None] = mapped_column(String(2))
    suspect: Mapped[bool] = mapped_column(Boolean, default=False)
    motif: Mapped[str | None] = mapped_column(String(200))
