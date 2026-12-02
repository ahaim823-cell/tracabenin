"""P6 Pilotage : canaux de notification, messagerie, diffusions, formation, forum, litiges, rapports planifiés."""

import uuid
from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.modeles.base import AvecId, Base


class AbonnementPush(AvecId, Base):
    """Abonnement Web Push d'un navigateur (point de terminaison du service push + clés du navigateur)."""

    __tablename__ = "abonnement_push"

    utilisateur_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("utilisateur.id", ondelete="CASCADE"), index=True
    )
    endpoint: Mapped[str] = mapped_column(String(1000), unique=True)
    p256dh: Mapped[str] = mapped_column(String(200))
    auth: Mapped[str] = mapped_column(String(100))
    actif: Mapped[bool] = mapped_column(Boolean, default=True)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class EnvoiNotification(AvecId, Base):
    """Journal d'envoi par canal (A14.1) : push réel ; SMS, e-mail et WhatsApp SIMULÉS (statut « simule »)."""

    __tablename__ = "envoi_notification"

    notification_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("notification.id", ondelete="CASCADE"), index=True
    )
    utilisateur_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("utilisateur.id"), index=True)
    canal: Mapped[str] = mapped_column(String(10))  # app / push / sms / email / whatsapp
    statut: Mapped[str] = mapped_column(String(10))  # envoye / simule / echec
    destinataire: Mapped[str | None] = mapped_column(String(200))  # masqué
    detail: Mapped[str | None] = mapped_column(String(500))
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Message(AvecId, Base):
    """Messagerie interne entre deux utilisateurs (A14.3)."""

    __tablename__ = "message"

    expediteur_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("utilisateur.id"), index=True)
    destinataire_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("utilisateur.id"), index=True)
    contenu: Mapped[str] = mapped_column(String(2000))
    lu: Mapped[bool] = mapped_column(Boolean, default=False)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Diffusion(AvecId, Base):
    """Avis, campagne ou annonce d'événement/formation diffusé par une coopérative ou une institution."""

    __tablename__ = "diffusion"

    organisation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organisation.id"), index=True)
    auteur_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("utilisateur.id"))
    type: Mapped[str] = mapped_column(String(15))  # avis / campagne / evenement / formation
    titre: Mapped[str] = mapped_column(String(200))
    contenu: Mapped[str] = mapped_column(String(2000))
    cible: Mapped[dict] = mapped_column(JSONB, default=dict)  # {filiere, commune, departement}
    date_evenement: Mapped[date | None] = mapped_column(Date)
    lieu: Mapped[str | None] = mapped_column(String(200))
    nb_destinataires: Mapped[int] = mapped_column(Integer, default=0)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ResultatQuiz(AvecId, Base):
    """Tentative de quiz ; une tentative réussie (score ≥ 70 %) vaut attestation inscrite au profil (A15.3)."""

    __tablename__ = "resultat_quiz"

    utilisateur_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("utilisateur.id"), index=True)
    module: Mapped[str] = mapped_column(String(40), index=True)
    score: Mapped[float] = mapped_column(Float)
    reussi: Mapped[bool] = mapped_column(Boolean)
    numero_attestation: Mapped[str | None] = mapped_column(String(40), unique=True)
    saisi_par: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("utilisateur.id"))  # agent de terrain
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SujetForum(AvecId, Base):
    __tablename__ = "sujet_forum"

    auteur_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("utilisateur.id"), index=True)
    filiere: Mapped[str | None] = mapped_column(String(30))
    titre: Mapped[str] = mapped_column(String(200))
    contenu: Mapped[str] = mapped_column(String(3000))
    masque: Mapped[bool] = mapped_column(Boolean, default=False)  # modération
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ReponseForum(AvecId, Base):
    __tablename__ = "reponse_forum"

    sujet_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("sujet_forum.id", ondelete="CASCADE"), index=True)
    auteur_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("utilisateur.id"))
    contenu: Mapped[str] = mapped_column(String(3000))
    masque: Mapped[bool] = mapped_column(Boolean, default=False)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Litige(AvecId, Base):
    """Litige (entre deux acteurs) ou réclamation, instruit et tranché par un arbitre (A16.4)."""

    __tablename__ = "litige"

    numero: Mapped[str] = mapped_column(String(30), unique=True)
    type: Mapped[str] = mapped_column(String(15))  # litige / reclamation
    plaignant_org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organisation.id"), index=True)
    defendeur_org_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("organisation.id"), index=True)
    contrat_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("contrat.id"))
    lot_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("lot.id"))
    motif: Mapped[str] = mapped_column(String(30))  # qualite / quantite / retard / paiement / autre
    description: Mapped[str] = mapped_column(String(2000))
    # ouvert → en_instruction → resolu / rejete
    statut: Mapped[str] = mapped_column(String(15), default="ouvert", index=True)
    echanges: Mapped[list] = mapped_column(JSONB, default=list)
    decision: Mapped[str | None] = mapped_column(
        String(30)
    )  # en_faveur_plaignant / en_faveur_defendeur / accord
    motivation: Mapped[str | None] = mapped_column(String(2000))
    arbitre_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("utilisateur.id"))
    cree_par: Mapped[uuid.UUID] = mapped_column(ForeignKey("utilisateur.id"))
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    clos_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RapportPlanifie(AvecId, Base):
    """Rapport envoyé chaque semaine en notification (tâche hebdomadaire SIMULÉE, déclenchée par l'API)."""

    __tablename__ = "rapport_planifie"
    __table_args__ = (UniqueConstraint("utilisateur_id", "tableau", "format", name="rapport_unique"),)

    utilisateur_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("utilisateur.id"), index=True)
    tableau: Mapped[str] = mapped_column(String(20))  # producteur / cooperative / exportateur / institution
    format: Mapped[str] = mapped_column(String(5))  # pdf / xlsx
    prochain_envoi: Mapped[date] = mapped_column(Date)
    dernier_envoi: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    actif: Mapped[bool] = mapped_column(Boolean, default=True)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
