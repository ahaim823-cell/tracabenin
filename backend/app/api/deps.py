"""Dépendances communes : utilisateur courant et contrôle des rôles."""

import uuid
from dataclasses import dataclass

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.erreurs import ErreurMetier, interdit
from app.core.securite import lire_jeton_acces
from app.db import obtenir_session
from app.modeles import SessionUtilisateur, Utilisateur

porteur = HTTPBearer(auto_error=False)


@dataclass
class Contexte:
    utilisateur: Utilisateur
    session_id: uuid.UUID

    @property
    def roles(self) -> set[str]:
        return set(self.utilisateur.noms_roles)

    def a_role(self, *roles: str) -> bool:
        return "admin" in self.roles or bool(self.roles.intersection(roles))


def ip_client(request: Request) -> str | None:
    return request.client.host if request.client else None


def contexte_courant(
    identifiants: HTTPAuthorizationCredentials | None = Depends(porteur),
    session: Session = Depends(obtenir_session),
) -> Contexte:
    if identifiants is None:
        raise ErreurMetier(401, "non_authentifie", "Authentification requise")
    try:
        charge = lire_jeton_acces(identifiants.credentials)
    except jwt.ExpiredSignatureError as e:
        raise ErreurMetier(401, "jeton_expire", "Jeton expiré") from e
    except jwt.PyJWTError as e:
        raise ErreurMetier(401, "jeton_invalide", "Jeton invalide") from e
    # La session est vérifiée à chaque requête : une déconnexion révoque immédiatement le jeton
    s = session.get(SessionUtilisateur, uuid.UUID(charge["sid"]))
    if s is None or s.revoquee:
        raise ErreurMetier(401, "session_revoquee", "Session fermée")
    utilisateur = session.get(Utilisateur, uuid.UUID(charge["sub"]))
    if utilisateur is None or not utilisateur.actif:
        raise ErreurMetier(401, "inconnu", "Compte inactif")
    return Contexte(utilisateur=utilisateur, session_id=s.id)


def exiger_roles(*roles: str):
    """Fabrique de dépendance : l'utilisateur doit avoir l'un des rôles (l'admin passe toujours)."""

    def _verifier(ctx: Contexte = Depends(contexte_courant)) -> Contexte:
        if not ctx.a_role(*roles):
            raise interdit(f"Rôle requis : {', '.join(roles)}")
        return ctx

    return _verifier
