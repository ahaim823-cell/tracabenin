"""Écritures idempotentes (en-tête « Idempotency-Key ») pour la synchronisation hors ligne (SPEC A3.6).

Le téléphone met en file d'attente (IndexedDB) les saisies faites sans réseau, chacune avec une clé unique
tirée au moment de la saisie. À la reconnexion, il rejoue la file. Si une requête arrive deux fois (réponse
perdue, double synchronisation, deux onglets), la deuxième reçoit la réponse mémorisée de la première,
avec l'en-tête « Idempotent-Replay: true » : la récolte ou le lot n'est jamais créé deux fois.

Règles :
- seules les réponses 2xx sont mémorisées ; un échec (jeton expiré, validation…) libère la clé pour réessayer ;
- une clé appartient à l'utilisateur qui l'a utilisée et à un chemin : réutilisée ailleurs → 409 ;
- même clé, même chemin, corps différent → 422 (erreur du client, pas un rejeu).
"""

import hashlib
import json
import uuid

import jwt
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.core.securite import lire_jeton_acces

METHODES = {"POST", "PUT", "PATCH", "DELETE"}


def _erreur(statut: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"code": code, "message": message, "details": {}}, status_code=statut)


def _utilisateur(request: Request) -> uuid.UUID | None:
    """Auteur de la requête d'après son jeton (la validité de la session est contrôlée ensuite par la route)."""
    entete = request.headers.get("authorization", "")
    if not entete.lower().startswith("bearer "):
        return None
    try:
        return uuid.UUID(lire_jeton_acces(entete[7:])["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None


def _reserver(cle: str, uid, methode: str, chemin: str, empreinte: str):
    """Réserve la clé (ligne « en_cours »). Renvoie None si elle est neuve, sinon la ligne existante."""
    from app.db import FabriqueSession
    from app.modeles import RequeteIdempotente

    with FabriqueSession() as s:
        s.add(
            RequeteIdempotente(
                cle=cle, utilisateur_id=uid, methode=methode, chemin=chemin, empreinte_corps=empreinte
            )
        )
        try:
            s.commit()
            return None
        except IntegrityError:
            s.rollback()
            existante = s.get(RequeteIdempotente, cle)
            s.expunge(existante)
            return existante


def _terminer(cle: str, code_http: int | None, reponse) -> None:
    """Mémorise la réponse (succès) ou libère la clé (échec : code_http None)."""
    from app.db import FabriqueSession
    from app.modeles import RequeteIdempotente

    with FabriqueSession() as s:
        ligne = s.get(RequeteIdempotente, cle)
        if ligne is None:
            return
        if code_http is None:
            s.delete(ligne)
        else:
            ligne.statut = "termine"
            ligne.code_http = code_http
            ligne.reponse = reponse
        s.commit()


class MiddlewareIdempotence(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        cle = request.headers.get("idempotency-key")
        if not cle or request.method not in METHODES:
            return await call_next(request)
        if not 8 <= len(cle) <= 100:
            return _erreur(422, "cle_idempotence_invalide", "Idempotency-Key : 8 à 100 caractères")
        corps = await request.body()
        empreinte = hashlib.sha256(corps).hexdigest()
        uid = _utilisateur(request)
        chemin = request.url.path
        existante = await run_in_threadpool(_reserver, cle, uid, request.method, chemin, empreinte)
        if existante is not None:
            if (
                existante.utilisateur_id != uid
                or existante.chemin != chemin
                or existante.methode != request.method
            ):
                return _erreur(
                    409, "cle_idempotence_reutilisee", "Cette clé d'idempotence a déjà servi ailleurs"
                )
            if existante.empreinte_corps != empreinte:
                return _erreur(
                    422, "cle_idempotence_conflit", "Même clé d'idempotence avec un contenu différent"
                )
            if existante.statut != "termine":
                return _erreur(409, "requete_en_cours", "Requête identique en cours de traitement")
            return JSONResponse(
                existante.reponse, status_code=existante.code_http, headers={"Idempotent-Replay": "true"}
            )

        try:
            reponse = await call_next(request)
        except Exception:
            await run_in_threadpool(_terminer, cle, None, None)
            raise
        contenu = b"".join([morceau async for morceau in reponse.body_iterator])
        type_contenu = reponse.headers.get("content-type", "application/json")
        memoriser = 200 <= reponse.status_code < 300 and type_contenu.startswith("application/json")
        donnees = None
        if memoriser:
            try:
                donnees = json.loads(contenu) if contenu else None
            except ValueError:
                memoriser = False
        await run_in_threadpool(_terminer, cle, reponse.status_code if memoriser else None, donnees)
        return Response(
            content=contenu,
            status_code=reponse.status_code,
            headers={k: v for k, v in reponse.headers.items() if k.lower() != "content-length"},
        )
