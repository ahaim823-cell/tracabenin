# Comment démarrer avec Claude Code

## Prérequis
- Git, Docker + Docker Compose, Node.js 20+, Python 3.11+
- Claude Code installé et connecté à ton abonnement

## Étapes
1. Dézipper ce dossier, puis dans un terminal :
   cd tracabenin
   git init && git add . && git commit -m "Initialisation : cadrage du projet"
2. Lancer Claude Code dans le dossier :
   claude
3. Coller exactement ce message :
   Lis PROMPT_MAITRE.md et exécute-le. Respecte CLAUDE.md.
4. Claude Code produit SPEC.md et PLAN.md puis s'arrête. RELIS-LES (c'est le moment le plus important), corrige si besoin, puis réponds : "validé, continue".
5. À la fin de chaque phase : lance l'application toi-même, clique partout, puis réponds "continue".
   Conseil : démarre une session propre (nouvelle conversation) à chaque phase ; CLAUDE.md, PLAN.md et PROGRESS.md servent de mémoire.

## Calendrier conseillé (14 jours)
- Jours 1-2 : étape 0 (spec validée) + P0
- Jours 3-10 : une phase tous les 1 à 2 jours (P1 à P6)
- Jours 11-13 : P7, répétitions de la démo, correction des défauts visibles
- Jour 14 : gel du code, aucune nouvelle fonctionnalité, vidéo de secours de la démo

## À surveiller
- Quotas d'usage de ton abonnement : privilégier des sessions par phase.
- Ne rien présenter comme réel si c'est simulé (mobile money, satellite, USSD opérateur, modèles sur données simulées).
- Ne jamais commiter le fichier .env.
