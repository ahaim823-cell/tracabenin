# PROMPT MAÎTRE : à exécuter par Claude Code

Tu es l'ingénieur principal d'un projet de hackathon que nous devons livrer dans 14 jours. Lis d'abord CLAUDE.md, docs/CONTEXTE.md, docs/FORMULES.md et FEATURES.md, et respecte CLAUDE.md strictement.

## OBJECTIF
Construire une plateforme de traçabilité agricole complète (blockchain + IA) pour l'anacarde, l'ananas, le soja et le karité au Bénin, avec TOUTES les fonctionnalités listées dans FEATURES.md (19 sections). Le produit final doit être fonctionnel, testé, et démontrable de bout en bout.

## ÉTAPE 0 : PLANIFICATION (ne code pas encore)
1. Produis SPEC.md : entités, schéma de base de données, API, règles métier, rôles et permissions, et pour chaque fonctionnalité de FEATURES.md des critères d'acceptation mesurables.
2. Produis PLAN.md : phases ordonnées, chacune avec ses fonctionnalités, ses tests et sa démonstration. Ordre :
   - P0 Fondations (auth, rôles, DB, API, design system, i18n, docker-compose)
   - P1 Cœur métier (acteurs, parcelles, lots, QR codes, étapes de la chaîne, stocks, bilan matière)
   - P2 Blockchain (smart contracts, ancrage des hash, vérificateur public, page de scan)
   - P3 IA (qualité par vision, anomalies, scoring, prévisions, chatbot)
   - P4 Conformité (certifications, documents d'export, rappel de lots, empreinte carbone)
   - P5 Valeur économique (place de marché, paiement simulé mobile money, financement, assurance)
   - P6 Pilotage (tableaux de bord par rôle, notifications, formation)
   - P7 Finition (PWA hors ligne, USSD/SMS simulé, données de démonstration, bonus, documentation, script de démo)
3. Mets à jour PROGRESS.md. Affiche-moi SPEC.md et PLAN.md en résumé, puis ATTENDS ma validation avant de coder.

## BOUCLE DE TRAVAIL (pour chaque phase, après validation)
a. Implémente la phase.
b. Écris les tests (unitaires + intégration + au moins un test de bout en bout de la phase).
c. Lance tout. Corrige jusqu'à ce que tout passe. Ne contourne jamais un test en l'affaiblissant.
d. Auto-vérification : relis les critères d'acceptation de SPEC.md pour cette phase, un par un, et prouve chacun (commande exécutée, résultat obtenu). Liste les écarts restants.
e. Corrige les écarts, relance les tests, mets à jour PROGRESS.md, fais un commit.
f. Termine par un rapport court : fait / simulé / risques / prochaine phase. Puis ARRÊTE-TOI et attends mon "continue".

## DONNÉES DE DÉMONSTRATION
Crée un script de seed qui génère des données réalistes : 200 producteurs, 400 parcelles réparties dans les communes productrices (anacarde : Savalou, Parakou, Djougou, Bassila ; ananas : Allada, Zè, Tori-Bossito ; soja : Banikoara, Kandi ; karité : Natitingou, Tanguiéta, Kouandé), 1000 lots, avec quelques fraudes injectées volontairement pour que la détection d'anomalies ait quelque chose à trouver. Prévois un lot "vedette" avec un parcours complet de la parcelle à l'export (Savalou vers le port de Cotonou).

## IA : HONNÊTETÉ SUR LES MODÈLES
- Vision : utilise un jeu de données public d'images (ou un modèle pré-entraîné adapté par transfert d'apprentissage) ; si les données manquent pour une filière, génère un jeu simulé et marque clairement le modèle "DÉMO". Commence par UNE filière bien faite avant d'étendre.
- Pour chaque modèle, rapporte ses métriques sur un jeu de test (précision, rappel, F1, matrice de confusion) dans docs/MODELES.md.

## QUALITÉ ATTENDUE
- Interface simple, utilisable par un producteur peu lettré (gros boutons, icônes, voix), mobile d'abord.
- Documentation : README (installation en 3 commandes via docker-compose), docs/ARCHITECTURE.md, docs/FORMULES.md, docs/MODELES.md, docs/DEMO.md (script de démo de 5 minutes, pas à pas).
- Le projet doit démarrer sur une machine neuve avec : cp .env.example .env && docker compose up.

Commence maintenant par l'ÉTAPE 0.
