# PROGRESS : journal d'avancement

À tenir à jour par Claude Code à la fin de chaque phase.

## État des phases
- [x] Étape 0 : SPEC.md et PLAN.md validés le 30/11/2026
- [x] P0 Fondations (30/11/2026) — voir le détail ci-dessous
- [x] P1 Cœur métier (30/11/2026) — voir le détail ci-dessous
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

## P1 Cœur métier : fait
- **Acteurs** : DID W3C `did:tracabenin:<empreinte>` pour chaque organisation (clé ECDSA P-256 chiffrée au repos), résolution publique (`/organisations/{id}/did`, `/did/{did}`) ; KYC (3 types de pièces, file de validation, rejet motivé, un validateur ne valide pas sa propre organisation, pièces visibles seulement par l'organisation, les validateurs et l'admin) ; une organisation non vérifiée ne peut pas créer de lot ; adhésions producteur ↔ coopérative avec historique ; une coopérative voit les parcelles et lots de ses adhérents en cours.
- **Exploitations et parcelles** : fiche exploitation (superficie déclarée et mesurée, cultures, variétés, historique) ; parcelle par polygone GeoJSON ou « marche » GPS (points relevés → polygone fermé) ; superficie PostGIS sur l'ellipsoïde (±1 % d'une référence calculée à la main) ; refus explicite d'un chevauchement > 5 % avec un autre producteur ; contrôle préalable du contour ; carte GeoJSON avec filtre bbox et filière ; statut foncier, historique des cultures, conversion bio datée ; photos géolocalisées (navigateur ou EXIF) ; agent de terrain qui saisit pour un adhérent.
- **Production** : calendrier cultural chronologique (activités planifiées), intrants (dose, fournisseur, délai avant récolte), irrigation avec volume, récoltes avec rendement estimé, pratiques durables (utilisées par `s_env`), alerte si récolte avant la fin du délai d'un pesticide, rappel J-1, calendrier global.
- **Lots** : code `TB-<FIL>-<AAAA>-<6>` sans caractères ambigus (unicité testée sur 10 000 tirages + retirage en collision), QR PNG vers `/scan/{code}`, étiquette PDF A6, lot multi-parcelles plafonné par les récoltes déclarées (anti-fraude), fusion et division (généalogie, origine parcellaire héritée), pesées à chaque étape, bilan matière, péremption et alerte J-7, identifiant NFC optionnel.
- **Chaîne** : 9 étapes dans l'ordre configuré par filière (pas de retour en arrière, étapes absentes refusées, ex. séchage de l'ananas), chronologie contrôlée, événements chaînés H_n (contenu haché conservé, recalcul et contrôle d'intégrité `/lots/{id}/integrite`), événements immuables en base (trigger), corrections par nouvel événement ; transferts à double signature ECDSA liés au H_n courant ; stocks par entrepôt (Σ entrées − Σ sorties, capacité) ; transports (itinéraire, véhicule, chauffeur, trace GPS) ; points de contrôle (port, aéroport, postes frontière, pesage) utilisables comme lieu ; preuve de livraison (photo + signature manuscrite + code scanné) ; alertes de déviation (> 5 km), de rupture du froid (ananas, > 12 °C pendant > 30 min), de choc et d'ouverture, de délai par étape et de durée de transport, de bilan matière.
- **Seed v1** (`python -m app.scripts.seed`, idempotent, déterministe) : 200 producteurs dans les 12 communes imposées, 12 coopératives, 400 parcelles sans chevauchement, historique, activités, récoltes, ≈ 400 lots dont 60 % collectés par transfert signé, comptes de démonstration pour chaque type d'acteur (docs/DEMO.md), **lot vedette** Savalou → Port de Cotonou (récolte, transferts, collecte, séchage, inspection grade A, stockage, conditionnement, transport GPS simulé, livraison avec preuve, douane, export). Aucune fausse alerte dans les données propres.
- **Interface** : tableau de bord par rôle ; parcelles (carte Leaflet, création par marche GPS ou dessin, aperçu de superficie, contrôle de chevauchement), fiche parcelle (mode bio, récoltes, calendrier, intrants, historique, photos) ; lots (recherche, fusion, transferts à signer), création de lot, fiche lot (QR, étiquette, intégrité, bilan, origine, ajout d'étape, transfert, division, historique) ; transports (carte prévu/réel, simulateur SIMULÉ, capteurs, alertes, livraison avec signature et scan QR) ; stocks ; alertes ; dossier (DID, KYC, adhésion) ; validation KYC ; carte de toutes les parcelles.

### Tests P1
- Backend : 29 tests unitaires de règles (code de lot, marche GPS, superficie, fusion/division, 3 bilans calculés à la main, péremption J-7, rappel J-1, ordre des étapes, délais, chaîne du froid, s_env) ; 65 tests d’intégration (acteurs, parcelles, production, lots, logistique, seed réduit, parcours complet d'un lot de la parcelle à l'export).
- Frontend : 9 tests Vitest supplémentaires (géométrie, lecture du QR, tableau de bord par rôle, fiche lot, contresignature d'un transfert, présence de toutes les clés de traduction utilisées).
- Bout en bout : Playwright sur écran de 360 px « parcelle (marche GPS) → récolte → lot → QR → transport simulé avec déviation → alerte → livraison », et carte des 400 parcelles affichée en moins de 2 s.

### Vérification des critères (SPEC §6)
| Critère | État |
|---|---|
| A1.1, A1.5, A1.6, A1.8 | Fait (I) |
| A1.2 DID | Fait (I) ; **ancrage du hash du document DID : P2** |
| A1.3 KYC | Fait (I) |
| A2.1 à A2.6 | Fait (I, U, E) |
| A3.1 à A3.5, A3.9 | Fait (I, U) ; A3.6 hors ligne, A3.7 voix, A3.8 USSD : **P7** comme prévu |
| A4.1 à A4.8 | Fait (U, I, E) ; RFID/NFC : identifiant stockable [OPTION] |
| A5.1 à A5.8 | Fait (I, U, D : simulateur Savalou → Cotonou) |

### Écarts restants de P1 (signalés honnêtement)
- Seed : ≈ 400 lots (et non 1000) et **pas encore de fraudes injectées** : prévu au seed final (P7).
- Les tâches quotidiennes (péremption J-7, rappels pesticides J-1) sont déclenchées par un appel d'API (`POST /alertes/verifier-peremptions`, `POST /rappels/verifier`) : pas encore de planificateur. Les alertes ne sont pas encore envoyées en notification (P6).
- Les signatures de transfert sont faites par le serveur avec la clé de l'organisation (voir SIMULÉ).
- La carte utilise les tuiles OpenStreetMap : il faut Internet pour le fond de carte (les parcelles s'affichent quand même).
- Lecture du QR par caméra : seulement sur les navigateurs qui ont l'API BarcodeDetector (Chrome Android) ; sinon saisie manuelle du code.
- Historique des scans de QR (`qr_scan`) : avec la page publique de scan en P2.
- Bundle JavaScript de 174 Ko compressés (Leaflet inclus) : découpage par écran (chargement différé) à faire en P7 pour la PWA.
- Total après P1 : 172 tests pytest (59 unitaires, 113 d'intégration), 22 tests Vitest, 5 tests Playwright.

## Éléments SIMULÉS (à lister honnêtement)
Livrés :
- **SMS / OTP** (P0) : les SMS sont enregistrés dans la table `sms_simule`, visibles dans la console admin ; en mode `SMS_MODE=simulated` le code OTP est aussi renvoyé par l'API et affiché à l'écran avec l'étiquette SIMULÉ.
- **GPS et capteurs IoT** (P1) : trajets et mesures (température, humidité, chocs, ouverture) générés par `app/simulateurs/trajet.py` (`POST /simulateurs/transports/{id}/trajet`) ; mesures et points GPS marqués `simule`. Aucun capteur ni traceur réel.
- **Signatures des transferts** (P1) : signatures ECDSA réelles et vérifiables, mais clés conservées (chiffrées) par le serveur au lieu d'un portefeuille personnel de chaque acteur.
- **Données de démonstration** (P1) : organisations, personnes, pièces KYC (images neutres), conteneur, déclaration en douane et navire du lot vedette sont fictifs.

Prévus (registre `backend/app/simulateurs/registre.py`, affiché dans la console admin) :
- WhatsApp, e-mail (P6) ; mobile money MTN / Moov / Celtiis et virements (P5) ; imagerie Sentinel, météo, indice d'assurance (P3) ; laboratoires et documents d'export (P4) ; USSD (P7) ; consensus multi-nœuds (P2) ; modèles IA sur données simulées, marqués DÉMO (P3).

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
- P1 : contenu exact haché conservé dans `evenement.contenu_hache` (tout tiers peut recalculer H_n) ; trigger d'immuabilité qui ne laisse modifier que les champs d'ancrage (P2).
- P1 : types d'événements hors étapes (pesée, inspection, transfert, livraison, fusion, division, rappel, correction) ; ils ne changent pas l'étape courante.
- P1 : perte normale du bilan matière évaluée à l'export ; écart négatif signalé immédiatement (docs/FORMULES.md).
- P1 : un lot ne peut pas dépasser les quantités récoltées déclarées sur ses parcelles (contrôle anti-fraude simple).
- P1 : organisation vérifiée (KYC) dès qu'une pièce d'identité est validée ; tout membre d'une organisation peut déposer ses pièces.
- P1 : codes courts des filières ACJ (anacarde, « cajou »), ANA (ananas), SOJ, KAR ; colonnes `code_court` et `delais_etapes_h` ajoutées à `filiere`.
- P1 : fichiers déposés stockés en base (simple, portable avec docker compose) ; 10 Mo maximum, JPEG/PNG/WebP/PDF.
- P1 : un événement antérieur au dernier événement du lot est refusé (tolérance de 5 min entre horloges).
- P1 : `SEED_ON_START=true` par défaut dans `.env.example` pour que la démo soit prête après `docker compose up`.
- Chatbot TF-IDF, conseils agronomiques par règles, ZK limité à la divulgation sélective (Merkle), vision anacarde d'abord, SARIMA avant Prophet (décisions de l'étape 0).

## Problèmes connus
- Docker absent sur la machine de développement : PostgreSQL 16 + PostGIS 3.7 installés en version portable dans `C:\Users\aimea\outils` (hors dépôt) pour exécuter les tests. À démarrer avec `C:\Users\aimea\outils\pgsql\bin\pg_ctl.exe -D C:\Users\aimea\outils\pgdata start`.
- Python 3.11 installé via uv (seul 3.14 était présent).
- Machine lente aux imports Python (≈ 10 s) : la suite backend prend plusieurs minutes ; le seed complet ≈ 3 min.
- Traductions fon et yoruba provisoires, marquées « à faire relire » dans les fichiers ; à valider par des locuteurs natifs avant la démo.
- `starlette.testclient` émet un avertissement de dépréciation (httpx) sans impact.
