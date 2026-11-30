"""Import de tous les modèles pour qu'Alembic les découvre."""

from app.modeles.base import Base
from app.modeles.filiere import Filiere, Parametre
from app.modeles.identite import (
    JournalActivite,
    Organisation,
    Otp,
    RoleUtilisateur,
    SessionUtilisateur,
    SmsSimule,
    Utilisateur,
)

__all__ = [
    "Base",
    "Filiere",
    "JournalActivite",
    "Organisation",
    "Otp",
    "Parametre",
    "RoleUtilisateur",
    "SessionUtilisateur",
    "SmsSimule",
    "Utilisateur",
]
