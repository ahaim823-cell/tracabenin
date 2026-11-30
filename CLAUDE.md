# Projet TraçaBénin : traçabilité agricole (blockchain + IA), Bénin

## Mission
Plateforme de traçabilité de l'anacarde, de l'ananas, du soja et du karité, de l'exploitation à l'export.
Livrable : une application complète, démontrable de bout en bout, pour un hackathon dans ~14 jours.
Documents de référence : FEATURES.md (cahier des charges), docs/CONTEXTE.md (description du projet), docs/FORMULES.md (formules).

## Stack imposée
- Backend : Python 3.11, FastAPI, SQLAlchemy, Alembic, PostgreSQL + PostGIS (docker-compose)
- Blockchain : Solidity + Hardhat (réseau local, déployable sur testnet Polygon Amoy), web3.py côté backend
- IA : PyTorch (vision), scikit-learn (anomalies, scoring), statsmodels/Prophet (prévisions)
- Front : React + Vite + TypeScript + Tailwind, PWA (mode hors ligne, IndexedDB), Leaflet pour les cartes
- Tests : pytest, Hardhat tests, Vitest, Playwright pour le parcours de bout en bout
- Langues : français par défaut, anglais, + fon et yoruba pour les libellés clés (i18n)

## Règles de travail (obligatoires)
1. Travailler par phases définies dans PLAN.md. Ne jamais commencer une phase sans avoir terminé la précédente.
2. À la fin de chaque phase : lancer TOUS les tests, corriger jusqu'à ce qu'ils passent, lancer le linter, puis faire un commit Git clair.
3. Tenir à jour PROGRESS.md : ce qui est fait, ce qui reste, les décisions prises, les problèmes connus.
4. Ne jamais mentir sur l'état du projet : si une fonctionnalité est simulée (mobile money, satellite, laboratoire, modèle entraîné sur données simulées), le marquer "SIMULÉ" dans le code, dans PROGRESS.md et dans l'interface admin.
5. Aucun secret dans le dépôt (clés, mots de passe) : utiliser .env et fournir .env.example.
6. Chaque fonctionnalité a : un endpoint documenté (OpenAPI), des tests, et un écran ou une commande de démonstration.
7. Écrire du code simple et lisible, commenté en français aux endroits non évidents.
8. En cas de doute entre deux conceptions, choisir la plus simple et le noter dans PROGRESS.md.
9. Ne pas supprimer de fichiers existants sans raison ; ne jamais réécrire un module qui passe ses tests sans nécessité.
10. Ne jamais affaiblir ou supprimer un test pour le faire passer.
11. Les formules de docs/FORMULES.md doivent être implémentées telles quelles, avec des tests unitaires qui vérifient des valeurs calculées à la main.

## Formules à implémenter explicitement (détail dans docs/FORMULES.md)
- Chaînage des événements : H_n = SHA-256( JSON_canonique(événement_n) || H_(n-1) ). Seul H_n est ancré sur la blockchain.
- Distance d'itinéraire (haversine) : d = 2R·arcsin( racine( sin²(Δφ/2) + cos φ1·cos φ2·sin²(Δλ/2) ) ), R = 6371 km.
- Bilan matière d'un lot : écart = (Σ entrées − Σ sorties) / Σ entrées ; anomalie si |écart − p_f| > τ (p_f : perte normale de la filière f, τ : seuil).
- Anomalie de rendement : y = quantité / superficie ; z = (y − μ_(f,r)) / σ_(f,r) ; anomalie si |z| > 3. Compléter par Isolation Forest.
- NDVI = (NIR − Rouge) / (NIR + Rouge).
- Score de conformité du producteur : C = Σ w_i · s_i, s_i dans [0,1], poids : documents 0,25 ; traçabilité complète 0,25 ; qualité 0,20 ; environnement 0,15 ; historique de livraison 0,15.
- Score de crédit alternatif : p = 1 / (1 + exp(−(β0 + Σ β_j·x_j))).
- Empreinte carbone d'un lot : somme (intrants + transport + transformation), chaque facteur d'émission documenté.
