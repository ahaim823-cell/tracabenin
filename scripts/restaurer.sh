#!/usr/bin/env sh
# Restauration d'une sauvegarde dans une base NEUVE (jamais d'écrasement de la base en service).
# Usage : scripts/restaurer.sh fichier.dump [nom_de_la_nouvelle_base]
# Ensuite : vérifier la base restaurée, puis pointer DATABASE_URL dessus et redémarrer le backend.
set -eu
FICHIER="$1"
BASE="${2:-tracabenin_restauree}"
if [ "${SANS_DOCKER:-0}" = "1" ]; then
  (cd backend && .venv/bin/python -m app.scripts.sauvegarde restaurer "../$FICHIER" "$BASE" 2>/dev/null \
    || .venv/Scripts/python -m app.scripts.sauvegarde restaurer "../$FICHIER" "$BASE")
else
  docker compose exec -T db sh -c "createdb -U \"\$POSTGRES_USER\" '$BASE'"
  docker compose exec -T db sh -c "pg_restore -U \"\$POSTGRES_USER\" --no-owner --exit-on-error -d '$BASE'" < "$FICHIER"
fi
echo "Restaurée dans la base $BASE"
