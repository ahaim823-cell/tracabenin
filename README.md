# TraçaBénin

Plateforme de traçabilité agricole (blockchain + IA) pour l'**anacarde**, l'**ananas**, le **soja** et le **karité** au Bénin, de la parcelle à l'export.

> État : phases **P0 Fondations**, **P1 Cœur métier** et **P2 Blockchain** livrées (acteurs, KYC, DID, parcelles PostGIS, production, lots et QR, chaîne d'événements chaînés, transferts signés, transports simulés, alertes, données de démonstration). Voir [PROGRESS.md](PROGRESS.md) et [PLAN.md](PLAN.md).
> Tout ce qui est **SIMULÉ** (SMS, mobile money, satellite…) est listé honnêtement dans PROGRESS.md et dans la console d'administration.

## Démarrer en 3 commandes (Docker)

```bash
git clone <ce dépôt> && cd tracabenin
cp .env.example .env
docker compose up --build
```

| Service | Adresse |
|---|---|
| Interface (PWA, mobile d'abord) | http://localhost:5173 |
| API + documentation OpenAPI | http://localhost:8000/docs |
| Nœud blockchain Hardhat | http://localhost:8545 |

**Premier compte administrateur** : le numéro `ADMIN_TELEPHONE` du `.env` (par défaut `+22990000000`). Sur l'écran de connexion, saisissez-le : en mode démo le code OTP reçu par « SMS » est **affiché à l'écran** (SMS SIMULÉ).

Avec `SEED_ON_START=true` (valeur de `.env.example`), les données de démonstration sont chargées au démarrage : 200 producteurs, 400 parcelles, le lot vedette Savalou → Cotonou. Comptes et scénarios : [docs/DEMO.md](docs/DEMO.md).

Pour la production : remplacez `JWT_SECRET`, `POSTGRES_PASSWORD` et définissez `CHIFFREMENT_CLE` (voir `.env.example`).

## Développement sans Docker

Prérequis : Python 3.11 (via [uv](https://docs.astral.sh/uv/)), Node.js 20+, PostgreSQL 16 + PostGIS 3.

```bash
# Backend
cd backend
uv sync --python 3.11
uv run alembic upgrade head
uv run python -m app.scripts.initialiser
uv run python -m app.scripts.seed        # données de démonstration (≈ 3 min, idempotent)
uv run uvicorn app.main:app --reload --port 8000

# Frontend (autre terminal) : http://localhost:5173, /api est relayé vers le port 8000
cd frontend
npm install
npm run dev
```

Dans `.env`, faites pointer `DATABASE_URL` et `DATABASE_URL_TEST` vers votre PostgreSQL (`127.0.0.1` plutôt que `db`).

## Blockchain

En local, rien à configurer : l'API déploie les contrats sur le nœud Hardhat au démarrage et ancre les empreintes en arrière-plan. Sans Docker : `cd blockchain && npx hardhat node` dans un terminal séparé.

Déploiement sur le testnet public **Polygon Amoy** (facultatif, non vérifié faute de clé) :

```bash
cd blockchain
export AMOY_RPC_URL=https://rpc-amoy.polygon.technology
export BLOCKCHAIN_PRIVATE_KEY=0x...   # compte de test approvisionné en POL : https://faucet.polygon.technology
npm run deployer:amoy                 # adresses écrites dans blockchain/deploiements/amoy.json
```

Puis, dans `.env` : `BLOCKCHAIN_NETWORK=amoy`, `BLOCKCHAIN_RPC_URL=<URL Amoy>`, `BLOCKCHAIN_PRIVATE_KEY=<même clé>`. Ne jamais commiter de clé.

## Tests et qualité

```bash
bash scripts/tout_tester.sh            # tout : ruff, pytest, tsc, eslint, Vitest, build, Playwright
bash scripts/tout_tester.sh --sans-e2e # sans le navigateur
```

- `backend/tests/unit` : formules de [docs/FORMULES.md](docs/FORMULES.md) vérifiées par des valeurs calculées à la main.
- `backend/tests/integration` : API contre une vraie base PostgreSQL + PostGIS (base `tracabenin_test`, recréée à chaque lancement).
- `frontend/src/tests` : Vitest (composants, traductions, parcours de connexion).
- `frontend/e2e` : Playwright sur écran mobile, contre l'API réelle.
- `blockchain/test` : tests Hardhat des contrats, couverture des lignes ≥ 90 % exigée (`npm run couverture`).

## Documentation

- [SPEC.md](SPEC.md) : entités, API, règles métier, rôles, critères d'acceptation
- [PLAN.md](PLAN.md) : phases P0 → P7
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) : architecture technique
- [docs/FORMULES.md](docs/FORMULES.md) : formules et paramètres
- [docs/DEMO.md](docs/DEMO.md) : comptes de démonstration et scénarios
- [PROGRESS.md](PROGRESS.md) : avancement, éléments simulés, décisions, problèmes connus
