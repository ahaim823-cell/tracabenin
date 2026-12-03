"""Point d'entrée FastAPI. Documentation OpenAPI : /docs (Swagger) et /redoc."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api import (
    acteurs,
    admin,
    auth,
    blockchain,
    communication,
    conformite,
    economie,
    finition,
    formation,
    gouvernance,
    ia,
    logistique,
    lots,
    organisations,
    parcelles,
    pilotage,
    production,
)
from app.core.config import parametres
from app.core.erreurs import installer_gestionnaires
from app.core.idempotence import MiddlewareIdempotence
from app.core.logs import configurer_logs
from app.core.metriques import MiddlewareMetriques
from app.db import moteur

PREFIXE = "/api/v1"

configurer_logs()


@asynccontextmanager
async def cycle_de_vie(_: FastAPI):
    """Démarre l'ancrage blockchain en arrière-plan (désactivable : BLOCKCHAIN_ACTIF=false)."""
    travailleur = None
    if parametres().blockchain_actif:
        from app.blockchain.travailleur import Travailleur

        travailleur = Travailleur()
        travailleur.demarrer()
    yield
    if travailleur:
        travailleur.arreter()


app = FastAPI(
    lifespan=cycle_de_vie,
    title="TraçaBénin API",
    version="0.1.0",
    description="Traçabilité agricole (anacarde, ananas, soja, karité) : blockchain + IA. "
    "Les intégrations marquées SIMULÉ ne contactent aucun service réel.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[parametres().frontend_url, "http://localhost:5173", "http://localhost:4173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
# Idempotence (synchronisation hors ligne sans doublon) puis métriques : le dernier ajouté s'exécute en premier,
# les métriques mesurent donc aussi les rejeux servis par l'idempotence.
app.add_middleware(MiddlewareIdempotence)
app.add_middleware(MiddlewareMetriques)
installer_gestionnaires(app)

for module in (
    auth,
    organisations,
    acteurs,
    parcelles,
    production,
    lots,
    logistique,
    blockchain,
    ia,
    conformite,
    economie,
    pilotage,
    communication,
    formation,
    gouvernance,
    finition,
    admin,
):
    app.include_router(module.routeur, prefix=PREFIXE)


app.include_router(finition.routeur_racine)


@app.get(f"{PREFIXE}/sante", tags=["Système"], summary="État de santé de l'API et de la base")
def sante():
    with moteur.connect() as c:
        postgis = c.execute(text("SELECT postgis_version()")).scalar()
    return {"statut": "ok", "base": "ok", "postgis": postgis, "environnement": parametres().environnement}
