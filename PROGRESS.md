# PROGRESS : journal d'avancement

À tenir à jour par Claude Code à la fin de chaque phase.

## État des phases
- [x] Étape 0 : SPEC.md et PLAN.md validés le 30/11/2026
- [x] P0 Fondations (30/11/2026) — voir le détail ci-dessous
- [ ] P1 Cœur métier
- [ ] P2 Blockchain
- [ ] P3 IA
- [ ] P4 Conformité
- [ ] P5 Valeur économique
- [ ] P6 Pilotage
- [ ] P7 Finition et démo

## P0 Fondations : fait
- Backend FastAPI (Python 3.11) : configuration `.env`, logs JSON, erreurs uniformes `{code, message, details}`, `/api/v1/sante` (vérifie PostGIS), OpenAPI sur `/docs`.
- Base PostgreSQL + PostGIS, SQLAlchemy 2, migration Alembic `0001` (identités, filières, paramètres, OTP, sessions, SMS simulés, journal).
- Authentification : inscription des 10 types d'acteurs, OTP 6 chiffres (5 min, 5 essais, 3 demandes / 10 min), JWT 60 min + refresh à rotation, déconnexion avec révocation immédiate, désactivation de compte.
- Rôles et permissions : 8 rôles cumulables, `exiger_roles`, filtrage par organisation côté serveur, ajout de membres par le gestionnaire (multi-utilisateurs), attribution des rôles par l'admin.
- Protection des données : téléphones chiffrés au repos (Fernet) avec recherche par HMAC, IP en empreinte, journal append-only (triggers refusant UPDATE / DELETE / TRUNCATE).
- Paramétrage : 4 filières (p_f, τ, étapes, seuils de grade, durée de conservation), paramètres globaux, ajout d'une filière par configuration (`PUT /admin/filieres/{code}`).
- Les 9 formules de docs/FORMULES.md en fonctions pures (`backend/app/formules/`), 30 tests à valeurs calculées à la main.
- Frontend React + Vite + TS + Tailwind v4 : design system (boutons ≥ 56 px, icônes + texte, couleurs par filière, lecture vocale), i18n fr / en / fon / yo, écrans accueil, inscription, connexion OTP, tableau de bord, administration (modules simulés, journal, SMS simulés).
- docker-compose (db, hardhat, backend, frontend) + Dockerfiles, `scripts/tout_tester.sh`, README, docs/ARCHITECTURE.md, compléments de docs/FORMULES.md.

### Tests P0
- Backend : 30 tests unitaires (formules) + 48 tests d'intégration sur PostgreSQL/PostGIS réel = 78.
- Frontend : 13 tests Vitest (traductions, design system, parcours de connexion).
- Bout en bout : 3 tests Playwright sur écran mobile (Pixel 5) contre l'API réelle.
- Linters : ruff (lint + format), ESLint, TypeScript strict.

### Écarts restants de P0 (à traiter)
- **docker-compose non vérifié** : Docker n'est pas installé sur la machine de développement. Fichiers écrits et syntaxe YAML vérifiée, mais `docker compose up` n'a jamais été exécuté. À tester dès que Docker Desktop est disponible.
- Biométrie (WebAuthn) : option prévue, non faite (SPEC A1.7 [OPTION]) ; planifiée en P7.
- TLS : à documenter avec un reverse proxy en P7 (A17.1). Le chiffrement au repos est fait.
- Le nœud Hardhat démarre sans contrats (contrats en P2).

## Éléments SIMULÉS (à lister honnêtement)
Livrés :
- **SMS / OTP** (P0) : les SMS sont enregistrés dans la table `sms_simule`, visibles dans la console admin ; en mode `SMS_MODE=simulated` le code OTP est aussi renvoyé par l'API et affiché à l'écran avec l'étiquette SIMULÉ.

Prévus (registre `backend/app/simulateurs/registre.py`, affiché dans la console admin) :
- WhatsApp, e-mail (P6) ; mobile money MTN / Moov / Celtiis et virements (P5) ; imagerie Sentinel, météo, indice d'assurance (P3) ; capteurs IoT et GPS (P1) ; laboratoires et documents d'export (P4) ; USSD (P7) ; consensus multi-nœuds (P2) ; modèles IA sur données simulées, marqués DÉMO (P3).

## Décisions techniques
- JSON canonique du chaînage = RFC 8785 (bibliothèque `rfc8785`) ; concaténation avec H_(n−1) en hexadécimal minuscule.
- Écart-type du z-score de rendement : écart-type d'échantillon (ddof = 1).
- SQLAlchemy synchrone (plus simple ; suffisant pour la charge d'une démo).
- Le producteur individuel est sa propre organisation (type `producteur`) : un seul modèle d'accès pour tous les acteurs.
- Session vérifiée en base à chaque requête : la déconnexion révoque immédiatement le jeton d'accès (coût : une lecture par requête).
- `CHIFFREMENT_CLE` vide ⇒ clé dérivée de `JWT_SECRET` pour que `cp .env.example .env && docker compose up` fonctionne sans configuration ; à définir en production (README).
- Code OTP renvoyé par l'API uniquement si `SMS_MODE=simulated` (démo sans opérateur SMS) ; étiqueté SIMULÉ à l'écran.
- Hardhat 2 (plus éprouvé, plugin de couverture disponible) plutôt que Hardhat 3.
- Tailwind v4 : les classes de couleur sont écrites en entier dans le code (les classes construites dynamiquement ne sont pas générées).
- Chatbot TF-IDF, conseils agronomiques par règles, ZK limité à la divulgation sélective (Merkle), vision anacarde d'abord, SARIMA avant Prophet (décisions de l'étape 0).

## Problèmes connus
- Docker absent sur la machine de développement : PostgreSQL 16 + PostGIS 3.7 installés en version portable dans `C:\Users\aimea\outils` (hors dépôt) pour exécuter les tests. À démarrer avec `C:\Users\aimea\outils\pgsql\bin\pg_ctl.exe -D C:\Users\aimea\outils\pgdata start`.
- Python 3.11 installé via uv (seul 3.14 était présent).
- Machine lente aux imports Python (≈ 10 s) : la suite backend prend ≈ 2 min 20.
- Traductions fon et yoruba provisoires, marquées « à faire relire » dans les fichiers ; à valider par des locuteurs natifs avant la démo.
- `starlette.testclient` émet un avertissement de dépréciation (httpx) sans impact.
