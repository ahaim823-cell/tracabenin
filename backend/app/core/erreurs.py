"""Erreurs métier et format de réponse uniforme {code, message, details}."""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


class ErreurMetier(Exception):
    def __init__(self, statut: int, code: str, message: str, details: dict | None = None):
        self.statut, self.code, self.message, self.details = statut, code, message, details or {}


def interdit(message: str = "Accès refusé") -> ErreurMetier:
    return ErreurMetier(403, "interdit", message)


def introuvable(objet: str) -> ErreurMetier:
    return ErreurMetier(404, "introuvable", f"{objet} introuvable")


def installer_gestionnaires(app: FastAPI) -> None:
    @app.exception_handler(ErreurMetier)
    async def _metier(_: Request, exc: ErreurMetier):
        return JSONResponse(
            status_code=exc.statut, content={"code": exc.code, "message": exc.message, "details": exc.details}
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content={"code": f"http_{exc.status_code}", "message": str(exc.detail), "details": {}},
            headers=getattr(exc, "headers", None),
        )

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=422,
            content={
                "code": "validation",
                "message": "Données invalides",
                "details": {"erreurs": jsonable(exc.errors())},
            },
        )


def jsonable(erreurs: list[dict]) -> list[dict]:
    # Les erreurs pydantic peuvent contenir des objets non sérialisables (ctx) : on garde l'essentiel
    return [{"champ": ".".join(str(x) for x in e.get("loc", [])), "message": e.get("msg")} for e in erreurs]
