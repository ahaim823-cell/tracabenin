#!/bin/sh
# Démarrage sur Render : nœud blockchain local, données de démonstration (premier démarrage seulement), puis API.
set -e

# 1. Nœud Hardhat, accessible seulement depuis le conteneur. Il repart de zéro à chaque redémarrage :
#    l'API redéploie alors les contrats et refait tous les ancrages en arrière-plan (voir assurer_deploiement).
#    Hardhat doit être lancé DEPUIS son dossier (il y cherche hardhat.config.js), d'où le sous-shell.
#    Mémoire plafonnée : l'offre gratuite donne 512 Mo pour l'API ET le nœud.
#    Ses messages vont dans /tmp/hardhat.log (il journalise chaque appel) ; en cas d'arrêt, les dernières lignes
#    sont recopiées dans le journal de Render et le nœud est relancé (l'API refait alors les ancrages).
export NODE_OPTIONS="--max-old-space-size=200"
lancer_noeud() {
  (cd /blockchain && exec node node_modules/hardhat/internal/cli/bootstrap.js node --hostname 127.0.0.1 --port 8545) \
    >> /tmp/hardhat.log 2>&1 &
  echo $! > /tmp/hardhat.pid
  echo "[noeud] lancé (pid $(cat /tmp/hardhat.pid))"
}
surveiller_noeud() {
  while true; do
    sleep 15
    if ! kill -0 "$(cat /tmp/hardhat.pid)" 2>/dev/null; then
      echo "[noeud] ARRÊTÉ ; dernières lignes de son journal :"
      tail -n 40 /tmp/hardhat.log | sed 's/^/[noeud] /'
      lancer_noeud
    fi
  done
}
lancer_noeud
surveiller_noeud &

python - <<'FIN' || { echo "[noeud] journal :"; tail -n 40 /tmp/hardhat.log | sed 's/^/[noeud] /'; }
import json, time, urllib.request
corps = json.dumps({"jsonrpc": "2.0", "method": "eth_chainId", "params": [], "id": 1}).encode()
for _ in range(120):
    try:
        urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8545", corps, {"Content-Type": "application/json"}), timeout=2)
        print("Nœud blockchain prêt", flush=True)
        break
    except Exception:
        time.sleep(1)
else:
    print("Nœud blockchain injoignable : l'API démarre quand même, les ancrages attendront", flush=True)
    raise SystemExit(1)
FIN

# 2. Base vide (premier démarrage) : chargement de l'export de démonstration (données FICTIVES)
DEMO=/app/donnees_demo/tracabenin_demo.sql.gz
if [ -f "$DEMO" ]; then
  VIDE=$(psql "$DATABASE_URL" -tAc "SELECT to_regclass('public.alembic_version') IS NULL")
  if [ "$VIDE" = "t" ]; then
    echo "Base vide : chargement des données de démonstration…"
    gunzip -c "$DEMO" | psql "$DATABASE_URL" -q -v ON_ERROR_STOP=1 > /dev/null
    echo "Données de démonstration chargées"
  fi
fi

# 3. Migrations, initialisation, API (port imposé par Render)
alembic upgrade head
python -m app.scripts.initialiser
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}"
