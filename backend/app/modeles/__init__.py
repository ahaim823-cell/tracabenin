"""Import de tous les modèles pour qu'Alembic les découvre."""

from app.modeles.acteurs import Adhesion, DidDocument, Fichier, KycDocument
from app.modeles.base import Base
from app.modeles.blockchain import Ancrage, ContratBlockchain, Jeton, Noeud, QrScan
from app.modeles.chaine import (
    Alerte,
    Entrepot,
    Evenement,
    Lot,
    LotLien,
    LotParcelle,
    MesureIot,
    MouvementStock,
    PointControle,
    PointGps,
    Transfert,
    Transport,
)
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
from app.modeles.production import (
    ActiviteCulturale,
    CultureHistorique,
    Exploitation,
    Intrant,
    Parcelle,
    Photo,
    Recolte,
)

__all__ = [
    "Ancrage",
    "ContratBlockchain",
    "Jeton",
    "Noeud",
    "QrScan",
    "ActiviteCulturale",
    "Adhesion",
    "Alerte",
    "CultureHistorique",
    "DidDocument",
    "Entrepot",
    "Evenement",
    "Exploitation",
    "Fichier",
    "Intrant",
    "KycDocument",
    "Lot",
    "LotLien",
    "LotParcelle",
    "MesureIot",
    "MouvementStock",
    "Parcelle",
    "Photo",
    "PointControle",
    "PointGps",
    "Recolte",
    "Transfert",
    "Transport",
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
