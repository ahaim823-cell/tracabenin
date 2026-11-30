"""Sécurité : jetons JWT, empreintes (HMAC) et chiffrement des données personnelles au repos."""

import base64
import hashlib
import hmac
import logging
import secrets
import uuid
from datetime import UTC, datetime, timedelta

import jwt
from cryptography.fernet import Fernet

from app.core.config import parametres

log = logging.getLogger(__name__)


def _cle_fernet() -> bytes:
    cle = parametres().chiffrement_cle
    if cle:
        return cle.encode()
    # Repli pour que `cp .env.example .env && docker compose up` fonctionne sans configuration :
    # clé dérivée de JWT_SECRET. Acceptable en démo, à remplacer en production (documenté).
    brut = hashlib.sha256(("chiffrement:" + parametres().jwt_secret).encode()).digest()
    return base64.urlsafe_b64encode(brut)


def chiffrer(texte: str | None) -> str | None:
    if texte is None:
        return None
    return Fernet(_cle_fernet()).encrypt(texte.encode()).decode()


def dechiffrer(jeton: str | None) -> str | None:
    if jeton is None:
        return None
    return Fernet(_cle_fernet()).decrypt(jeton.encode()).decode()


def empreinte(valeur: str) -> str:
    """HMAC-SHA256 déterministe : permet de rechercher un téléphone chiffré sans le déchiffrer."""
    return hmac.new(parametres().jwt_secret.encode(), valeur.encode(), hashlib.sha256).hexdigest()


def normaliser_telephone(tel: str) -> str:
    """Format international sans espaces. Un numéro béninois sans indicatif reçoit +229."""
    chiffres = "".join(c for c in tel if c.isdigit() or c == "+")
    if chiffres.startswith("00"):
        chiffres = "+" + chiffres[2:]
    if not chiffres.startswith("+"):
        chiffres = "+229" + chiffres
    return chiffres


def generer_otp() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def generer_refresh() -> str:
    return secrets.token_urlsafe(48)


def creer_jeton_acces(utilisateur_id: uuid.UUID, session_id: uuid.UUID, roles: list[str]) -> str:
    maintenant = datetime.now(UTC)
    charge = {
        "sub": str(utilisateur_id),
        "sid": str(session_id),
        "roles": roles,
        "iat": maintenant,
        "exp": maintenant + timedelta(minutes=parametres().jwt_expire_minutes),
    }
    return jwt.encode(charge, parametres().jwt_secret, algorithm="HS256")


def lire_jeton_acces(jeton: str) -> dict:
    return jwt.decode(jeton, parametres().jwt_secret, algorithms=["HS256"])
