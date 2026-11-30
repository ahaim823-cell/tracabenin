# Architecture de TraçaBénin

Document vivant, complété à chaque phase. État : **P0 Fondations**.

## Vue d'ensemble

```
Navigateur / PWA (React + Vite + TS + Tailwind)
        │  /api (proxy Vite en dev, nginx en Docker)
        ▼
API FastAPI (Python 3.11) ── SQLAlchemy 2 / Alembic ──► PostgreSQL 16 + PostGIS
        │
        └── web3.py (P2) ──► nœud Hardhat (Solidity)
```

| Service docker-compose | Rôle | Port |
|---|---|---|
| `db` | PostgreSQL 16 + PostGIS (image `postgis/postgis`) | 5432 |
| `backend` | API ; au démarrage : `alembic upgrade head`, initialisation (filières, admin), uvicorn | 8000 |
| `frontend` | build Vite servi par nginx, relaie `/api/` vers `backend` | 5173 → 80 |
| `hardhat` | nœud blockchain local (contrats en P2) | 8545 |

## Backend (`backend/app`)

| Dossier | Contenu |
|---|---|
| `core/` | configuration (`.env`), sécurité (JWT, HMAC, chiffrement Fernet), logs JSON, erreurs `{code, message, details}` |
| `modeles/` | modèles SQLAlchemy (identités, filières, journal) |
| `schemas/` | schémas Pydantic d'entrée/sortie (servent aussi à l'OpenAPI) |
| `api/` | routes FastAPI (`/api/v1/...`) et dépendances (utilisateur courant, `exiger_roles`) |
| `services/` | logique métier (auth, contrôle d'accès, journal) |
| `formules/` | les 9 formules de docs/FORMULES.md, **fonctions pures** testées à la main |
| `simulateurs/` | intégrations SIMULÉES (SMS…) et registre des modules simulés |
| `scripts/` | initialisation (filières, paramètres, admin) ; seed de démo en P1/P7 |

### Authentification et sessions
1. `POST /auth/inscription` crée l'organisation et son premier utilisateur (rôle par défaut selon le type d'acteur).
2. `POST /auth/otp/demande` : code à 6 chiffres, valable 5 min, 5 essais, 3 demandes / 10 min. Le SMS est **SIMULÉ** (table `sms_simule`) ; en mode démo le code est renvoyé dans la réponse (`code_demo`) pour l'affichage à l'écran.
3. `POST /auth/otp/verifie` ouvre une session : jeton d'accès JWT (60 min) + refresh (30 j, haché en base).
4. Chaque requête vérifie que la session n'est pas révoquée : `POST /auth/logout` coupe l'accès immédiatement. Le refresh est à usage unique (rotation).

### Contrôle d'accès
- Rôles cumulables : `producteur`, `agent_terrain`, `gestionnaire_org`, `validateur`, `auditeur`, `financeur`, `acheteur`, `admin`.
- `exiger_roles(...)` protège les routes ; l'admin passe toujours.
- Filtrage par organisation **côté serveur** (`services/acces.py`) : un acteur ne lit que son organisation, sauf `admin`/`auditeur`.

### Protection des données
- Téléphones **chiffrés au repos** (Fernet, clé `CHIFFREMENT_CLE`) ; la recherche se fait par empreinte HMAC-SHA256.
- Adresses IP du journal conservées uniquement sous forme d'empreinte.
- Journal d'activité **append-only** : des triggers PostgreSQL refusent `UPDATE`, `DELETE` et `TRUNCATE`.

## Frontend (`frontend/src`)

| Dossier | Contenu |
|---|---|
| `api/` | client HTTP (jetons en localStorage, renouvellement automatique sur 401) |
| `auth/` | contexte d'authentification |
| `composants/` | design system : `Bouton` (≥ 56 px, icône + texte), `Champ`, `Alerte`, `BadgeSimule`, `BoutonEcouter` (synthèse vocale), `ChoixLangue`, `Page` |
| `i18n/` | fr (référence), en (complet), fon et yoruba (libellés clés, **à faire relire**) |
| `pages/` | accueil, connexion OTP, inscription, tableau de bord, administration |

Principes : mobile d'abord (largeur max 480 px), police de base 18 px, libellés toujours visibles, couleur par filière, lecture vocale des titres.

## Tests
Voir README, section « Tests et qualité ».
