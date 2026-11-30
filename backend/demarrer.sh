#!/bin/sh
# Démarrage du conteneur API : migrations, initialisation (filières, admin), puis serveur.
set -e
alembic upgrade head
python -m app.scripts.initialiser
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
