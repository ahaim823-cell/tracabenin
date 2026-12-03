"""Identités : organisations, utilisateurs, rôles, OTP, sessions, SMS simulés, journal d'activité."""

import uuid
from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.modeles.base import AvecDates, AvecId, Base


class Organisation(AvecId, AvecDates, Base):
    __tablename__ = "organisation"

    type_acteur: Mapped[str] = mapped_column(String(30), index=True)
    nom: Mapped[str] = mapped_column(String(200))
    commune: Mapped[str | None] = mapped_column(String(100))
    departement: Mapped[str | None] = mapped_column(String(100))
    # Téléphone de contact chiffré au repos (A17.1)
    telephone_chiffre: Mapped[str | None] = mapped_column(String(500))
    did: Mapped[str | None] = mapped_column(String(120), unique=True)
    kyc_statut: Mapped[str] = mapped_column(String(20), default="en_attente")
    profil_public: Mapped[dict] = mapped_column(JSONB, default=dict)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("organisation.id"))

    utilisateurs: Mapped[list["Utilisateur"]] = relationship(back_populates="organisation")


class Utilisateur(AvecId, AvecDates, Base):
    __tablename__ = "utilisateur"

    # Le téléphone sert d'identifiant : on stocke une empreinte HMAC (recherche) et une version chiffrée
    telephone_hash: Mapped[str] = mapped_column(String(64), unique=True)
    telephone_chiffre: Mapped[str] = mapped_column(String(500))
    nom: Mapped[str] = mapped_column(String(200))
    langue: Mapped[str] = mapped_column(String(5), default="fr")
    organisation_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("organisation.id"), index=True)
    actif: Mapped[bool] = mapped_column(Boolean, default=True)
    biometrie_active: Mapped[bool] = mapped_column(Boolean, default=False)
    # P6 : canaux de notification choisis (app toujours ; push, sms, email, whatsapp) et e-mail chiffré
    preferences_notification: Mapped[dict] = mapped_column(
        JSONB, default=lambda: {"canaux": ["app", "push"]}, server_default='{"canaux": ["app", "push"]}'
    )
    email_chiffre: Mapped[str | None] = mapped_column(String(500))
    # P7 : date d'anonymisation (droit de retrait, A17.7) ; le compte est alors désactivé et vidé
    anonymise_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    organisation: Mapped[Organisation | None] = relationship(back_populates="utilisateurs")
    roles: Mapped[list["RoleUtilisateur"]] = relationship(
        back_populates="utilisateur", cascade="all, delete-orphan", lazy="selectin"
    )

    @property
    def noms_roles(self) -> list[str]:
        return sorted({r.role for r in self.roles})


class RoleUtilisateur(AvecId, Base):
    __tablename__ = "role_utilisateur"
    __table_args__ = (UniqueConstraint("utilisateur_id", "role", "organisation_id", name="role_unique"),)

    utilisateur_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("utilisateur.id", ondelete="CASCADE"))
    role: Mapped[str] = mapped_column(String(30))
    organisation_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("organisation.id"))

    utilisateur: Mapped[Utilisateur] = relationship(back_populates="roles")


class Otp(AvecId, Base):
    __tablename__ = "otp"

    telephone_hash: Mapped[str] = mapped_column(String(64), index=True)
    code_hash: Mapped[str] = mapped_column(String(64))
    expire_le: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    tentatives: Mapped[int] = mapped_column(Integer, default=0)
    utilise: Mapped[bool] = mapped_column(Boolean, default=False)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SessionUtilisateur(AvecId, Base):
    __tablename__ = "session"

    utilisateur_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("utilisateur.id", ondelete="CASCADE"))
    refresh_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expire_le: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoquee: Mapped[bool] = mapped_column(Boolean, default=False)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SmsSimule(AvecId, Base):
    """SIMULÉ : boîte d'envoi des SMS. Aucun SMS n'est réellement envoyé."""

    __tablename__ = "sms_simule"

    telephone_masque: Mapped[str] = mapped_column(String(30))
    telephone_hash: Mapped[str] = mapped_column(String(64), index=True)
    contenu: Mapped[str] = mapped_column(String(500))
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class JournalActivite(Base):
    """Journal append-only : un trigger PostgreSQL interdit UPDATE et DELETE (A16.3)."""

    __tablename__ = "journal_activite"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    horodatage: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    utilisateur_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    organisation_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    action: Mapped[str] = mapped_column(String(80))
    objet_type: Mapped[str | None] = mapped_column(String(50))
    objet_id: Mapped[str | None] = mapped_column(String(64))
    details: Mapped[dict] = mapped_column(JSONB, default=dict)
    ip_hash: Mapped[str | None] = mapped_column(String(64))
