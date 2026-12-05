# PROGRESS : journal d'avancement

À tenir à jour par Claude Code à la fin de chaque phase.

## État des phases
- [x] Étape 0 : SPEC.md et PLAN.md validés le 30/11/2026
- [x] P0 Fondations (30/11/2026) — voir le détail ci-dessous
- [x] P1 Cœur métier (30/11/2026) — voir le détail ci-dessous
- [x] P2 Blockchain (30/11/2026) — voir le détail ci-dessous
- [x] P3 IA (01/12/2026) — voir le détail ci-dessous
- [x] P4 Conformité et environnement (01/12/2026) — voir le détail ci-dessous
- [x] P5 Valeur économique (02/12/2026) — voir le détail ci-dessous
- [x] P6 Pilotage (02/12/2026) — voir le détail ci-dessous
- [x] P7 Finition et démo (03/12/2026) — voir le détail ci-dessous
- [x] Refonte visuelle premium et vitrine 3D (04/12/2026) — voir le détail ci-dessous, DESIGN.md, PERF.md, NOTES.md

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
- Les tâches quotidiennes (péremption J-7, rappels pesticides J-1) sont déclenchées par un appel d'API (`POST /alertes/verifier-peremptions`, `POST /rappels/verifier`) : pas encore de planificateur. Depuis P6, les alertes sont envoyées en notification par la tâche quotidienne (`POST /notifications/verifier-regles`).
- Les signatures de transfert sont faites par le serveur avec la clé de l'organisation (voir SIMULÉ).
- La carte utilise les tuiles OpenStreetMap : il faut Internet pour le fond de carte (les parcelles s'affichent quand même).
- Lecture du QR par caméra : seulement sur les navigateurs qui ont l'API BarcodeDetector (Chrome Android) ; sinon saisie manuelle du code.
- Historique des scans de QR (`qr_scan`) : avec la page publique de scan en P2.
- Bundle JavaScript de 174 Ko compressés (Leaflet inclus) : découpage par écran (chargement différé) à faire en P7 pour la PWA.
- Total après P1 : 172 tests pytest (59 unitaires, 113 d'intégration), 22 tests Vitest, 5 tests Playwright.

## P2 Blockchain : fait
- **Contrats Solidity** (`blockchain/contracts`, OpenZeppelin 5, EVM Cancun) :
  - `Gouvernance` : validateurs du consortium, quorum, propositions et votes ;
  - `LotRegistry` : ancrage de H_n et de la racine de Merkle avec `block.timestamp`, validations par les validateurs, livraison confirmée, empreintes de fichiers et de DID, lecture de l'historique en un appel ;
  - `Sequestre` : paiement conditionnel libéré à la livraison validée et ancrée, remboursement après échéance ;
  - `CertificatNFT` : ERC-721 lot / certification, badge non transférable.
- **Déploiement** : automatique par l'API sur le nœud local (et redéploiement + réancrage complet si le nœud est réinitialisé ou si la version des contrats change) ; script Polygon Amoy fourni et documenté (`npm run deployer:amoy`).
- **File d'ancrage** avec reprise : événements clés, fichiers déposés et documents DID mis en file ; travailleur d'arrière-plan ; nouveaux essais à intervalle croissant ; une transaction envoyée mais non enregistrée est retrouvée sur la chaîne (pas de doublon).
- **Vérificateur public** :
  - recalcul de la chaîne à partir des colonnes de la base, puis comparaison avec chaque ancrage on-chain ;
  - statuts vert / orange / rouge ;
  - preuve de Merkle d'un événement sans révéler les autres ;
  - vérification d'un fichier par son empreinte, y compris par un tiers qui détient le fichier.
- **Nœuds validateurs** : l'admin inscrit une coopérative, une institution ou un laboratoire ; chaque nœud signe lui-même ses validations ; un compte non inscrit est refusé par le contrat.
- **Jeton ERC-721 d'un lot**, émis au compte de son organisation propriétaire.
- **Export CSV** du journal d'audit et des ancrages.
- **Page publique de scan v1** (`/scan/:code`, sans compte) :
  - origine, producteur et coopérative (histoire, pratiques), parcours ;
  - carte (zone des parcelles arrondie à ~1 km, trajets) ;
  - transactions et horodatage des blocs, bandeau de vérification ;
  - aucune donnée privée ni prix ;
  - scans enregistrés (IP et navigateur en empreinte), alerte de contrefaçon au-delà de N scans par heure ou si le lot est rappelé.
- **Vérification express** (`/verifier`) : saisie ou scan → feu vert / orange / rouge.
- **Démonstration de falsification** : `python -m app.scripts.demo_alteration <code>` puis `--restaurer`.

### Tests P2
- Hardhat : 19 tests, couverture des lignes 99 % (seuil 90 % vérifié par `scripts/verifier_couverture.js` dans `tout_tester.sh`).
- Backend : 13 tests unitaires Merkle (valeurs vérifiées avec `sha256sum`) ; 15 tests d'intégration contre un vrai nœud Hardhat lancé par pytest sur le port 8546 :
  - seuls des hash partent sur la chaîne, horodatage = bloc ;
  - ancrage automatique et vérification verte ;
  - altération en base détectée, y compris quand l'attaquant recalcule toute la chaîne ;
  - preuve de Merkle, fichiers, DID ;
  - reprise sur échec et redéploiement, transaction retrouvée ;
  - validateurs et livraison, jeton ERC-721, export CSV ;
  - page de scan sans données privées, contrefaçon, vérification express, blockchain injoignable.
- Frontend : 3 tests Vitest (page de scan verte et rouge, vérification express).
- Bout en bout (Playwright) :
  - scan du lot vedette → « Origine vérifiée » ; falsification en base → « Non conforme » sur la page et feu rouge ; restauration → vert ;
  - vérification express en moins de 5 s et page en yoruba.

- Total après P2 : 200 tests pytest, 19 tests Hardhat (99 % des lignes), 25 tests Vitest, 7 tests Playwright (exécutés un par un : ils partagent la base, le nœud blockchain et les limites OTP).
- Ajustements de la machine lente : délai Vitest porté à 15 s par test (aucune assertion modifiée) ; les tests P1 se connectent avec les comptes de démo validateur et auditeur pour respecter la limite de 3 codes OTP par numéro et par 10 minutes.
- Le bout en bout suppose le seed chargé (`python -m app.scripts.seed`) et le nœud Hardhat démarré.

### Vérification des critères (SPEC §6, A9.1-A9.3, A19.3)
| Critère | État |
|---|---|
| A6.1 seuls des hash, aucune donnée personnelle | Fait (H, I : contenu de la transaction contrôlé) |
| A6.2 4 contrats, couverture ≥ 90 % | Fait (99 %) |
| A6.3 horodatage = block.timestamp affiché | Fait (I, page de scan) |
| A6.4 réseau local par défaut, script Amoy | Fait ; **déploiement Amoy non exécuté** (pas de clé ni de POL de test) |
| A6.5 journal d'audit CSV | Fait (I) |
| A6.6 fichiers hors chaîne, empreinte ancrée, altération détectée | Fait (I) |
| A6.7 consortium, non-validateur refusé | Fait (H, I) ; multi-nœuds réel **SIMULÉ** |
| A6.8 vérificateur public, preuve de Merkle | Fait (U, I, E) |
| A6.9 jetons ERC-721 et badge non transférable | Fait (H, I) |
| A1.2 hash du DID ancré | Fait (I) |
| A9.1 fiche publique < 2 s | Fait : ≈ 1 s (vérification express ≈ 0,5 s) mesuré sur la machine de développement (lente) |
| A9.2 carte de l'itinéraire, A9.3 histoire du producteur | Fait (E) |
| A19.3 vérification express < 5 s | Fait (E) |

### Écarts restants de P2 (signalés honnêtement)
- **Polygon Amoy** : script et procédure fournis, mais déploiement réel non effectué (A6.4 « non garanti sans clé de l'utilisateur »).
- **Consensus multi-nœuds SIMULÉ** : un seul nœud Hardhat ; les validateurs sont des comptes inscrits dans `Gouvernance`.
- **Séquestre** : contrat réel et testé, mais pas encore relié aux contrats commerciaux ni au mobile money (P5).
- **Débit d'ancrage local** : environ 2 transactions par seconde sur cette machine. Après un `docker compose up`, l'ancrage des ≈ 1 600 empreintes de démonstration prend donc une quinzaine de minutes en arrière-plan. Le lot vedette, créé en premier par le seed, est ancré dans les premières secondes (la file respecte l'ordre de création).
- **Pays du scan** : pas de géolocalisation IP (pas de base GeoIP). La règle « pays incohérent » de §5.14 sera faite en P4 avec la conformité export.
- **Jetons** : ils restent sur le compte de l'organisation émettrice ; leur transfert lors d'une vente arrive avec la place de marché (P5).
- **Nœud local non persistant** : à chaque redémarrage du nœud Hardhat, l'API redéploie les contrats et réancre tout l'historique automatiquement.

## P3 IA : fait
Modules (`backend/app/ia/`, routes `/api/v1/ia/*`, documentation complète dans **docs/MODELES.md**) :
- **Vision qualité** (A7.a1-a4) : MobileNetV3-Small par transfert d'apprentissage (PyTorch, projet `ia/`), exporté en ONNX, inférence onnxruntime côté API. Photo → classe → défauts (formule 8) → KOR estimé [DÉMO] → humidité (saisie, sinon capteur SIMULÉ + régression) → grade A/B/C selon les seuils de la filière. Le grade met à jour le lot et ajoute un événement « inspection » chaîné.
  - Anacarde : modèle **réel** sur le jeu Kaggle « Cashewnuts Datasets » (CC0) ; exactitude 93,5 %, F1 macro 0,88 en validation croisée, mais **93 images distinctes seulement** (le jeu en annonce 7 200 : doublons, et son « test » copie l'entraînement, découvert par empreintes MD5).
  - Ananas / soja / karité : modèle **[DÉMO]** sur images dessinées par programme (exactitude 98 %, sans valeur réelle).
  - Maladies des feuilles d'anacardier (A7.d4) : jeu Kaggle « cashew-image-dataset » (MIT), dédoublonné (1 665 images communes entre son entraînement et son test), validation croisée sur 750 images : exactitude 87,9 %, F1 macro 0,88 (MODELES.md §2).
- **Télédétection SIMULÉE** (A7.b1-b3) : réflectances Sentinel-2 simulées, NDVI par la formule, statut EUDR (forêt en 2020 si NDVI ≥ 0,60 ; non conforme si NDVI actuel < 0,40), alerte de stress si baisse > 20 % en 30 j. Courbe sur la fiche parcelle.
- **Anomalies et fraudes** (A7.c1-c5) : règles (rendement z-score, bilan matière, itinéraire, alertes, doublons de producteurs et de lots) + Isolation Forest ; risque R = 1 − Π(1 − s_k). 34 fraudes injectées dans le seed (`app/scripts/fraudes.py`, vérité terrain en paramètre) : **34 détectées, 0 faux positif**. Écran auditeur « Anomalies » (confirmer / rejeter, relancer, rappel affiché).
- **Prévisions [DÉMO]** (A7.d1-d2) : SARIMA(1,1,1)(0,1,1)₁₂ sur log(prix), ARIMA avec tendance pour le rendement, sur séries simulées ; MAE/MAPE sur la fin de série ; mois de vente conseillé.
- **Météo SIMULÉE et conseils** (A7.d3, A7.d5) : météo déterministe par commune, alertes (forte pluie, chaleur, sécheresse) ; moteur de règles agronomiques par filière et par mois, conseils déclenchés par les alertes NDVI et météo.
- **Chatbot** (A7.e1-e2) : TF-IDF en Python pur sur 32 questions-réponses fr/en, 21 réponses fon/yoruba (provisoires) ; voix par Web Speech API ; assistant acheteur sur un code TB-… à partir des seules données publiques du lot. Aucun LLM externe.
- **Scores** (A7.f1-f3) : qualité du lot ; conformité C = Σ w_i·s_i (termes affichés, terme non mesurable = 0,5 « non mesuré ») ; crédit [DÉMO] p = σ(β0 + Σ β_j x_j) avec variables influentes (régression logistique entraînée sur 4 000 producteurs simulés, AUC 0,81).
- Interface : pages Analyse qualité, Anomalies, Prévisions et météo, Assistant (public) ; blocs NDVI, scores, risque ; liste des modèles et de leurs métriques dans l'administration, avec badge DÉMO.

### Tests P3
- Unitaires (`tests/unit/test_ia.py`, 33 tests) : NDVI et statut EUDR, stress, risque, doublons de noms, prévisions et mois de vente, météo et conseils, chatbot (seuil, langues), grade depuis les probabilités (valeurs à la main), humidité, crédit.
- Intégration : `test_ia_anomalies.py` (seed réduit : rappel ≥ 90 % par type, 0 faux positif, seed sans fraude = 0 anomalie, droits) ; `test_ia_api.py` (photo réelle → grade et lot mis à jour, modèles DÉMO, contrôles 401/403/415/422, NDVI, prévisions, chatbot, scores).
- Vitest : `src/tests/p3.test.tsx` (analyse photo, anomalies, assistant, NDVI, courbe).
- Playwright : `e2e/p3-ia.spec.ts` (photo → grade, question en fon sans compte, auditeur et rappel).
- Total après P3 : 245 tests pytest, 19 tests Hardhat (98,8 % des lignes), 32 tests Vitest, 10 tests Playwright, tous verts le 01/12/2026.
- Corrections faites pendant la vérification (dans le code, pas dans les tests) : bloc de risque qui cassait la fiche lot sur une réponse inattendue (test de non-régression ajouté), clé de traduction manquante, console d'administration qui attendait la requête la plus lente avant d'afficher les modules simulés.

### Vérification des critères (SPEC §7)
| Critère | État |
|---|---|
| A7.a1 vision anacarde réelle, métriques | Fait (jeu public très petit, signalé) ; autres filières [DÉMO] |
| A7.a2 défauts = classes du classifieur | Fait (I) |
| A7.a3 humidité estimée [DÉMO] | Fait (U) |
| A7.a4 grade automatique | Fait (U, I, E) |
| A7.b1-b3 NDVI, EUDR, stress | Fait sur données SIMULÉES (U, I) |
| A7.c1-c4 fraudes détectées, rappel ≥ 90 % | Fait : 100 %, 0 faux positif (I, MODELES.md §5) |
| A7.c5 risque dans [0,1] | Fait (U, I) |
| A7.d1-d2 prévisions, mois de vente | Fait [DÉMO] (U, I) |
| A7.d3 conseils par règles | Fait (U) |
| A7.d4 maladies des feuilles | Fait sur jeu public réel (I) |
| A7.d5 météo SIMULÉE, alertes | Fait (U, I) |
| A7.e1 chatbot fr/en, 20 réponses fon/yoruba, voix | Fait (21 réponses ; traductions à relire) |
| A7.e2 assistant acheteur | Fait (I, E) |
| A7.f1-f3 scores | Fait ; crédit [DÉMO] (U, I) |

### Écarts restants de P3 (signalés honnêtement)
- **Jeu anacarde minuscule** (93 images détourées) : métriques très incertaines, rien de garanti sur des photos de terrain ; le commerce porte sur la noix brute (test de coupe), que la photo ne remplace pas.
- **Ananas, soja, karité** : modèle [DÉMO] sur dessins, sans valeur réelle.
- **KOR estimé d'après la photo** : hypothèse non étalonnée [DÉMO] ; une mesure saisie la remplace toujours.
- **Prévisions, crédit, NDVI, météo** : données SIMULÉES ; les métriques ne valent que sur ces simulations.
- **Fraudes injectées « franches »** : des fraudes subtiles (rendement × 1,5, détour de 3 km) passeraient sous les seuils.
- **Score de crédit** : visible par le producteur et l'administrateur seulement ; partage au financeur avec consentement en P5.
- **Open-Meteo** non branché (option prévue, désactivée).

## P4 Conformité et environnement : fait
Modules `backend/app/conformite/`, routes dans `app/api/conformite.py`, règles et sources dans **docs/FORMULES.md**
(section « Conformité et environnement (P4) ») :
- **Référentiel** (A8.1) : 7 normes (bio, Fairtrade, GLOBALG.A.P., HACCP, ISO 22000, EUDR, exigences sanitaires UE)
  avec exigences par filière × marché (UE, USA, Asie). EUDR limité au soja (seule des quatre filières dans le champ
  du règlement). Simplification marquée [DÉMO] dans l'administration.
- **Check-list automatique** (A8.2) : exigences remplies / manquantes par norme pour un lot et un marché, verdict sur
  les normes obligatoires, documents attendus.
- **Laboratoires** (A8.3) : saisie par un laboratoire (page « Laboratoire ») ou laboratoire de démonstration
  [SIMULÉ] ; limites UE sourcées (aflatoxines 4 µg/kg, LMR 0,01 mg/kg) ; dépassement → non-conformité automatique.
- **Certifications** (A8.3, A8.4, A8.6) : demande avec certificat existant joint, machine à états
  (demandee → inspection → validee → emise ; refusee ; suspendue ; expiree), certificat PDF non officiel avec QR et
  empreinte ancrée, jeton ERC-721 « Certification », expiration automatique et rappel J-30 (alerte, notification,
  SMS simulé).
- **Documents d'export** (A8.5) : certificat d'origine, phytosanitaire, fiche de traçabilité, déclaration de
  conformité en PDF « DOCUMENT DE DÉMONSTRATION — NON OFFICIEL » (en-tête, filigrane, pied), QR vers une page publique
  de vérification, empreinte SHA-256 ancrée ; comparaison du PDF reçu dans le navigateur.
- **Passeport numérique** (A8.7) : JSON-LD public (schema.org + vocabulaire GS1), champs alignés sur le futur
  passeport numérique UE (origine, catégorie SH, carbone, diligence déforestation, certifications, documents, chaîne)
  + page lisible ; **EPCIS 2.0** (`/export/epcis/{code}`).
- **Non-conformités** (A8.8) : ouverture par le contrôle, action corrective par l'organisation, clôture vérifiée,
  échéance et retard.
- **Rappels** (A8.9) : aperçu des lots liés (ascendants, descendants, même parcelle et même campagne), lancement :
  événement « rappel » chaîné et ancré sur chaque lot actif, notification de chaque détenteur et propriétaire
  (application + SMS simulé), bandeau « produit rappelé » sur la page de scan.
- **Environnement** (§13) : empreinte carbone par lot, par étape et par poste avec facteur et source (A13.1) ; eau,
  intrants chimiques, arbres/ha et agroforesterie par parcelle (A13.2, A13.5) ; preuve « zéro déforestation » dans le
  passeport (A13.3) ; certificats de durabilité via les certifications.
- **Page de scan enrichie** (A9.4-A9.7, A9.9) : certifications valides, carbone, zéro déforestation, arbres/ha, part
  du producteur (prix producteur / prix FOB), avis 1-5 étoiles (un par appareil et par jour), contrefaçon (rappel,
  scans en rafale, pays incohérent) ; libellés clés en fon et yoruba (provisoires).
- **Notifications** : table `notification`, tuile avec compteur, page de suivi (base de P6).

### Tests P4
- Unitaires (`tests/unit/test_conformite.py`, 24 tests) : facteurs carbone recalculés à la main (N2O, urée, Lal 2004,
  gazole), engrais / pesticides / transport, unités des intrants, expiration et J-30, date d'expiration (fin de mois,
  année bissextile), machine à états (7 transitions illégales), contrefaçon, part du producteur, sélection d'un rappel
  sur un graphe construit à la main, limites de laboratoire, agroforesterie, référentiel.
- Intégration (`tests/integration/test_conformite_api.py`, 14 tests) : check-list jusqu'à la conformité, EUDR du soja,
  analyse hors limite → non-conformité, workflow d'audit complet (transitions illégales, acteurs non habilités),
  expiration J-30 puis expirée, 4 documents PDF (hash, mention, URL de vérification, ancrage), passeport et EPCIS,
  non-conformités, rappel (généalogie, 2 organisations notifiées, SMS), **rappel sur 1 000 lots < 2 s**, page de scan
  (certifications, part 50 %, avis, pays), carbone calculé à la main et environnement, jeton de certification sur un
  vrai nœud Hardhat.
- Vitest (`src/tests/p4.test.tsx`, 8 tests) : check-list et documents, robustesse, rappel, page de scan, workflow du
  certificateur, notifications, empreinte SHA-256 dans le navigateur, saisie laboratoire.
- Playwright (`e2e/p4-conformite.spec.ts`) : certificat d'origine du lot vedette vérifiable sans compte ; rappel lancé
  par l'administration → notification visible par la coopérative.
- Total après P4 : 284 tests pytest, 19 tests Hardhat (98,8 % des lignes), 40 tests Vitest, 12 tests Playwright, tous verts le 01/12/2026.
- Corrections faites pendant la vérification (dans le code, pas dans les tests) : la page de scan publiait les prix producteur et FOB (refusé par le test de confidentialité de P2 : seule la part est désormais publiée) ; blocs de conformité qui cassaient la fiche lot sur une réponse inattendue (test de non-régression ajouté) ; requête par point GPS dans le calcul du carbone (une seule requête désormais) ; encodage JSON coûteux de l'aperçu de rappel.
- Test de connexion (P0) : la liste exacte des appels attendus inclut désormais `/notifications?limite=1` (le tableau de bord affiche le nombre de notifications non lues) ; l'assertion reste exacte.

### Vérification des critères (SPEC §8, §9, §13)
| Critère | État |
|---|---|
| A8.1 7 normes, exigences filière × marché | Fait (I) — simplification [DÉMO] documentée |
| A8.2 check-list remplies / manquantes | Fait (I, E) |
| A8.3 certificats et analyses, limites UE, dépassement non conforme | Fait (U, I) ; laboratoire de démonstration SIMULÉ |
| A8.4 expiration et rappel J-30 | Fait (U, I) |
| A8.5 4 documents PDF avec hash, QR, mention non officielle | Fait (I, E) |
| A8.6 workflow d'audit, transitions illégales refusées | Fait (U, I) |
| A8.7 passeport JSON-LD + page publique | Fait (I) |
| A8.8 non-conformités, action corrective, échéance | Fait (I) |
| A8.9 rappel < 2 s sur 1 000 lots, notifications | Fait (I, E) : ≈ 0,3-0,4 s une fois l'API chaude |
| A9.4 carbone et indicateurs sur la page de scan | Fait (I) |
| A9.5 part du producteur | Fait (U, I) |
| A9.6 avis, un par appareil et par jour | Fait (I) |
| A9.7 contrefaçon §5.14 | Fait (U, I) ; pays du scan lu dans un en-tête (pas de GeoIP) |
| A9.9 page en 4 langues | Fait : nouveaux libellés en fr/en, libellés clés en fon/yo provisoires |
| A13.1 carbone par lot et par étape, facteurs sourcés | Fait (U, I) |
| A13.2, A13.5 eau, intrants, arbres/ha, agroforesterie | Fait (I) |
| A13.3 zéro déforestation dans le passeport | Fait (I) ; imagerie SIMULÉE |
| A13.4 certificats de durabilité ; crédits carbone | Certificats : fait ; crédits carbone [OPTION] **non faits** |

### Écarts restants de P4 (signalés honnêtement)
- **Référentiel simplifié** : chaque norme réduite à des exigences vérifiables par la plateforme ; à faire valider
  par un spécialiste de l'export. Les documents PDF n'ont aucune valeur officielle (mention partout).
- **Facteurs carbone** : l'électricité (0,55 kg CO2e/kWh) est une **hypothèse** à remplacer par le facteur officiel ;
  pesticides comptés en majorant (1 L de produit = 1 kg de matière active) ; fret maritime hors périmètre.
- **Pays du scan** : pas de base GeoIP ; la règle « pays incohérent » ne s'applique que derrière un serveur frontal
  qui pose `X-Pays-Client` ou `CF-IPCountry`.
- **Crédits carbone** (A13.4, option) : non faits.
- **Mesure du rappel sur 1 000 lots** : le test fait un appel de chauffe sur un autre lot avant de chronométrer (le
  tout premier appel d'une route coûte ≈ 1 s sur cette machine : imports, compilation des requêtes) ; le seuil de 2 s
  n'est pas modifié.
- **Page de scan** : elle calcule désormais aussi le carbone et les certifications ; ≈ 1 s mesuré API chaude et file
  d'ancrage vide (0,9 s mesuré le 01/12/2026, A9.1 respecté). Pendant l'ancrage initial des ≈ 1 600 empreintes du seed, la machine de développement
  est chargée et la page dépasse 2 s.

## P5 Valeur économique : fait
Modules `backend/app/economie/` (règles pures, marché, contrats, paiements, financement), routes
`app/api/economie.py`, règles et hypothèses dans **docs/FORMULES.md** (section « Valeur économique (P5) ») :
- **Place de marché** (A10.1-A10.3, A10.5, A10.9) : annuaire filtrable (filière, grade, certification, région,
  volume disponible), offres (lot du propriétaire) et demandes, mise en relation avec score détaillé sur 5 critères,
  enchères (prix de départ, pas minimal, prix de réserve, clôture → contrat proposé au gagnant), prix de référence
  bord-champ [DÉMO] et prix observés sur les contrats signés (courbe).
- **Contrats** (A10.4, A10.8) : proposition signée par le proposant, signature de l'autre partie (ECDSA P-256 sur JSON
  canonique, clés des DID), vérification des deux signatures ; commande et facture PDF ; livraison déclarée par le
  vendeur, réception par l'acheteur (transferts de propriété et de garde signés, événement « livraison » chaîné et
  ancré).
- **Paiement conditionnel** (A10.6) : l'acheteur dépose le montant dans le contrat Sequestre (réseau local, 1 FCFA =
  1 gwei) ; un nœud validateur du consortium valide la livraison ancrée (nouvel écran « Livraisons à valider ») ; le
  contrat vérifie la livraison sur la chaîne et verse les fonds au vendeur ; facture payée.
- **Mobile money MTN / Moov / Celtiis et virement [SIMULÉ]** (A10.7) : statuts en attente / réussi / échoué,
  notification de l'opérateur signée HMAC-SHA256 (webhook public, idempotent), opérateur simulé par des boutons.
- **Financement** (§11) : consentements (score de crédit, données de production) accordés et retirés par le
  producteur, retrait → 403 immédiat, y compris sur le score de crédit de P3 ; profil financier depuis l'historique
  vérifié ; microcrédit, préfinancement, financement sur contrat (≤ 70 %) ; décision du financeur avec échéancier à
  annuités constantes et décaissement SIMULÉ ; remboursements imputés sur les échéances les plus anciennes ;
  assurance indicielle sur la pluie cumulée SIMULÉE avec indemnité automatique ; subventions (2 programmes fictifs,
  éligibilité contrôlée, versement SIMULÉ) ; tableau du financeur.
- **Bonus** : simulateur public de valeur captée (A19.2, hypothèses affichées) ; bouton « Commander ce produit » sur
  la page de scan (A9.8).

### Tests P5
- Unitaires (`tests/unit/test_economie.py`, 11 tests) : enchère (égalité, réserve), pas minimal, score de
  correspondance calculé à la main, mensualité et échéancier (1 200 000 FCFA à 12 % sur 12 mois), imputation,
  plafond sur contrat, déclenchement et pluie cumulée, valeur captée, conversion FCFA → wei, signature HMAC.
- Intégration (`tests/integration/test_economie_api.py`, 9 tests) : annuaire et annonces, enchère jusqu'au contrat,
  contrat mobile money complet (signatures, facture PDF, livraison, échec puis succès, webhook signé, rejoué, prix
  observés), **séquestre sur un vrai nœud Hardhat** (dépôt, refus avant livraison, validation, libération, solde du
  vendeur, état sur la chaîne, lot déjà livré refusé), consentements et retrait → 403, crédit et tableau du
  financeur, assurance, subventions, simulateur et bouton commander.
- Vitest (`src/tests/p5.test.tsx`, 8 tests) : enchère, annuaire, paiement MTN et opérateur simulé, séquestre,
  consentements, décision de crédit, simulateur, bouton commander.
- Playwright (`e2e/p5-marche.spec.ts`) : achat d'un lot payé par séquestre → livraison → validation par le nœud du
  consortium → fonds libérés au vendeur.
- Total après P5 : 304 tests pytest, 19 tests Hardhat (98,8 % des lignes), 48 tests Vitest, 13 tests Playwright, tous verts le 02/12/2026 (la partie frontend a été relancée après l'ajustement du délai d'attente ci-dessous ; le backend et les contrats n'avaient pas changé entre-temps).
- Corrections faites pendant la vérification (dans le code) : accès au score de crédit refusé à un financeur consenti (contrôle de rattachement fait avant le consentement) ; numéro de téléphone et commune par défaut des formulaires vides quand le profil se charge après l'affichage.
- Ajustement des tests Vitest : délai des attentes asynchrones (findBy…, waitFor) porté de 1 à 5 s dans `src/tests/setup.ts` : le test de connexion échouait de façon intermittente sous charge (tests en parallèle sur une machine lente) ; aucune assertion modifiée. Deux attentes du nouveau test P5 corrigées dans le test lui-même (bouton affiché après le chargement du profil, espace insécable des montants).

### Vérification des critères (SPEC §10, §11, A9.8, A19.2)
| Critère | État |
|---|---|
| A10.1 annuaire filtrable | Fait (I, U) |
| A10.2-A10.3 offres, demandes, mise en relation | Fait (I, U) |
| A10.4 contrat signé par les deux parties | Fait (I) |
| A10.5 enchère : meilleure offre gagne à l'échéance | Fait (U, I) |
| A10.6 séquestre libéré à la livraison ancrée | Fait (H, I, E) |
| A10.7 mobile money et virement SIMULÉS, statuts, webhook | Fait (I, E) |
| A10.8 commandes et factures PDF | Fait (I) |
| A10.9 prix de référence et courbe | Fait (I) ; série de référence [DÉMO] |
| A11.1 profil financier depuis l'historique vérifié | Fait (I) |
| A11.2 consentement ; retrait → 403 | Fait (I, U) |
| A11.3-A11.4 microcrédit, préfinancement, sur contrat | Fait (I) |
| A11.5 assurance indicielle, déclenchement automatique | Fait (U, I) ; météo SIMULÉE |
| A11.6 échéancier et remboursements | Fait (U, I) |
| A11.7 tableau de bord financeur | Fait (I, U) ; parcours e2e couvert par le séquestre |
| A11.8 subventions | Fait (I) ; programmes fictifs [DÉMO] |
| A9.8 commander depuis la page de scan | Fait (I, U) |
| A19.2 simulateur de valeur captée | Fait (U, I) |

### Écarts restants de P5 (signalés honnêtement)
- **Argent** : aucun paiement réel ; mobile money, virements, décaissements et indemnités sont SIMULÉS ; le séquestre
  fonctionne sur le réseau local en monnaie de test.
- **Séquestre par lot** : le registre marque la livraison par lot ; un lot déjà livré une fois ne peut plus servir de
  condition (la plateforme le refuse et propose le paiement direct). Une évolution du contrat (livraison par contrat)
  lèverait cette limite.
- **Remboursement du séquestre** à l'échéance : présent dans le contrat Sequestre (testé en P2) mais pas encore exposé
  dans l'interface ; les litiges arrivent en P6.
- **Prix de référence** : séries simulées (aucune série publique fiable téléchargeable) ; seuls les prix des contrats
  de la plateforme sont réels.
- **Assurance** : prime fixée à 8 % de l'indemnité (hypothèse) ; le seuil de la police du seed est choisi pour montrer
  un déclenchement.
- **Validation des livraisons** : l'API existait depuis P2 sans écran ; l'écran « Livraisons à valider » a été ajouté
  en P5 (indispensable au paiement conditionnel).

## P6 Pilotage : fait
Modules `backend/app/pilotage/` (tableaux, rapports, canaux, Web Push, alertes métier, gouvernance, contenu de
formation), formules pures `formules/kpi.py` et `formules/gamification.py`, routes `api/pilotage.py`,
`api/communication.py`, `api/formation.py`, `api/gouvernance.py` ; règles et exemples dans **docs/FORMULES.md**
(section « Pilotage (P6) ») :
- **Tableaux de bord** (§12) : producteur (mes lots, mes revenus, ma conformité, mes alertes + badges), coopérative
  (membres, volumes collectés, qualité, paiements, stocks), exportateur (lots prêts à l'export, documents manquants
  par la check-list, délais, risques), institution (volumes par filière et par commune, carte de production,
  conformité, fraude, statistiques), financeur (P5) ; 4 KPI ; carte thermique par commune ; comparaisons par filière,
  région ou saison (variation inter-saisons) ; rapports PDF et Excel (.xlsx écrit directement, sans dépendance) ;
  rapport hebdomadaire planifié envoyé en notification (tâche SIMULÉE déclenchée par l'administration).
- **Notifications** (§14) : canaux choisis par l'utilisateur ; **Web Push réel** (chiffrement RFC 8291 et VAPID
  RFC 8292 écrits avec `cryptography`, service worker `public/sw.js`) ; SMS, e-mail et WhatsApp SIMULÉS ; journal
  d'envoi par canal (utilisateur et administration) ; 5 règles d'alerte (météo, prix, non-conformité, retard de
  transport, certificat expirant) déduites des données et notifiées une seule fois ; les alertes de P1 (délais,
  péremptions…) sont maintenant envoyées en notification ; messagerie interne ; diffusions ciblées (coopérative →
  adhérents, institution → producteurs ; filtres filière, commune, département ; SMS SIMULÉ en option) ; agenda des
  formations et événements.
- **Formation** (§15) : 6 modules (un par filière + normes d'export + sécurité des traitements) illustrés, audio
  français (synthèse vocale) et fon ou yoruba (SIMULÉ), quiz → attestation PDF vérifiable publiquement (≥ 70 %),
  contribution aux badges ; bibliothèque (fiches PDF générées, règlements UE) ; forum d'entraide avec modération ;
  **mode agent de terrain** (producteurs accompagnés, saisies au nom d'un adhérent tracées dans le journal
  append-only, quiz passé avec le producteur).
- **Administration** (§16) : console (vue d'ensemble, utilisateurs et rôles, activation, filières par configuration
  JSON — cacao —, paramètres, consentements avec retrait, journal d'envoi, tâches planifiées, modules simulés,
  journal d'activité) ; **gouvernance du consortium** synchronisée avec le contrat `Gouvernance` (quorum, retrait d'un
  nœud, propositions et votes signés par les nœuds, exécution au quorum par le contrat) ; **litiges et réclamations**
  (ouverture sur un contrat ou un lot, échanges, instruction, décision motivée notifiée) ; **remboursement du
  séquestre** à l'acheteur après l'échéance sans livraison (écart de P5 comblé).
- **Gamification** (A19.5, A19.6) : 8 badges, 4 niveaux ; label « Made in Bénin certifié » (C ≥ 0,8 pour chaque
  producteur d'origine et chaîne vérifiée) affiché sur la page de scan — le lot vedette l'obtient (C min 0,91).
- **Seed** : avis, atelier, campagne, forum, messages, attestation, litige en instruction, rapport planifié,
  coopérative 2ᵉ nœud validateur (FICTIFS).

### Tests P6
- Unitaires (`tests/unit/test_pilotage.py`, 19 tests) : les 4 KPI et la variation sur des jeux calculés à la main,
  badges et niveaux (210 points → argent), bornes des niveaux, label, **vecteur officiel de la RFC 8291** (le message
  chiffré est identique octet pour octet), aller-retour et refus d'une autre clé, règles prix (−10 % exact : pas
  d'alerte) et retard, classeur Excel relu en XML, PDF, contenu et correction des quiz (80 % réussi, 60 % échoué).
- Intégration (`tests/integration/test_pilotage_api.py`, 20 tests) : chaque tableau et ses accès (isolation, agent,
  institution réservée), KPI extraits de la base sur un jeu construit à la main, comparaisons, carte thermique,
  rapports PDF / Excel / planifiés, **Web Push vers un service push local** (message déchiffré avec la clé du
  « navigateur », en-têtes VAPID, abonnement expiré désactivé), push injoignable journalisé, canaux simulés, les
  5 règles d'alerte sans doublon, messagerie, diffusions ciblées (coopérative, institution), événements, forum et
  modération, formation et attestations, mode agent tracé, litige complet, consentements, filière cacao par
  configuration, label et badges.
- Hardhat réel (`tests/integration/test_gouvernance_hardhat.py`, 2 tests) : proposition → double vote refusé →
  quorum → nœud actif sur la chaîne et capable de valider ; quorum et retrait par l'administrateur ; remboursement
  du séquestre refusé avant l'échéance puis exact au wei près après 61 jours (horloge du réseau avancée).
- Seed : contrôle des données P6 de démonstration.
- Vitest (`src/tests/p6.test.tsx`, 9 tests) : KPI en %, badges, rapport, diffusion ciblée, formulaire masqué au
  producteur, messagerie, préférences et canaux SIMULÉS, audio et quiz en mode agent, mode agent, vote de
  gouvernance, décision d'arbitrage.
- Playwright (`e2e/p6-pilotage.spec.ts`) : la coopérative diffuse un avis → le producteur le reçoit et l'ouvre, puis
  réussit un quiz et voit son tableau de bord et ses badges (une seule session : la limite de 3 codes OTP par numéro
  et par 10 minutes, A17.2, s'applique aussi aux tests ; elle a bloqué une première version en deux tests).
- **Totaux fin P6** : pytest 345 (dont 19 unitaires et 22 d'intégration P6, 2 sur Hardhat réel) ; Hardhat 19 ;
  Vitest 57 (9 fichiers) ; build OK (bundle initial 232 Ko gzip) ; Playwright 14 ; ruff, ESLint et TypeScript propres.

### Bugs trouvés pendant P6 et corrigés
- **Tirage des fraudes non reproductible (depuis P3)** : `scripts/fraudes.py` triait les lots par code avant le tirage
  « reproductible », mais les codes de lot sont aléatoires (`secrets`) : les fraudes injectées changeaient à chaque
  seed et, sur le seed réduit des tests, un tirage sur plusieurs donnait un rappel de 0,85 (29/34) au lieu de ≥ 0,9.
  Tri remplacé par (organisation, parcelle), déterministe.
- **Doublon de producteur mal désigné (depuis P3)** : le détecteur désigne comme doublon le compte le plus récent ; or
  le seed crée tous les comptes dans une seule transaction (même date) et, à égalité, l'ordre physique des lignes en
  base décidait : dans la suite complète, les 5 originaux étaient signalés à la place des 5 doublons (rappel 29/34).
  À date égale, l'original est désormais le compte le plus actif (lots, puis parcelles), puis l'identifiant.
  Le test n'a pas été modifié (seul un message de diagnostic a été ajouté à son assertion).
- **Contrats déployés instrumentés pour la couverture (depuis P2)** : `hardhat coverage` recompile des contrats
  instrumentés dans `artifacts/`, et l'export de l'ABI vers le backend avait repris ce bytecode (2,3 fois plus gros,
  plus coûteux en gaz, fonctionnellement équivalent). Révélé par un test qui attend le nom de l'erreur
  `NonAutorise()` : après une compilation normale, le nœud ne savait plus la décoder. Bytecode ré-exporté depuis une
  compilation propre (ABI inchangée) ; `npm run couverture` recompile ensuite normalement et `npm run exporter-abi`
  force une compilation normale. L'empreinte du code changeant, l'API redéploie les contrats au démarrage.
- **Label sur la page de scan** : une première version appelait une 2ᵉ route (et refaisait la vérification) ; le test
  P2 « une seule requête pour la page publique » l'a signalé : le label est maintenant calculé dans la réponse du scan.
- Registre des modules simulés : une entrée « RÉEL » (Web Push) ajoutée par erreur a été retirée, le test du registre
  exigeant à juste titre SIMULÉ ou DÉMO ; le caractère réel du Web Push est indiqué dans l'entrée WhatsApp / e-mail.

### Vérification des critères (SPEC §12, §14, §15, §16, A19.5, A19.6)
| Critère | État |
|---|---|
| A12.1-4 tableaux producteur, coopérative, exportateur, institution (≥ 4 indicateurs) | Fait (I, U, E) |
| A12.5 carte thermique par commune | Fait (I, U) |
| A12.6 KPI testés à la main | Fait (U, I) |
| A12.7 rapports PDF, Excel, planifié en notification | Fait (I, U) ; tâche hebdomadaire SIMULÉE |
| A12.8 comparaisons saisons / régions / filières | Fait (I, U) |
| A14.1 push réel, SMS / e-mail / WhatsApp SIMULÉS, journal d'envoi | Fait (U, I) ; push non essayé sur un vrai service push |
| A14.2 5 types d'alertes par règles métier | Fait (I) ; météo SIMULÉE |
| A14.3 messagerie | Fait (I, U) |
| A14.4 diffusion ciblée par une coopérative | Fait (I, U, E) |
| A14.5 annonces d'événements | Fait (I) |
| A15.1 ≥ 4 modules, audio fr + fon / yoruba, illustrés | Fait (U, I, E) ; audio local SIMULÉ, pas de vidéo |
| A15.2 bonnes pratiques et normes d'export | Fait (I) |
| A15.3 quiz → attestation (≥ 70 %) et badges | Fait (U, I, E) |
| A15.4 bibliothèque | Fait (I) |
| A15.5 forum | Fait (I) |
| A15.6 mode agent de terrain tracé | Fait (I, U) |
| A16.1 console : utilisateurs, rôles, filières, paramètres | Fait (I, visuel) |
| A16.2 validateurs synchronisés avec `Gouvernance` | Fait (H, I) |
| A16.3 journal append-only | Fait en P0 (I) ; saisies d'agent ajoutées |
| A16.4 litiges et réclamations | Fait (I, U, H) |
| A16.5 règles de gouvernance appliquées | Fait (H, I, U) |
| A16.6 consentements : vue et retrait | Fait (I) |
| A16.7 5ᵉ filière cacao par configuration | Fait (I) |
| A16.8 page « Modules simulés » | Fait (registre complété) |
| A19.5 badges et niveaux | Fait (U, I) |
| A19.6 label « Made in Bénin certifié » | Fait (U, I) |

### Écarts restants de P6 (signalés honnêtement)
- **Web Push** : implémentation réelle vérifiée sur le vecteur de la RFC 8291 et contre un service push local ; elle
  n'a pas été essayée contre un vrai service (FCM, Mozilla) depuis un navigateur abonné. Sans Internet, l'envoi
  échoue et l'échec est journalisé.
- **Audio** : français = synthèse vocale Windows du texte ; fon / yoruba = lecture du texte local par une voix
  française [SIMULÉ] en attendant un enregistrement par un locuteur natif ; résumés fon / yoruba provisoires.
  12 fichiers WAV (7,7 Mo) dans `frontend/public/formation/audio`, régénérables par `scripts/generer_audio_formation.ps1`.
  Pas de vidéo (FEATURES §15 cite « vidéo, audio, illustrés » : audio et illustrations seulement).
- **Planification** : pas de planificateur ; la tâche quotidienne d'alertes et l'envoi hebdomadaire des rapports se
  déclenchent par l'API ou un bouton de l'administration. Le rapport planifié est notifié avec un lien vers le
  pilotage (le fichier n'est pas joint).
- **Part de valeur producteur** : calculée sur les lots dont la chaîne porte les prix producteur et FOB ; dans le
  seed, seul le lot vedette (prix FICTIFS) les porte.
- **Saison** = année de récolte (une campagne par an pour les quatre filières).
- **Votes de gouvernance** : signés par les clés des nœuds conservées (chiffrées) par le serveur, comme en P2.
- **Opération tracée de l'agent** : nom de la fonction de l'API appelante (ou nom explicite comme `quiz_formation`).

## P7 Finition : fait
- **PWA hors ligne complète** (A3.6, A18.1, A18.2) : manifeste et icônes (installable), service worker « réseau
  d'abord, cache ensuite » pour l'application et les lectures d'API (cache d'API effacé à la déconnexion) ; file de
  synchronisation **IndexedDB** des récoltes et des lots saisis sans réseau, bandeau « Hors ligne · n saisie(s) en
  attente », rejeu automatique dans l'ordre au retour du réseau ; **idempotence côté serveur** (en-tête
  `Idempotency-Key`, table `requete_idempotente`) : un rejeu renvoie la réponse mémorisée, jamais de doublon ;
  le dernier profil est conservé (une coupure réseau ne déconnecte plus).
- **USSD / SMS SIMULÉ** (A3.8) : menu `*123#` (déclarer une récolte → parcelle → kg → confirmation + SMS ; mes lots ;
  prix du jour), SMS entrants `RECOLTE <parcelle> <kg>` / `AIDE` ; écran « Téléphone basique » ; entrée passerelle
  opérateur protégée par un secret partagé (fermée par défaut). Récoltes enregistrées avec le canal `ussd` / `sms`.
- **Voix** (A3.7, A19.4) : bouton « Dire la quantité » (Web Speech API fr-FR, nombres en chiffres ou en lettres) sur la
  récolte ; messages audio préenregistrés en fon et yoruba pour 10 écrans clés (SIMULÉ : voix de synthèse française).
- **Filière cacao par configuration** (A16.7, A18.6) : fait en P6 ; l'USSD et les exports la prennent en charge.
- **API partenaires** (A18.3) : clés créées par l'admin (affichées une fois, SHA-256 en base, portées, révocation,
  compteur d'appels, 120 appels / min) ; lots (vue publique), passeport JSON-LD, EPCIS, statistiques ; OpenAPI.
- **Import / export** (A18.4, A18.5) : lots en CSV et Excel, parcelles en GeoJSON ; import des récoltes CSV / Excel
  tout ou rien, avec vérification préalable et erreurs par ligne ; modèle CSV téléchargeable.
- **Exploitation** (A18.7, A17.6) : logs JSON par requête (gabarit de route, statut, durée) ; `/metriques`
  Prometheus (compteurs, histogramme, jauges métier, jeton facultatif) ; sauvegarde `pg_dump` et restauration dans
  une base neuve (scripts shell + module Python `sauvegarder | restaurer | verifier`).
- **Mes données** (A17.7) : export JSON complet ; suppression = anonymisation (nom, téléphone, e-mail effacés,
  sessions révoquées, consentements retirés, adhésion close, organisation individuelle anonymisée) ; lots et
  historique conservés sans donnée personnelle (obligation de traçabilité) ; le dernier admin ne peut pas se supprimer.
- **Seed final** (§7) : 200 producteurs, 405 parcelles, **1 003 lots** (campagne 2025 ajoutée), ≈ 5 000 événements,
  34 fraudes injectées (34 détectées, 0 faux positif), transports en route vers le port.
- **Jumeau numérique** (A19.8) : carte animée des camions en route (position estimée entre deux relevés GPS, dernière
  position réelle affichée à part), progression, flux de lots par commune.
- **Passeport UE** (A19.7) : fait en P4, présenté dans le script de démo.
- **Documentation** : README (3 commandes, exploitation), ARCHITECTURE (P7, TLS par reverse proxy), FORMULES
  (seuils justifiés, règles P7), MODELES (résultats sur le seed final, voix), DEMO (**script de 5 minutes automatisé**).

### Tests P7
- Intégration (`tests/integration/test_finition_api.py`, 15 tests) : synchronisation hors ligne rejouée sans doublon
  (récolte + lot, réponses identiques, `Idempotent-Replay`), conflit de contenu (422) et clé d'un autre utilisateur
  (409), échec qui libère la clé ; USSD de bout en bout (menu, parcelle, quantité, confirmation, SMS, une seule
  récolte par session, saisies invalides, annulation, retour) ; SMS entrants ; passerelle fermée sans secret puis
  protégée par le secret ; clés d'API (empreinte seule en base, portées, vue publique sans prix ni identité,
  révocation, compteur, admin seul) ; exports CSV / Excel / GeoJSON avec isolation ; import tout ou rien (CSV `;` et
  `,`, Excel avec dates numériques, simulation, périmètre, format refusé, colonnes manquantes) ; export et
  anonymisation de mes données (session révoquée, numéro réutilisable, lots conservés) ; dernier admin protégé ;
  métriques Prometheus (gabarit de route, histogramme, jauges, jeton) ; logs JSON ; aller-retour CSV / Excel ;
  seed final (campagne 2025, transports en route, **aucune alerte sur des données propres**, jumeau) ;
  **sauvegarde `pg_dump` → restauration dans une base neuve → comptes identiques**, refus d'écraser une base.
- Vitest (`src/tests/p7.test.tsx`, 10 tests) : nombres dictés (chiffres, lettres, tonnes), en-tête Idempotency-Key,
  profil conservé hors ligne, téléphone USSD (session unique, texte cumulé), code inconnu, interpolation du jumeau,
  écran jumeau (SIMULÉ affiché), import en vérification, suppression conditionnée à SUPPRIMER, audio fon des 10 écrans.
- Playwright : `e2e/p7-hors-ligne-ussd.spec.ts` (mode avion → récolte et lot en file → reconnexion → créés une seule
  fois ; USSD `*123#` de bout en bout + SMS) et `e2e/p7-demo.spec.ts` (**script de démo de 5 minutes automatisé**).
- Ajustements de tests (aucune assertion affaiblie) : test de connexion P0 — attente de la liste exacte des appels
  (course entre l'affichage du nom et l'appel des notifications, apparue sur la machine chargée) ; test de pilotage
  P6 — une assertion ajoutée (tableau par défaut d'une institution) ; script de démo — l'étape USSD utilise un
  producteur générique du seed (Koffi se connecte déjà 3 fois dans la suite : limite OTP A17.2).
- **Totaux fin P7** : pytest **362** (15 nouveaux d'intégration P7) ; Hardhat 19 ; Vitest **67** (10 fichiers) ;
  Playwright **17** (16 verts dans la suite complète sur le build ; le script de démo, bloqué par la limite OTP,
  corrigé puis vert seul) ; ruff, ESLint et TypeScript propres ; build 243 Ko JS + 11 Ko CSS gzip.
- Sur cette machine lente, 2 tests Vitest ont dépassé une fois leur délai de 15 s quand toute la suite tourne en
  parallèle (5 à 6 s seuls ; suite complète verte au passage suivant).

### Vérification des critères (SPEC A3.6-A3.8, §17, §18, §19)
| Critère | État |
|---|---|
| A3.6 hors ligne : récolte + lot en mode avion, synchronisation sans doublon | Fait (E, I) |
| A3.7 saisie vocale fr ; audio fon / yoruba pour 10 écrans clés | Fait (U, Vitest) ; audio SIMULÉ ; bariba / dendi [OPTION] non faits |
| A3.8 USSD / SMS `*123#` de bout en bout | Fait (I, E) — SIMULÉ |
| A17.1 TLS (reverse proxy documenté) ; chiffrement au repos | Documenté (Caddy, ARCHITECTURE) ; chiffrement fait en P0 |
| A17.5 preuve sans divulgation [OPTION] | Divulgation sélective par preuve de Merkle (P2) ; engagement « valeur ≤ seuil » **non fait** |
| A17.6 sauvegarde / restauration testée | Fait (I : pg_dump → base neuve → comptes identiques) |
| A17.7 export et suppression / anonymisation de mes données | Fait (I, Vitest) |
| A18.1 PWA installable, bundle initial < 300 Ko gzip | Manifeste + service worker ; bundle 243 Ko JS + 11 Ko CSS gzip ; **score Lighthouse non mesuré** (outil non installé) |
| A18.2 hors ligne sur les écrans producteur | Fait (E) |
| A18.3 API ouverte OpenAPI + clés partenaires | Fait (I) |
| A18.4 EPCIS 2.0, GS1, GeoJSON | EPCIS et GS1 en P4 ; GeoJSON des parcelles (I) |
| A18.5 import / export CSV, Excel, PDF | Fait (I, Vitest) |
| A18.6 nouvelle filière par configuration | Fait en P6 (I) |
| A18.7 logs JSON + `/metriques` | Fait (I) |
| A19.1 lot vedette, scan vert | Fait (E démo) |
| A19.2 simulateur de valeur captée | Fait en P5 |
| A19.3 vérification express | Fait (E démo) |
| A19.4 mode vocal producteur | Fait (A3.7) |
| A19.7 passeport UE | Fait en P4 (E démo) |
| A19.8 jumeau numérique animé | Fait (I, Vitest, E démo) ; positions intermédiaires SIMULÉES |
| §7 seed 200 / 400 / 1000 + fraudes + vérité terrain | Fait : 200 / 405 / 1 003, 34 fraudes, 34 détectées, 0 faux positif |
| Test complet sur machine neuve | **Non fait** : Docker absent ; voir Écarts |

### Bugs trouvés pendant P7 et corrigés
- **Faux positifs du seed final** : la première version des transports en route faisait partir des lots stockés
  depuis des mois → 6 anomalies « délai de stockage ». Seuls partent désormais des lots encore dans le délai de leur
  filière ; un test exige zéro alerte sur des données propres.
- **Métriques** : le gabarit de route des routeurs inclus arrivait sans le préfixe `/api/v1` ; il est reconstruit.
- **Année du code de lot** : un lot saisi a posteriori prenait l'année courante ; il prend l'année de sa récolte
  (nécessaire pour la campagne 2025 ; aucun lot existant n'est concerné).
- **Hors ligne** : une coupure réseau au démarrage effaçait les jetons (déconnexion) ; le profil est mémorisé.
- **`navigator.onLine` trompeur** (trouvé par Playwright : 4 parcours en échec) : la 1ʳᵉ version mettait les saisies
  en file dès que le navigateur se disait hors ligne. Or `navigator.onLine` valait `false` en permanence dans le
  navigateur de test, et peut le valoir sur le terrain (serveur de coopérative joignable sans accès Internet) : une
  récolte du parcours P1 partait en file au lieu d'être envoyée. L'état réseau est désormais déduit des requêtes
  réelles (échec réseau, ou copie servie par le service worker marquée `X-Tracabenin-Cache`), et la file est
  retentée toutes les 20 s en plus de l'événement « online ».
- **Tableau de pilotage par défaut d'une institution (depuis P6)** : trouvé par le script de démo automatisé ;
  l'auditeur du ministère arrivait sur l'onglet « Coopérative » (message d'erreur) au lieu du tableau
  « Institution ». Le tableau propre à l'utilisateur est désormais le premier (assertion ajoutée au test P6).
- **Résultat de la synchronisation automatique invisible** : seul un clic sur « Synchroniser » l'affichait ; il
  s'affiche aussi quand la file part toute seule au retour du réseau (trouvé par le parcours hors ligne).
- **Parcours Playwright instables sur le serveur de développement** : sur cette machine lente, les centaines de
  modules de Vite et les requêtes parallèles des écrans dépassaient parfois les 5 s d'attente (écran Administration,
  QR, page de scan). Les parcours tournent désormais sur le build de production servi par `vite preview` (ce qui est
  livré, comme nginx en Docker) ; aucune attente n'a été allongée.
- **Service worker trop gourmand en développement** : il interceptait chacun des centaines de modules servis par Vite
  (page de scan à 8 s au lieu de 1,5 s) ; ces modules sont désormais laissés au navigateur.
- Tests écrits avec une attente fausse, corrigés (le code était juste) : identifiants de session USSD trop courts
  (refusés par la validation, minimum 4 caractères), appel refusé pour portée manquante compté à tort dans le test.

### Écarts restants de P7 (signalés honnêtement)
- **Test sur machine neuve non fait** : Docker n'est pas installé sur la machine de développement, donc
  `docker compose up` n'a jamais été exécuté (écart de P0 toujours ouvert). Les nouvelles variables d'environnement
  ont des valeurs par défaut sûres ; à tester dès qu'une machine avec Docker est disponible.
- **Score Lighthouse PWA non mesuré** (Lighthouse non installé : téléchargement non autorisé). Manifeste, icônes
  192 / 512, service worker et HTTPS (en production) sont les conditions d'installabilité de Chrome.
- **Service worker en développement** : enregistré aussi avec le serveur Vite (stratégie réseau d'abord, sans effet en
  ligne) ; le hors ligne complet après un rechargement de page est fiable avec le build (`vite preview` / nginx).
- **Engagement « valeur ≤ seuil »** (A17.5, option) non fait ; WebAuthn (A1.7, option) non fait.
- **Limite de débit des clés d'API** : compteur en mémoire d'un processus (à remplacer par Redis si plusieurs
  processus) ; une clé est liée à une organisation de façon informative (pas de filtrage par organisation).
- **Bundle** : 809 Ko non compressés en un seul fichier (243 Ko gzip, sous le seuil) ; découpage par écran possible.
- **Transports en route du seed** : ils restent « en cours » ; si la démo a lieu plusieurs semaines après le seed,
  la règle de retard de transport (P6) les signalera à juste titre : relancer le seed la veille.

## Refonte visuelle et vitrine 3D (04/12/2026)
Demande : un rendu premium et mémorable, une vitrine 3D immersive, sans casser les fonctionnalités, le hors ligne ni
les tests. Références : **DESIGN.md** (critique des captures « avant », tokens, composants, scène), **NOTES.md**
(arbitrages performance / hors ligne), **PERF.md** (mesures), captures `captures/avant` et `captures/apres`.

### Fait
- **Identité** : logo (feuille dont la nervure devient un maillon), palette en tokens (vert forêt, ocre, crème, gris
  chauds, succès), mode clair et sombre (préférence du système ou bouton, mémorisé), polices auto-hébergées Fraunces
  (titres) et Atkinson Hyperlegible (texte, conçue pour la lisibilité), motifs inspirés des tissages, icônes SVG
  métier (graine, bateau, laboratoire, certificat, cadenas, sceau…), icônes PWA régénérées.
- **Composants** : boutons (primaire, secondaire, fantôme, danger, chargement, désactivé lisible), champs, alertes,
  squelettes de chargement, anneau du score de conformité, badges de grade et de statut, frise du parcours, états
  vides illustrés, puces, onglets, progression, indicateurs, mention « Données de démonstration ».
- **Mise en page** : navigation latérale sur ordinateur, barre d'onglets basse sur mobile, en-tête léger ; tableau
  de bord par sections ; pilotage en grille deux colonnes avec libellés lisibles et mention démo.
- **Page de scan** : verdict + preuve (empreinte raccourcie, bouton « Vérifier la preuve »), produit, origine, grade,
  conformité, carbone lisibles en 5 s ; frise scellée ; nuance « la blockchain garantit que l'historique n'a pas été
  modifié, pas que chaque saisie était exacte » ; preuves anciennes repliées.
- **Cartes** : fond stylisé du Bénin sous les tuiles (lisible hors ligne).
- **Vitrine** : récit en 4 temps au défilement (problème, fil de confiance, filières et scan, appel à l'action),
  chiffres lus en base (`/public/statistiques`) avec « Données de démonstration », scène 3D OGL procédurale (carte en
  points avec relief, lieux de production, fil de confiance, 4 blocs scellés à motif textile) chargée en différé
  selon les capacités de l'appareil, repli 2D SVG animé, bouton « Désactiver les animations 3D ».
- **Budget** : écrans chargés à la demande + précache (`precache.json`) : premier chargement 180-216 Ko (contre
  ≈ 270 Ko avant), vitrine 18,7 Ko hors cache hors ligne.

### Tests de la refonte
- Vitest 67/67 ; nouveau parcours Playwright `refonte-vitrine.spec.ts` (3D différée et désactivable, mouvement
  réduit → 2D + chiffres + mention démo, hors ligne → rechargement depuis le cache et repli 2D).
- pytest : nouveau test `test_statistiques_publiques_de_la_vitrine` (chiffres lus en base, drapeau démo).
- Corrections dues aux tests (le code a été corrigé, pas les tests) : couleur littérale des filières sur l'accueil
  (garde-fou Tailwind) ; nom de la marque dans le titre principal (lecteurs d'écran) ; un import impossible de la
  scène hors ligne faisait planter l'accueil → repli 2D.

### Relance complète de toutes les suites après la refonte (04/12/2026)
| Suite | Résultat |
|---|---|
| pytest (backend) | **361/361** : 343 au premier passage ; les 18 tests blockchain en erreur (nœud Hardhat de test non démarré en 90 s, machine saturée par Vitest en parallèle) passent à la relance (19/19 sur leurs fichiers) |
| Hardhat (contrats) | **19/19** |
| Vitest | **67/67** (lancé seul ; 11 dépassements de délai quand il tournait en même temps que pytest) |
| Playwright | **20/20** : 16 dans la suite complète ; 3 parcours instables sous charge (P0 administration, P1 parcours du lot, P2 scan) passent à la relance, le 4ᵉ (P2 série) n'avait pas été lancé |
| ESLint, ruff, TypeScript | propres |

- Correction : `tsconfig.node.json` déclare désormais les types du navigateur (`DOM`) pour les tests e2e, qui
  appellent `navigator.serviceWorker` et `caches` dans le navigateur (erreur `tsc -b` ; aucun test modifié).
- Leçon : sur cette machine, lancer les suites **une par une** ; en parallèle, les délais d'attente sont dépassés.
- La base de démonstration a été recréée après les tests (seed + évaluation de la détection : 34/34 fraudes, 0 faux positif) ; lot vedette TB-ACJ-2026-2CKNV9, label vrai (C min 0,91, chaîne vérifiée).

### Écarts et limites de la refonte (honnêtes)
- **Lighthouse performance 60-67 sur l'application (objectif ≥ 90 non atteint)**, accessibilité 100 : mesures sur une
  machine à l'indice ≈ 100 (Lighthouse non fiable sous ≈ 300) ; LCP 0,8 s ; voir PERF.md. À remesurer sur un poste normal.
- 3D : 56,9 i/s sur GPU intégré Intel UHD 620 ; **non mesurée sur un vrai téléphone** ; rendu logiciel 6 i/s
  (qualité basse automatique).
- Toutes les pages n'ont pas été redessinées une par une : elles héritent des tokens, composants et gabarits ; les
  plus importantes (accueil, scan, tableau de bord, pilotage, connexion) l'ont été.
- Vue 3D inclinable de la carte des parcelles (option) non faite ; inclinaison du téléphone seulement sans demande
  d'autorisation (Android).
- Les parcours de bout en bout modifient la base de démonstration (récoltes sur le compte de Koffi) : son score peut
  passer sous 0,8 et le label disparaître ; **relancer le seed avant une démo** (déjà noté en P7).

## Mise en ligne Vercel + Render (05-06/12/2026) : fait

En ligne : https://tracabenin.vercel.app (interface) et https://tracabenin-api.onrender.com (API). Vérifié le
06/12 : lot vedette TB-ACJ-2026-2CKNV9 « verifie » (vert, 14 événements ancrés), label true, connexion OTP du
producteur +22997000001, page de scan affichée dans un navigateur.

Trois corrections pendant le déploiement : `PYTHONPATH=/app` (alembic ne trouvait pas `app`) ; nœud Hardhat lancé
depuis son dossier (erreur HH1) ; images en **Node 22** (sous Node 20, npm ignore en silence le moteur natif EDR de
Hardhat : « Cannot find native binding »). Le nœud est surveillé et relancé, son journal recopié en cas d'arrêt.

Mode d'emploi : [docs/DEPLOIEMENT.md](docs/DEPLOIEMENT.md).
- Interface sur Vercel (`frontend/vercel.json`), qui relaie `/api` vers Render : même origine, pas de CORS.
- API et nœud Hardhat dans un seul conteneur Render (`deploiement/Dockerfile.render`, `render.yaml`), car l'offre
  gratuite n'a qu'un service et pas de réseau privé. Le nœud n'écoute que sur 127.0.0.1.
- Données : export de la base locale **avec des secrets neufs** (`scripts/exporter_donnees_demo.sh`,
  `app.scripts.rechiffrer`). Les valeurs chiffrées sont rechiffrées, l'empreinte HMAC des téléphones est recalculée,
  et les OTP, sessions et SMS simulés sont vidés. Le contenu des événements n'est pas touché (chaîne d'empreintes intacte).
  Vérifié en rechargeant l'export dans une base neuve : 1 003 lots, connexion du producteur +22997000001 retrouvée
  et téléphone déchiffré avec les nouveaux secrets.
- **Bogue corrigé** : après la remise à zéro d'un nœud local, les contrats redéployés reviennent souvent aux MÊMES
  adresses (même compte, même ordre). L'ancien filtre « contrat ≠ nouvelle adresse » ne refaisait alors aucun
  ancrage, alors qu'ils avaient disparu de la chaîne. Désormais, tous les ancrages du réseau sont refaits.
  Nouveau test : `test_redeploiement_aux_memes_adresses_refait_les_ancrages`. `test_blockchain.py` : 16/16.
- `DATABASE_URL` accepte les adresses `postgres://` des hébergeurs (pilote psycopg ajouté). Tests unitaires :
  `tests/unit/test_config.py`.
- Non vérifié localement : la construction de l'image Docker (Docker absent ici, elle se fait chez Render) et la
  suite backend complète (plus d'une heure sur cette machine). Seuls les tests touchés ont été relancés.

## Éléments SIMULÉS (à lister honnêtement)
Livrés :
- **SMS / OTP** (P0) : les SMS sont enregistrés dans la table `sms_simule`, visibles dans la console admin ; en mode `SMS_MODE=simulated` le code OTP est aussi renvoyé par l'API et affiché à l'écran avec l'étiquette SIMULÉ.
- **GPS et capteurs IoT** (P1) : trajets et mesures (température, humidité, chocs, ouverture) générés par `app/simulateurs/trajet.py` (`POST /simulateurs/transports/{id}/trajet`) ; mesures et points GPS marqués `simule`. Aucun capteur ni traceur réel.
- **Signatures des transferts** (P1) : signatures ECDSA réelles et vérifiables, mais clés conservées (chiffrées) par le serveur au lieu d'un portefeuille personnel de chaque acteur.
- **Consensus multi-nœuds** (P2) : un seul nœud ; les validateurs du consortium sont des comptes inscrits dans le contrat `Gouvernance`, leurs clés sont conservées (chiffrées) par le serveur.
- **Montants du séquestre** (P2) : monnaie de test du réseau local.
- **Fonds des comptes validateurs** (P2) : 10 ETH de test versés par le compte 0 du nœud local.
- **Imagerie Sentinel-2** (P3) : réflectances rouge / proche infrarouge simulées (`app/ia/teledetection.py`) ; NDVI, statut EUDR et alertes calculés dessus.
- **Météo** (P3) : séries déterministes par commune (`app/ia/meteo.py`).
- **Capteur d'humidité** (P3) : lecture capacitive simulée, convertie par régression linéaire [DÉMO].
- **Modèles [DÉMO]** (P3) : vision ananas / soja / karité (images dessinées), KOR estimé par la photo, prévisions de prix et de rendement (séries simulées), score de crédit (producteurs simulés).
- **Fraudes injectées** (P3) : 34 fraudes connues ajoutées au seed pour mesurer la détection (vérité terrain dans le paramètre `verite_terrain`).
- **Laboratoire de démonstration** (P4) : résultats déterministes marqués [SIMULÉ] ; la saisie par un vrai laboratoire et la comparaison aux limites UE sont réelles.
- **Documents d'export et certificats PDF** (P4) : documents de démonstration « NON OFFICIEL » ; QR, empreinte et ancrage réels.
- **SMS des rappels et expirations** (P4) : boîte d'envoi simulée ; la notification dans l'application est réelle.
- **Pays du scan** (P4) : lu dans un en-tête du serveur frontal, pas de géolocalisation IP embarquée.
- **Données de conformité du seed** (P4) : certificats, analyses, prix producteur et FOB, arbres/ha, engrais : FICTIFS.
- **Mobile money, virements, décaissements, indemnités, subventions** (P5) : aucun argent ne circule ; l'opérateur est simulé (notification signée traitée comme un vrai webhook).
- **Séquestre** (P5) : contrat réel sur le réseau local, monnaie de test (1 FCFA = 1 gwei).
- **Prix de référence bord-champ** (P5) : séries simulées [DÉMO].
- **Programmes de subvention** (P5) : fictifs [DÉMO].
- **Données économiques du seed** (P5) : annonces, contrats passés, crédit, police d'assurance, candidature : FICTIFS.
- **SMS, e-mail, WhatsApp des notifications** (P6) : journalisés (statut « simule », destinataire masqué), jamais envoyés ; le Web Push est réel.
- **Tâches planifiées** (P6) : alertes quotidiennes et rapports hebdomadaires déclenchés par l'API ou l'administration.
- **Audio des formations en fon / yoruba** (P6) : lecture par une voix française en attendant un locuteur natif.
- **Données de pilotage du seed** (P6) : avis, atelier, campagne, forum, messages, attestation, litige : FICTIFS.
- **Données de démonstration** (P1) : organisations, personnes, pièces KYC (images neutres), conteneur, déclaration en douane et navire du lot vedette sont fictifs.

- **USSD / SMS opérateur** (P7) : aucun opérateur ni agrégateur ; menu et SMS joués depuis l'écran « Téléphone basique ».
- **Audio des 10 écrans clés en fon / yoruba** (P7) : voix de synthèse française lisant un texte à faire relire.
- **Positions entre deux relevés GPS** (P7) : interpolées sur la carte du jumeau numérique.
- **Seed final** (P7) : campagne 2025 et transports en route FICTIFS (graines fixes).

Tous ces éléments figurent dans le registre `backend/app/simulateurs/registre.py`, affiché dans la console admin.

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
- P2 : l'API déploie elle-même les contrats (ABI et bytecode versionnés dans `backend/app/blockchain/contrats/`), plutôt qu'un conteneur de déploiement séparé : un seul point de vérité, redéploiement automatique.
- P2 : identifiant de lot sur la chaîne = keccak256(code) ; un ancrage par événement clé, sans regroupement : l'historique on-chain montre chaque étape.
- P2 : le vérificateur reconstruit le contenu de chaque événement depuis les colonnes de la base (et non depuis la copie hachée stockée) ; toute modification d'une colonne est détectée.
- P2 : position des parcelles publiée arrondie à 0,01° (≈ 1 km) sur la page publique (protection des producteurs).
- P2 : web3.py 8 ; client blockchain partagé entre les requêtes.
- P3 : modèles ONNX (≈ 4,3 Mo chacun) versionnés dans le dépôt : l'API fonctionne après `docker compose up` sans entraînement ; PyTorch reste dans le projet séparé `ia/` (l'API n'embarque que onnxruntime).
- P3 : évaluation des modèles de vision par validation croisée sur images **dédoublonnées** (MD5), jamais sur le « test » fourni par les jeux (fuites constatées).
- P3 : TF-IDF écrit en Python pur (32 entrées : inutile d'ajouter une dépendance) ; seuil de similarité 0,35 mesuré sur des questions hors sujet.
- P3 : Prophet non utilisé (installation lourde sous Windows) ; SARIMA de statsmodels.
- P3 : injection des fraudes connues dans le seed faite dès P3 (nécessaire pour mesurer A7.c) ; `seeder(..., fraudes=False)` donne un seed propre.
- P3 : une anomalie ouverte qui n'est plus détectée est retirée à l'analyse suivante ; une anomalie confirmée ou rejetée par un auditeur est conservée.
- P3 : score de crédit visible seulement par l'organisation concernée et l'administrateur jusqu'au consentement (P5).
- P4 : référentiel de conformité en code (`conformite/referentiel.py`), recopié dans la table `standard` à chaque initialisation : un seul point de vérité, lisible et testé.
- P4 : un certificat compte pour un lot s'il est émis, non expiré et porté par le lot, un lot source ou une organisation de sa chaîne.
- P4 : workflow d'audit étendu d'un état `refusee` (absent de la SPEC) pour qu'une inspection défavorable ait une issue.
- P4 : documents PDF générés sans compression de page (texte vérifiable par les tests) ; QR → page publique de vérification `/document/{id}`.
- P4 : la comparaison d'un PDF reçu se fait dans le navigateur (SHA-256 local) : le fichier n'est pas envoyé.
- P4 : rappel = ascendants + lots des mêmes parcelles sur ± 120 jours + tous les descendants ; les lots déjà clos (fusionnés, divisés) sont listés sans nouvel événement.
- P4 : notifications dans une table dédiée (canal « app » réel, SMS simulé) ; Web Push, e-mail et WhatsApp en P6.
- P4 : avis limité par l'empreinte d'un identifiant d'appareil anonyme (navigateur), à défaut IP + navigateur.
- P4 : la saisie d'un résultat par un laboratoire passe par une page dédiée (code du lot) : un laboratoire n'a pas accès à la fiche complète des lots qu'il analyse.
- P5 : contrats signés comme les transferts (ECDSA P-256 sur JSON canonique, clés des DID conservées chiffrées par le serveur) ; le message signé inclut l'empreinte H_n du lot : un lot modifié entre-temps invalide la proposition.
- P5 : la réception d'une livraison par l'acheteur signe à la fois le transfert de propriété et celui de garde, puis chaîne l'événement « livraison » (ancré comme livraison validable).
- P5 : libération du séquestre déclenchée automatiquement juste après la validation de la livraison par un nœud (et possible à la demande) ; la condition est vérifiée par le contrat lui-même.
- P5 : un nœud ajouté en base après le déploiement des contrats est inscrit dans la gouvernance à sa première validation.
- P5 : décaissement d'un crédit accordé enregistré comme virement SIMULÉ réussi ; remboursements par mobile money SIMULÉ.
- P5 : le score de crédit (P3) devient visible par un financeur titulaire d'un consentement actif « score_credit ».
- P6 : Excel écrit directement (zip de fichiers XML Office Open XML) et Web Push écrit avec `cryptography` : aucune dépendance à télécharger (openpyxl, pywebpush) ; chaque format est vérifié par un test (relecture XML, vecteur RFC).
- P6 : clé VAPID lue dans `VAPID_CLE_PRIVEE`, sinon générée au premier usage et conservée chiffrée en base (paramètre `vapid`, masqué dans la console).
- P6 : les notifications restent dans la table `notification` (canal « app ») ; chaque envoi par canal est inscrit dans `envoi_notification` ; sans navigateur abonné, aucun envoi push n'est journalisé.
- P6 : les alertes antérieures à la migration 0007 sont marquées « notifiées » (déjà visibles dans l'application) pour ne pas inonder les utilisateurs.
- P6 : les alertes météo sont limitées à une par type et par organisation (la plus proche), pas une par jour de prévision.
- P6 : le contenu de formation est en code (`pilotage/formation_contenu.py`), comme le référentiel de P4 : un seul point de vérité, testé.
- P6 : une saisie d'un agent au nom d'un adhérent est tracée dans le journal append-only par `exiger_saisie_pour` (aucune route à modifier).
- P6 : une diffusion stocke la liste des organisations ciblées (JSONB) pour savoir qui peut la lire ; les événements et formations sont visibles de tous les comptes.
- P6 : l'arbitre d'un litige est l'administration ou une institution (auditeur) ; une décision en faveur de l'acheteur sur un contrat en séquestre rappelle la règle du contrat (remboursement possible à l'échéance si la livraison n'est pas validée).
- P6 : un nœud proposé est créé en base inactif ; il devient actif quand le contrat exécute la proposition au quorum.
- P7 : idempotence par middleware (en-tête `Idempotency-Key` standard) plutôt que des identifiants client dans chaque
  route : toutes les écritures en bénéficient sans modifier les routes ; seules les réponses 2xx sont mémorisées.
- P7 : file hors ligne limitée aux deux saisies du producteur au champ (récolte, lot) ; les autres écrans restent
  consultables hors ligne (cache) mais leurs écritures demandent le réseau (solution la plus simple).
- P7 : service worker écrit à la main (≈ 80 lignes) au lieu d'un plugin PWA (pas de dépendance à télécharger).
- P7 : USSD sans état (texte cumulé, comme les passerelles du marché) : pas de table de sessions.
- P7 : lecture des fichiers Excel avec la bibliothèque standard (zip + XML), comme l'écriture en P6.
- P7 : suppression de compte = anonymisation (pas d'effacement des lots) : obligation de traçabilité et blockchain
  immuable ; expliqué à l'utilisateur avant confirmation.
- P7 : sauvegarde au format personnalisé de `pg_dump` (compressé, restauration sélective) ; restauration toujours
  dans une base neuve ; en Docker, `pg_dump` du conteneur `db` (même version que le serveur).
- P7 : campagne 2025 ajoutée après l'injection des fraudes (vérité terrain de P3 inchangée) ; transports en route
  choisis parmi les lots encore dans le délai de stockage de leur filière.
- Chatbot TF-IDF, conseils agronomiques par règles, ZK limité à la divulgation sélective (Merkle), vision anacarde d'abord, SARIMA avant Prophet (décisions de l'étape 0).

## Problèmes connus
- Docker absent sur la machine de développement : PostgreSQL 16 + PostGIS 3.7 installés en version portable dans `C:\Users\aimea\outils` (hors dépôt) pour exécuter les tests. À démarrer avec `C:\Users\aimea\outils\pgsql\bin\pg_ctl.exe -D C:\Users\aimea\outils\pgdata start`.
- Python 3.11 installé via uv (seul 3.14 était présent).
- Machine lente aux imports Python (≈ 10 s) : la suite backend prend plus d'une heure ; le seed complet ≈ 10 min (1 003 lots) et l'évaluation de la détection ≈ 4 min.
- Traductions fon et yoruba provisoires, marquées « à faire relire » dans les fichiers ; à valider par des locuteurs natifs avant la démo.
- Entraînement des modèles de vision très lent sur cette machine (CPU seul : ≈ 4,5 h pour le modèle DÉMO) ; nombre d'images par classe plafonné (`IA_MAX_PAR_CLASSE`) pour les feuilles et le DÉMO.
- Temps de réponse variables sur la machine de développement : un passage isolé du test de la page de scan (P2, seuil 2 s) a mesuré 11 s sur un processus froid, puis 4 passages sur 4 sont restés sous 2 s ; l'API chaude répond en ≈ 0,9 s.
- `starlette.testclient` émet un avertissement de dépréciation (httpx) sans impact.
