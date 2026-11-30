#!/usr/bin/env bash
# Lance TOUS les contrôles qualité (CLAUDE.md, règle n° 2) : linters, types, tests unitaires,
# d'intégration et de bout en bout. Prérequis : PostgreSQL + PostGIS accessible (DATABASE_URL_TEST)
# et, pour Playwright, l'API démarrée sur le port 8000 avec son nœud blockchain (port 8545).
# Les tests d'intégration blockchain démarrent eux-mêmes un nœud Hardhat sur le port 8546.
# Usage : bash scripts/tout_tester.sh [--sans-e2e]
set -euo pipefail
RACINE="$(cd "$(dirname "$0")/.." && pwd)"

if [ -x "$RACINE/backend/.venv/Scripts/python" ]; then PY="$RACINE/backend/.venv/Scripts/python"
elif [ -x "$RACINE/backend/.venv/bin/python" ]; then PY="$RACINE/backend/.venv/bin/python"
else PY=python; fi

echo "== Backend : ruff (lint + format) =="
(cd "$RACINE/backend" && "$PY" -m ruff check . && "$PY" -m ruff format --check .)

echo "== Backend : pytest (unitaires + intégration) =="
(cd "$RACINE/backend" && "$PY" -m pytest -p no:logging)

echo "== Blockchain : tests Hardhat et couverture (>= 90 % des lignes) =="
(cd "$RACINE/blockchain" && npx hardhat coverage && node scripts/verifier_couverture.js)

echo "== Frontend : types, lint, Vitest, build =="
(cd "$RACINE/frontend" && npx tsc -b --noEmit && npx eslint . --max-warnings 0 && npx vitest run && npx vite build)

if [ "${1:-}" != "--sans-e2e" ]; then
  echo "== Frontend : Playwright (bout en bout, mobile) =="
  (cd "$RACINE/frontend" && npx playwright test)
fi

echo "== Tous les contrôles sont passés =="
