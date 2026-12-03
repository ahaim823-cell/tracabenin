"""P7 Finition : synchronisation hors ligne idempotente et clés d'API des partenaires."""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.modeles.base import AvecId, Base


class RequeteIdempotente(Base):
    """Réponse mémorisée d'une écriture envoyée avec l'en-tête « Idempotency-Key ».

    Le téléphone hors ligne rejoue sa file d'attente à la reconnexion ; si une requête est rejouée (coupure
    réseau pendant la réponse, double synchronisation), le serveur renvoie la réponse mémorisée au lieu de
    recréer la récolte ou le lot : la synchronisation ne crée jamais de doublon (SPEC A3.6).
    """

    __tablename__ = "requete_idempotente"

    cle: Mapped[str] = mapped_column(String(100), primary_key=True)
    # Utilisateur porteur du jeton (None si la requête est anonyme) : une clé ne vaut que pour son auteur
    utilisateur_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("utilisateur.id"), index=True)
    methode: Mapped[str] = mapped_column(String(10))
    chemin: Mapped[str] = mapped_column(String(500))
    # SHA-256 du corps : la même clé avec un autre contenu est refusée (erreur du client, pas un rejeu)
    empreinte_corps: Mapped[str] = mapped_column(String(64))
    statut: Mapped[str] = mapped_column(String(10), default="en_cours")  # en_cours / termine
    code_http: Mapped[int | None] = mapped_column(Integer)
    reponse: Mapped[dict | list | None] = mapped_column(JSONB)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CleApi(AvecId, Base):
    """Clé d'API d'un partenaire (A18.3). Seule l'empreinte SHA-256 est conservée : la clé n'est montrée qu'une
    fois, à sa création."""

    __tablename__ = "cle_api"

    nom: Mapped[str] = mapped_column(String(200))
    organisation_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("organisation.id"), index=True)
    prefixe: Mapped[str] = mapped_column(String(12), index=True)  # affiché pour reconnaître la clé
    empreinte: Mapped[str] = mapped_column(String(64), unique=True)
    portees: Mapped[list] = mapped_column(JSONB, default=list)  # lots, passeports, statistiques
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    cree_par: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("utilisateur.id"))
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    derniere_utilisation: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    nb_appels: Mapped[int] = mapped_column(Integer, default=0)
