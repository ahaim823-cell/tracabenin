# TraçaBénin

Plateforme de traçabilité agricole (blockchain + IA) pour l'**anacarde**, l'**ananas**, le **soja** et le **karité** (et le cacao, ajouté par configuration) au Bénin, de la parcelle à l'export.

> État : **toutes les phases P0 → P7 sont livrées** — identités et KYC, parcelles PostGIS, production, lots et QR,
> chaîne d'événements chaînés et ancrés sur la blockchain, vérificateur public, IA (qualité par photo, fraudes,
> prévisions, chatbot), conformité et passeport UE, place de marché et séquestre, pilotage et notifications,
> formation, gouvernance, PWA hors ligne, USSD, voix, API partenaires, jumeau numérique. Voir [PROGRESS.md](PROGRESS.md).
> Tout ce qui est **SIMULÉ** ou **DÉMO** (SMS, mobile money, satellite, USSD opérateur…) est listé honnêtement dans
> PROGRESS.md et dans la console d'administration (« Modules simulés »).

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

Avec `SEED_ON_START=true` (valeur de `.env.example`), les données de démonstration sont chargées au démarrage : 200 producteurs, 400 parcelles, ≈ 1 000 lots, 34 fraudes injectées, le lot vedette Savalou → Cotonou (≈ 10 min sur une petite machine). **Script de démo de 5 minutes**, comptes et scénarios : [docs/DEMO.md](docs/DEMO.md).

Pour la production : remplacez `JWT_SECRET`, `POSTGRES_PASSWORD` et définissez `CHIFFREMENT_CLE` (voir `.env.example`).

## Développement sans Docker

Prérequis : Python 3.11 (via [uv](https://docs.astral.sh/uv/)), Node.js 20+, PostgreSQL 16 + PostGIS 3.

```bash
# Backend
cd backend
uv sync --python 3.11
uv run alembic upgrade head
uv run python -m app.scripts.initialiser
uv run python -m app.scripts.seed        # données de démonstration (≈ 10 min, idempotent)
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

## Exploitation

| Besoin | Commande / adresse |
|---|---|
| Métriques Prometheus | http://localhost:8000/metriques (jeton facultatif `METRIQUES_JETON`) |
| Logs | JSON sur la sortie standard (`docker compose logs backend`) |
| Sauvegarde | `bash scripts/sauvegarder.sh` → `sauvegardes/tracabenin-<date>.dump` |
| Restauration (base neuve) | `bash scripts/restaurer.sh sauvegardes/<fichier>.dump tracabenin_restauree` |
| Vérifier une sauvegarde | `cd backend && uv run python -m app.scripts.sauvegarde verifier <fichier>.dump` |
| API partenaires | clé créée dans Administration → « Clés d'API des partenaires » ; en-tête `X-Cle-Api` ; voir `/docs` |
| Mesure de la détection de fraudes | `cd backend && uv run python -m app.scripts.evaluer_detection` |
| TLS en production | reverse proxy (exemple Caddy) : [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#tls-en-production-a171) |

## Tests et qualité

```bash
bash scripts/tout_tester.sh            # tout : ruff, pytest, tsc, eslint, Vitest, build, Playwright
bash scripts/tout_tester.sh --sans-e2e # sans le navigateur
```

- `backend/tests/unit` : formules de [docs/FORMULES.md](docs/FORMULES.md) vérifiées par des valeurs calculées à la main.
- `backend/tests/integration` : API contre une vraie base PostgreSQL + PostGIS (base `tracabenin_test`, recréée à chaque lancement).
- `frontend/src/tests` : Vitest (composants, traductions, parcours de connexion).
- `frontend/e2e` : Playwright sur écran mobile, contre l'API réelle, sur le **build de production** (`vite preview`, port 4173, lancé automatiquement) ; `docs/DEMO.md` y est rejoué de bout en bout (`p7-demo.spec.ts`).
- `blockchain/test` : tests Hardhat des contrats, couverture des lignes ≥ 90 % exigée (`npm run couverture`).

## Documentation

- [SPEC.md](SPEC.md) : entités, API, règles métier, rôles, critères d'acceptation
- [PLAN.md](PLAN.md) : phases P0 → P7
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) : architecture technique
- [docs/FORMULES.md](docs/FORMULES.md) : formules, seuils justifiés, facteurs d'émission sourcés
- [docs/MODELES.md](docs/MODELES.md) : modèles d'IA (données, métriques, limites)
- [docs/DEMO.md](docs/DEMO.md) : script de démo de 5 minutes, comptes et scénarios
- [PROGRESS.md](PROGRESS.md) : avancement, éléments simulés, décisions, problèmes connus
- [DESIGN.md](DESIGN.md), [NOTES.md](NOTES.md), [PERF.md](PERF.md) : identité visuelle, arbitrages et mesures de la refonte
- Captures : `node frontend/scripts/captures.mjs apres` (pages principales en 360 et 1440 px, `captures/`)
