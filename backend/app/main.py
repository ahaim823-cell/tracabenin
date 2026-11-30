"""Point d'entrée FastAPI. Documentation OpenAPI : /docs (Swagger) et /redoc."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api import acteurs, admin, auth, logistique, lots, organisations, parcelles, production
from app.core.config import parametres
from app.core.erreurs import installer_gestionnaires
from app.core.logs import configurer_logs
from app.db import moteur

PREFIXE = "/api/v1"

configurer_logs()

app = FastAPI(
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
installer_gestionnaires(app)

for module in (auth, organisations, acteurs, parcelles, production, lots, logistique, admin):
    app.include_router(module.routeur, prefix=PREFIXE)


@app.get(f"{PREFIXE}/sante", tags=["Système"], summary="État de santé de l'API et de la base")
def sante():
    with moteur.connect() as c:
        postgis = c.execute(text("SELECT postgis_version()")).scalar()
    return {"statut": "ok", "base": "ok", "postgis": postgis, "environnement": parametres().environnement}
