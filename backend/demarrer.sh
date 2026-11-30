#!/bin/sh
# Démarrage du conteneur API : migrations, initialisation (filières, admin), données de démo, puis serveur.
set -e
alembic upgrade head
python -m app.scripts.initialiser
# Données de démonstration (idempotent) si SEED_ON_START=true
if [ "${SEED_ON_START:-false}" = "true" ]; then
  python -m app.scripts.seed
fi
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
