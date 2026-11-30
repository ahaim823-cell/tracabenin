# Architecture de TraçaBénin

Document vivant, complété à chaque phase. État : **P2 Blockchain**.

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
| `scripts/` | initialisation (filières, paramètres, points de contrôle, admin) ; `seed.py` : données de démonstration |

### Modules métier (P1)

| Module | Routes | Service |
|---|---|---|
| Acteurs | `/organisations/{id}/kyc`, `/kyc`, `/kyc/{id}/valider`, `/organisations/{id}/did`, `/did/{did}`, `/adhesions`, `/fichiers` | `identite_numerique.py` (DID W3C, clés ECDSA P-256 chiffrées, signatures) |
| Parcelles | `/exploitations`, `/parcelles` (GeoJSON ou marche GPS), `/parcelles/verifier-chevauchement`, `/parcelles/carte`, `/photos` (EXIF ou navigateur) | `geo.py` (PostGIS : superficie, chevauchement) |
| Production | `/parcelles/{id}/activites`, `/intrants`, `/recoltes`, `/historique`, `/calendrier`, `/rappels/verifier` | `regles.py`, `alertes.py` |
| Lots | `/lots`, `/lots/fusion`, `/lots/{id}/division`, `/qr.png`, `/etiquette.pdf`, `/bilan-matiere`, `/origine`, `/evenements`, `/integrite` | `lots.py` (chaînage H_n, ordre des étapes, chronologie, généalogie), `etiquettes.py` |
| Logistique | `/entrepots`, `/mouvements`, `/transferts`, `/transports`, `/transports/{id}/gps`, `/iot/mesures`, `/transports/{id}/livraison`, `/simulateurs/transports/{id}/trajet`, `/points-controle`, `/alertes` | `chaine.py`, `simulateurs/trajet.py` (SIMULÉ) |

**Événements chaînés** : chaque événement stocke le contenu exact haché (`contenu_hache`), `hash_precedent` et `hash` = H_n. Un trigger PostgreSQL interdit toute modification (sauf les champs d'ancrage remplis en P2) et toute suppression. `GET /lots/{id}/integrite` recalcule la chaîne depuis H_0.

**Transferts** : le cédant signe à la proposition, le cessionnaire à l'acceptation ; le message signé contient le H_n courant du lot (si le lot change entre-temps, la signature est refusée). Le transfert n'a d'effet qu'après vérification des deux signatures avec les clés publiques des DID.

**Périmètre de visibilité** : une organisation voit ses objets, ceux de ses adhérents en cours (coopérative) et de ses organisations filles ; admin et auditeur voient tout. Un lot reste visible des acteurs qui y ont inscrit un événement.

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
| `composants/` | `Carte` (Leaflet, rendu Canvas), `Signature`, `ScanQr` (BarcodeDetector), `Ui` ; design system : `Bouton` (≥ 56 px, icône + texte), `Champ`, `Alerte`, `BadgeSimule`, `BoutonEcouter` (synthèse vocale), `ChoixLangue`, `Page` |
| `i18n/` | fr (référence), en (complet), fon et yoruba (libellés clés, **à faire relire**) |
| `pages/` | accueil, connexion OTP, inscription, tableau de bord, administration ; P1 : parcelles (carte, marche GPS), production, lots (QR, étiquette, historique, bilan, transferts), transports (carte, simulateur, signature, scan QR), stocks, alertes, dossier KYC/DID, validation KYC, carte des parcelles |

Principes : mobile d'abord (largeur max 480 px), police de base 18 px, libellés toujours visibles, couleur par filière, lecture vocale des titres.

## Tests
Voir README, section « Tests et qualité ».

## Blockchain (P2)

| Contrat (`blockchain/contracts`) | Rôle |
|---|---|
| `Gouvernance` | Consortium : liste des validateurs (coopératives, ministère, laboratoires), quorum, propositions et votes d'entrée/sortie. Multi-nœuds réel **SIMULÉ** (un seul nœud). |
| `LotRegistry` | Historique des ancrages par lot (H_n, racine de Merkle, séquence, `block.timestamp`), validations par les validateurs, livraison confirmée, empreintes de fichiers et de DID. |
| `Sequestre` | Paiement conditionnel : fonds libérés au vendeur quand la livraison validée est ancrée, remboursement après échéance (montants SIMULÉS jusqu'à P5). |
| `CertificatNFT` | ERC-721 : jetons de lot, de certification et badges non transférables. |

- **Déploiement** : l'API déploie elle-même les contrats sur le nœud local au démarrage (ABI et bytecode exportés dans `backend/app/blockchain/contrats/` par `npm run exporter-abi`) et les **redéploie** si le nœud a été réinitialisé, puis réancre tout l'historique. Testnet Polygon Amoy : `npm run deployer:amoy` (voir README).
- **File d'ancrage** (`ancrage`) : alimentée par les événements clés, les fichiers déposés et les DID ; vidée par un travailleur d'arrière-plan (`app/blockchain/travailleur.py`) toutes les 3 s ; essais répétés avec attente exponentielle (2, 4, 8, 16 s ; échec définitif après 5 essais) ; une transaction partie sans avoir été enregistrée est retrouvée sur la chaîne (pas de doublon).
- **Comptes** : compte de service = compte 0 déverrouillé du nœud local (ou `BLOCKCHAIN_PRIVATE_KEY` sur testnet) ; chaque nœud validateur et chaque organisation détentrice de jetons a un compte dont la clé est chiffrée au repos.
- **Public, sans compte** : `GET /scan/{code}` (fiche, parcours, carte, vérification), `GET /scan/{code}/verification-express`, `GET /verifier/{code}`, `GET /verifier/{code}/evenements/{n}/preuve`, `POST /verifier/preuve`, `POST /verifier/fichier`, `GET /did/{did}`, `GET /noeuds`.
- **Pages publiques** : `/scan/:code` (ouverte par le QR), `/verifier` (feu vert/rouge).
