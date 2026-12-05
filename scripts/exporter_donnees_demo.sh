#!/usr/bin/env bash
# Exporte la base de démonstration locale pour l'hébergement en ligne (Render), avec des secrets NEUFS.
#   - copie la base locale dans une base temporaire, la rechiffre (app.scripts.rechiffrer), puis l'exporte en SQL
#     compressé : backend/donnees_demo/tracabenin_demo.sql.gz (chargé au premier démarrage en ligne) ;
#   - écrit les nouveaux secrets dans deploiement/cle_render.txt (ignoré par git), à coller dans Render.
# Prérequis : base locale à jour (seed), outils PostgreSQL dans PG_BIN ou le PATH, connexion via PGHOST, PGPORT,
# PGUSER, PGPASSWORD (par défaut : 127.0.0.1, 5432, tracabenin).
set -euo pipefail
cd "$(dirname "$0")/.."

export PGHOST="${PGHOST:-127.0.0.1}" PGPORT="${PGPORT:-5432}" PGUSER="${PGUSER:-tracabenin}"
: "${PGPASSWORD:?Définir PGPASSWORD (mot de passe PostgreSQL local)}"
B="${PG_BIN:+$PG_BIN/}"
SOURCE="${PGDATABASE_SOURCE:-tracabenin}"
COPIE=tracabenin_export

"${B}dropdb" --if-exists "$COPIE"
"${B}createdb" "$COPIE"
"${B}pg_dump" -Fc "$SOURCE" | "${B}pg_restore" --no-owner -d "$COPIE"

PY="uv run python"
[ -x backend/.venv/Scripts/python ] && PY=.venv/Scripts/python   # Windows
[ -x backend/.venv/bin/python ] && PY=.venv/bin/python           # Linux, macOS
(cd backend && $PY -m app.scripts.rechiffrer \
  "postgresql://$PGUSER:$PGPASSWORD@$PGHOST:$PGPORT/$COPIE" ../deploiement/cle_render.txt)

mkdir -p backend/donnees_demo
"${B}pg_dump" --no-owner --no-acl -Fp "$COPIE" | gzip -9 > backend/donnees_demo/tracabenin_demo.sql.gz
"${B}dropdb" "$COPIE"
ls -l backend/donnees_demo/tracabenin_demo.sql.gz
echo "Secrets à coller dans Render : deploiement/cle_render.txt"
