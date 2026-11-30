"""Schémas d'entrée et de sortie de l'API (identités, authentification)."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modeles.referentiels import ROLES, TYPES_ACTEUR

TypeActeur = Literal[TYPES_ACTEUR]  # type: ignore[valid-type]
Role = Literal[ROLES]  # type: ignore[valid-type]
Langue = Literal["fr", "en", "fon", "yo"]


class Telephone(BaseModel):
    telephone: str = Field(min_length=8, max_length=20, examples=["+22997000001"])

    @field_validator("telephone")
    @classmethod
    def _chiffres(cls, v: str) -> str:
        if sum(c.isdigit() for c in v) < 8:
            raise ValueError("numéro de téléphone invalide")
        return v


class Inscription(Telephone):
    nom: str = Field(min_length=2, max_length=200)
    langue: Langue = "fr"
    type_acteur: TypeActeur
    nom_organisation: str | None = Field(default=None, max_length=200)
    commune: str | None = Field(default=None, max_length=100)
    departement: str | None = Field(default=None, max_length=100)


class DemandeOtpReponse(BaseModel):
    message: str
    expire_dans_s: int
    # SIMULÉ : présent uniquement quand SMS_MODE=simulated, pour la démonstration
    code_demo: str | None = None
    simule: bool = False


class VerificationOtp(Telephone):
    code: str = Field(pattern=r"^\d{6}$")


class Jetons(BaseModel):
    jeton_acces: str
    jeton_refresh: str
    type: str = "bearer"
    expire_dans_s: int


class Refresh(BaseModel):
    jeton_refresh: str


class OrganisationSortie(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    type_acteur: str
    nom: str
    commune: str | None
    departement: str | None
    kyc_statut: str
    did: str | None
    parent_id: uuid.UUID | None
    cree_le: datetime


class OrganisationCreation(BaseModel):
    type_acteur: TypeActeur
    nom: str = Field(min_length=2, max_length=200)
    commune: str | None = None
    departement: str | None = None
    telephone: str | None = None
    parent_id: uuid.UUID | None = None


class OrganisationModification(BaseModel):
    nom: str | None = Field(default=None, min_length=2, max_length=200)
    commune: str | None = None
    departement: str | None = None
    profil_public: dict | None = None


class ProfilPublic(BaseModel):
    """Vue publique : aucune donnée privée (téléphone, prix) n'y figure (A1.6)."""

    id: uuid.UUID
    type_acteur: str
    nom: str
    commune: str | None
    departement: str | None
    kyc_statut: str
    profil_public: dict


class UtilisateurSortie(BaseModel):
    id: uuid.UUID
    nom: str
    telephone: str
    langue: str
    roles: list[str]
    organisation: OrganisationSortie | None
    actif: bool


class MembreCreation(Telephone):
    nom: str = Field(min_length=2, max_length=200)
    langue: Langue = "fr"
    roles: list[Role] = Field(min_length=1)


class RolesModification(BaseModel):
    roles: list[Role]


class EntreeJournal(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    horodatage: datetime
    utilisateur_id: uuid.UUID | None
    organisation_id: uuid.UUID | None
    action: str
    objet_type: str | None
    objet_id: str | None
    details: dict
