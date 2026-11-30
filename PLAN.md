# PLAN : TraçaBénin (14 jours, du 30/11 au 13/12/2026)

Chaque phase suit la boucle : implémenter → tests (unitaires + intégration + ≥ 1 bout en bout) → tout lancer et corriger → auto-vérification des critères SPEC.md un par un → PROGRESS.md → commit → rapport → **arrêt et attente du « continue »**.
Les numéros de critères (A…) renvoient à SPEC.md §6.

## Arborescence cible
```
tracabenin/
├ docker-compose.yml, .env.example, README.md
├ backend/   app/{api,services,formules,ia,simulateurs,modeles,schemas,core}, alembic/, tests/{unit,integration}, scripts/seed.py
├ blockchain/ contracts/, test/, scripts/deploy.ts, hardhat.config.ts
├ frontend/  src/{pages,components,i18n,offline,api}, tests/ (Vitest), e2e/ (Playwright)
├ ia/        notebooks/ et scripts d'entraînement, modeles/ (poids ignorés par git, re-téléchargeables)
└ docs/      ARCHITECTURE.md, FORMULES.md, MODELES.md, DEMO.md
```

---

## P0 Fondations (jours 1-2)
**Fonctionnalités** : squelette backend FastAPI (config `.env`, logs JSON, `/sante`), SQLAlchemy + Alembic + PostGIS, modèles identités/filières/journal, auth OTP [SIMULÉ SMS] + JWT + refresh + révocation, rôles et dépendance `exiger_role`, filtrage par organisation, journal d'activité append-only (trigger), chiffrement des champs sensibles, module `formules/` complet (les 9 formules, fonctions pures), squelette front (Vite + TS + Tailwind, design system : boutons 48 px, couleurs par filière, icônes), i18n fr/en/fon/yo, routage, écran de connexion OTP, docker-compose (db, backend, frontend, hardhat vide), CI locale (`make test`, ruff, eslint).
**Tests** : U formules (valeurs à la main pour chacune), U OTP/JWT ; I inscription → OTP → `/moi`, 403 sur la matrice de rôles (A1.4), journal non modifiable (A16.3) ; E Playwright connexion OTP.
**Démo** : `docker compose up` → page de connexion en 4 langues, connexion par OTP lu dans la console admin, OpenAPI sur `/docs`.
**Critères** : A1.4, A1.7, A1.8, A16.3, A17.1-A17.3, formules §1-9 (U).

## P1 Cœur métier (jours 3-4)
**Fonctionnalités** : acteurs (10 types, KYC, DID, adhésions, profil public, multi-utilisateurs), exploitations, parcelles (GeoJSON, marche GPS, superficie, chevauchement, photos, carte Leaflet, historique, conversion bio), production (calendrier, intrants, irrigation, récoltes, pratiques durables, rappels), lots (code, QR, étiquette PDF, multi-parcelles, fusion/division, pesées, péremption), stocks et entrepôts, bilan matière, chaîne (9 étapes, événements chaînés H_n, transferts double signature, transport + simulateur GPS, IoT [SIMULÉ], alertes déviation/froid/délais, preuve de livraison, points de contrôle), première version du **seed** (communes imposées, lot vedette Savalou → Cotonou).
**Tests** : U fusion/division, bilan matière, déviation, délais, génération de code ; I parcours complet d'un lot via API ; E « créer parcelle → récolte → lot → QR → transport → livraison » sur mobile 360 px.
**Démo** : carte des 400 parcelles, création d'un lot et impression de son étiquette QR, trajet simulé avec alerte de déviation.
**Critères** : §1, §2, §3 (hors A3.6-A3.8), §4, §5.

## P2 Blockchain (jours 5-6)
**Fonctionnalités** : contrats Solidity `LotRegistry`, `Gouvernance`, `Sequestre`, `CertificatNFT` (ERC-721 + badge non transférable) ; déploiement auto sur nœud Hardhat du docker-compose, script Amoy ; service web3.py d'ancrage (file d'attente, reprise sur échec), DID ancré, empreintes de fichiers, vérificateur public (recalcul chaîne + comparaison, preuve de Merkle par événement), export du journal d'audit, **page de scan publique** v1 (fiche, parcours, carte, statut vérifié), vérification express.
**Tests** : H couverture ≥ 90 % ; I ancrage réel sur Hardhat, altération en base détectée ; E scan du lot vedette → badge « vérifié », puis altération → « non conforme ».
**Démo** : scanner le QR du lot vedette, voir les transactions et l'horodatage de bloc ; trafiquer la base en direct et montrer l'alerte.
**Critères** : §6, A9.1-A9.3, A19.3.

## P3 IA (jours 7-8)
**Fonctionnalités** : (1) vision **anacarde d'abord** : recherche d'un jeu public d'images de noix de cajou (Kaggle/Mendeley) ; transfert d'apprentissage MobileNetV3-Small (PyTorch), export ONNX/TorchScript léger, grade A/B/C ; puis ananas/soja/karité avec le même pipeline ([DÉMO] si données simulées) ; maladies des plantes ([DÉMO] probable) ; (2) anomalies : z-score rendement, bilan matière, itinéraires/délais, doublons (similarité nom + téléphone + géométrie), Isolation Forest, score de risque lot/acteur ; (3) NDVI et déforestation [SIMULÉ Sentinel] ; (4) prévisions rendement/prix (statsmodels SARIMA ; Prophet si l'installation passe), recommandation de période de vente, conseils agronomiques par règles, météo [SIMULÉ] ; (5) chatbot TF-IDF multilingue + assistant acheteur ; (6) scores qualité, conformité, crédit (régression logistique [DÉMO]).
**Tests** : U NDVI, z-score, conformité, logistique (valeurs à la main) ; I détection des fraudes injectées (rappel ≥ 90 %) ; E photo → grade affiché.
**Livrable doc** : docs/MODELES.md (jeux de données, licences, métriques précision/rappel/F1/matrice de confusion par modèle, limites).
**Démo** : photo de noix → grade ; tableau des anomalies trouvées dans le seed ; question au chatbot en fon.
**Critères** : §7.

## P4 Conformité et environnement (jour 9)
**Fonctionnalités** : standards × filière × marché, check-list automatique, certificats et analyses labo [SIMULÉ labo], expirations et rappels, workflow d'audit (machine à états), documents d'export PDF (4 types, mention non officielle), passeport numérique (JSON-LD, GS1, EPCIS), non-conformités, rappel de lots (généalogie récursive + notifications), empreinte carbone (facteurs sourcés), eau/intrants/biodiversité, preuve zéro déforestation, agroforesterie ; enrichissement page de scan (carbone, social, certifications, avis, contrefaçon).
**Tests** : U carbone, expiration, machine à états ; I rappel sur 1000 lots < 2 s ; E rappel lancé → notifications visibles.
**Démo** : générer le certificat d'origine du lot vedette, déclencher un rappel.
**Critères** : §8, §9 (A9.4-A9.7, A9.9), §13.

## P5 Valeur économique (jour 10)
**Fonctionnalités** : annuaire et filtres, offres/demandes, mise en relation, contrats signés, enchères, séquestre on-chain libéré à la livraison, mobile money MTN/Moov/Celtiis et virement [SIMULÉ], commandes/factures, prix de référence ; financement : profil, consentement, crédit/préfinancement/sur contrat, remboursements, assurance indicielle [SIMULÉ météo], subventions, tableau financeur ; simulateur de valeur captée.
**Tests** : U enchère, déclenchement assurance ; I consentement retiré → 403 ; E achat d'un lot → paiement simulé → livraison → libération du séquestre.
**Critères** : §10, §11, A9.8, A19.2.

## P6 Pilotage (jour 11)
**Fonctionnalités** : tableaux de bord producteur/coopérative/exportateur/institution/financeur, carte thermique, KPI, rapports PDF/Excel et planifiés, comparaisons ; notifications (Web Push réel, SMS/e-mail/WhatsApp [SIMULÉ]), messagerie, diffusions, annonces ; formation (modules, audio, quiz, attestations, bibliothèque, forum, mode agent de terrain) ; console admin complète (validateurs, gouvernance, litiges, consentements, filières, page « Modules simulés »), gamification (badges, niveaux, label « Made in Bénin certifié »).
**Tests** : U KPI à la main, badges ; I chaque tableau ; E coopérative diffuse un avis → producteur le reçoit.
**Critères** : §12, §14, §15, §16, A19.5, A19.6.

## P7 Finition (jours 12-13)
**Fonctionnalités** : PWA hors ligne complète (IndexedDB, file de synchro idempotente), simulateur USSD/SMS, saisie vocale, ajout de la filière cacao par configuration, API partenaires (clés), import/export CSV/Excel, `/metriques`, sauvegarde/restauration, export/suppression de mes données ; seed final (200/400/1000 + fraudes + vérité terrain), jumeau numérique (carte des flux), passeport UE ; documentation : README (3 commandes), ARCHITECTURE.md, FORMULES.md (complété : seuils justifiés, facteurs d'émission sourcés), MODELES.md, DEMO.md (script 5 min) ; test complet sur machine neuve.
**Tests** : E hors ligne (mode avion Playwright), E USSD, E parcours de démo complet (celui de DEMO.md, automatisé).
**Critères** : A3.6-A3.8, §17 (A17.5-A17.7), §18, §19.

## Jour 14 : gel
Aucune nouvelle fonctionnalité ; répétitions ; vidéo de secours de la démo.

---

## Gestion du risque de périmètre
Le cahier des charges est très large pour 14 jours. Règle de priorisation si le temps manque (dans l'ordre de sacrifice) : forum, enchères, rapports planifiés, bariba/dendi, biométrie, crédits carbone, Prophet (SARIMA seul), modèles vision des filières autres que l'anacarde (pipeline identique, [DÉMO]). **Jamais sacrifiés** : parcours lot vedette, blockchain + vérificateur, page de scan, anomalies sur le seed, PWA mobile, honnêteté SIMULÉ/DÉMO. Toute réduction sera signalée dans le rapport de phase et PROGRESS.md, jamais cachée.
