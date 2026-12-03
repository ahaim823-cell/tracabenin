#!/usr/bin/env sh
# Sauvegarde de la base TraçaBénin (SPEC A17.6) — format personnalisé compressé de pg_dump.
# Usage : scripts/sauvegarder.sh [fichier.dump]
#  - avec docker compose (par défaut) : pg_dump est lancé DANS le conteneur « db » (même version que le serveur) ;
#  - sans Docker (SANS_DOCKER=1) : le module Python du backend utilise le pg_dump local (PG_BIN ou PATH).
set -eu
FICHIER="${1:-sauvegardes/tracabenin-$(date +%Y%m%d-%H%M%S).dump}"
mkdir -p "$(dirname "$FICHIER")"
if [ "${SANS_DOCKER:-0}" = "1" ]; then
  (cd backend && .venv/bin/python -m app.scripts.sauvegarde sauvegarder "../$FICHIER" 2>/dev/null \
    || .venv/Scripts/python -m app.scripts.sauvegarde sauvegarder "../$FICHIER")
else
  docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -Fc --no-owner "$POSTGRES_DB"' > "$FICHIER"
fi
echo "Sauvegarde : $FICHIER ($(wc -c < "$FICHIER") octets)"
