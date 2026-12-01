"""Valeur économique (SPEC §3.8, P5) : place de marché, enchères, contrats, commandes, factures, paiements
[SIMULÉ mobile money], prix de référence, consentements, crédits, assurance indicielle [SIMULÉ météo], subventions."""

import uuid
from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.modeles.base import AvecId, Base


class Annonce(AvecId, Base):
    """Offre de vente (souvent liée à un lot) ou demande d'achat ; peut être mise aux enchères."""

    __tablename__ = "annonce"

    type: Mapped[str] = mapped_column(String(10), index=True)  # offre / demande
    filiere: Mapped[str] = mapped_column(ForeignKey("filiere.code"), index=True)
    lot_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("lot.id"), index=True)
    quantite_kg: Mapped[float] = mapped_column(Float)
    prix_fcfa_kg: Mapped[float] = mapped_column(Float)
    grade_min: Mapped[str | None] = mapped_column(String(2))
    certifications: Mapped[list] = mapped_column(JSONB, default=list)  # normes exigées ou offertes
    commune: Mapped[str | None] = mapped_column(String(100))
    departement: Mapped[str | None] = mapped_column(String(100))
    description: Mapped[str | None] = mapped_column(String(1000))
    auteur_org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organisation.id"), index=True)
    statut: Mapped[str] = mapped_column(
        String(10), default="ouverte", index=True
    )  # ouverte / attribuee / close
    # Enchère (A10.5) : la meilleure offre au moins égale au prix de réserve gagne à l'échéance
    enchere: Mapped[bool] = mapped_column(Boolean, default=False)
    date_fin: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    prix_reserve: Mapped[float | None] = mapped_column(Float)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class OffreEnchere(AvecId, Base):
    __tablename__ = "offre_enchere"

    annonce_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("annonce.id"), index=True)
    auteur_org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organisation.id"), index=True)
    montant_fcfa_kg: Mapped[float] = mapped_column(Float)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Contrat(AvecId, Base):
    """Contrat de vente signé par les deux parties (ECDSA, clés des DID) ; paiement direct ou en séquestre."""

    __tablename__ = "contrat"

    numero: Mapped[str] = mapped_column(String(40), unique=True)
    annonce_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("annonce.id"), index=True)
    vendeur_org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organisation.id"), index=True)
    acheteur_org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organisation.id"), index=True)
    lot_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("lot.id"), index=True)
    filiere: Mapped[str] = mapped_column(ForeignKey("filiere.code"))
    quantite_kg: Mapped[float] = mapped_column(Float)
    prix_fcfa_kg: Mapped[float] = mapped_column(Float)
    montant_fcfa: Mapped[float] = mapped_column(Float)
    # incoterm, lieu et date de livraison, mode de paiement (sequestre / mobile_money / virement)
    conditions: Mapped[dict] = mapped_column(JSONB, default=dict)
    message_signe: Mapped[dict] = mapped_column(JSONB, default=dict)
    signature_vendeur: Mapped[str | None] = mapped_column(String(300))
    signature_acheteur: Mapped[str | None] = mapped_column(String(300))
    # propose / signe / en_sequestre / livre / paye / annule
    statut: Mapped[str] = mapped_column(String(15), default="propose", index=True)
    escrow_tx: Mapped[str | None] = mapped_column(String(66))
    escrow_etat: Mapped[str | None] = mapped_column(String(10))  # depose / libere / rembourse
    liberation_tx: Mapped[str | None] = mapped_column(String(66))
    propose_par: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("organisation.id"))
    signe_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Commande(AvecId, Base):
    __tablename__ = "commande"

    contrat_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("contrat.id"), unique=True)
    statut: Mapped[str] = mapped_column(String(10), default="en_cours")  # en_cours / livree / payee / annulee
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Facture(AvecId, Base):
    __tablename__ = "facture"

    commande_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("commande.id"), index=True)
    numero: Mapped[str] = mapped_column(String(40), unique=True)
    montant_fcfa: Mapped[float] = mapped_column(Float)
    echeance: Mapped[date] = mapped_column(Date)
    statut: Mapped[str] = mapped_column(String(10), default="emise")  # emise / payee
    fichier_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("fichier.id"))
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Paiement(AvecId, Base):
    """Paiement [SIMULÉ] : mobile money MTN / Moov / Celtiis, virement, ou séquestre sur la blockchain locale."""

    __tablename__ = "paiement"

    reference: Mapped[str] = mapped_column(String(40), unique=True)
    objet_type: Mapped[str] = mapped_column(String(20), index=True)  # facture / credit / remboursement / ...
    objet_id: Mapped[str] = mapped_column(String(64), index=True)
    payeur_org_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("organisation.id"), index=True)
    beneficiaire_org_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("organisation.id"), index=True)
    canal: Mapped[str] = mapped_column(String(10))  # mtn / moov / celtiis / virement / sequestre
    montant_fcfa: Mapped[float] = mapped_column(Float)
    telephone_masque: Mapped[str | None] = mapped_column(String(30))
    statut: Mapped[str] = mapped_column(
        String(10), default="en_attente", index=True
    )  # en_attente / succes / echec
    motif_echec: Mapped[str | None] = mapped_column(String(200))
    simule: Mapped[bool] = mapped_column(Boolean, default=True)
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    maj_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PrixReference(AvecId, Base):
    __tablename__ = "prix_reference"
    __table_args__ = (UniqueConstraint("filiere", "marche", "date", "source", name="prix_reference_unique"),)

    filiere: Mapped[str] = mapped_column(ForeignKey("filiere.code"), index=True)
    marche: Mapped[str] = mapped_column(String(30))  # bord_champ / export_fob
    date: Mapped[date] = mapped_column(Date, index=True)  # premier jour du mois
    prix_fcfa_kg: Mapped[float] = mapped_column(Float)
    source: Mapped[str] = mapped_column(String(100))


class Consentement(AvecId, Base):
    """Partage des données d'un producteur avec un financeur ; un retrait révoque l'accès immédiatement."""

    __tablename__ = "consentement"

    producteur_org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organisation.id"), index=True)
    beneficiaire_org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organisation.id"), index=True)
    portee: Mapped[str] = mapped_column(String(30))  # score_credit / donnees_production
    accorde_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    retire_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Credit(AvecId, Base):
    __tablename__ = "credit"

    demandeur_org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organisation.id"), index=True)
    financeur_org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organisation.id"), index=True)
    type: Mapped[str] = mapped_column(String(15))  # microcredit / prefinancement / sur_contrat
    contrat_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("contrat.id"))
    montant_fcfa: Mapped[float] = mapped_column(Float)
    objet: Mapped[str] = mapped_column(String(500))
    duree_mois: Mapped[int] = mapped_column(Integer)
    taux_annuel: Mapped[float | None] = mapped_column(Float)
    # demande / accorde / refuse / rembourse
    statut: Mapped[str] = mapped_column(String(10), default="demande", index=True)
    motif: Mapped[str | None] = mapped_column(String(500))
    decide_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class EcheanceCredit(AvecId, Base):
    __tablename__ = "echeance_credit"

    credit_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("credit.id"), index=True)
    numero: Mapped[int] = mapped_column(Integer)
    date: Mapped[date] = mapped_column(Date)
    montant_fcfa: Mapped[float] = mapped_column(Float)
    capital_fcfa: Mapped[float] = mapped_column(Float)
    interets_fcfa: Mapped[float] = mapped_column(Float)
    paye_fcfa: Mapped[float] = mapped_column(Float, default=0.0)
    payee: Mapped[bool] = mapped_column(Boolean, default=False)


class PoliceAssurance(AvecId, Base):
    """Assurance indicielle : indemnité versée automatiquement si la pluie cumulée (SIMULÉE) reste sous le seuil."""

    __tablename__ = "police_assurance"

    producteur_org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organisation.id"), index=True)
    assureur_org_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("organisation.id"))
    filiere: Mapped[str] = mapped_column(ForeignKey("filiere.code"))
    commune: Mapped[str] = mapped_column(String(100))
    indice: Mapped[str] = mapped_column(String(20), default="pluie_cumulee")
    periode_debut: Mapped[date] = mapped_column(Date)
    periode_fin: Mapped[date] = mapped_column(Date)
    seuil_mm: Mapped[float] = mapped_column(Float)
    indemnite_fcfa: Mapped[float] = mapped_column(Float)
    prime_fcfa: Mapped[float] = mapped_column(Float)
    statut: Mapped[str] = mapped_column(
        String(12), default="active", index=True
    )  # active / declenchee / expiree
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Declenchement(AvecId, Base):
    __tablename__ = "declenchement"

    police_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("police_assurance.id"), unique=True)
    date: Mapped[date] = mapped_column(Date)
    valeur_indice: Mapped[float] = mapped_column(Float)
    montant_fcfa: Mapped[float] = mapped_column(Float)
    paiement_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("paiement.id"))


class Subvention(AvecId, Base):
    """Candidature d'un producteur à un programme public (programmes de démonstration FICTIFS)."""

    __tablename__ = "subvention"

    programme: Mapped[str] = mapped_column(String(40), index=True)
    beneficiaire_org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organisation.id"), index=True)
    montant_fcfa: Mapped[float] = mapped_column(Float)
    statut: Mapped[str] = mapped_column(
        String(10), default="demandee"
    )  # demandee / accordee / versee / refusee
    criteres: Mapped[dict] = mapped_column(JSONB, default=dict)  # résultat du contrôle d'éligibilité
    decide_par: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("utilisateur.id"))
    cree_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
