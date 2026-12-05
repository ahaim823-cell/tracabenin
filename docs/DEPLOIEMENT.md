# Mise en ligne : Vercel (interface) + Render (API, blockchain, base)

```
Navigateur ──► https://<projet>.vercel.app ── /api/* relayé ──► https://tracabenin-api.onrender.com
                (interface React, PWA)                           (FastAPI + nœud Hardhat interne)
                                                                         │
                                                                 PostgreSQL + PostGIS (Render)
```

L'interface et l'API partagent la même adresse pour le navigateur (Vercel relaie `/api`), donc ni CORS ni cookie
tiers. Toutes les données sont **FICTIVES** ; paiement, SMS, satellite restent **SIMULÉS**.

## Ce qui est mis en ligne

| Élément | Où | Remarque |
|---|---|---|
| Interface | Vercel, dossier `frontend/` | `frontend/vercel.json` : build Vite, relais `/api`, routage côté client |
| API + nœud blockchain | Render, un seul service Docker (`deploiement/Dockerfile.render`) | Le nœud Hardhat n'écoute que dans le conteneur |
| Base | Render PostgreSQL 16 (PostGIS) | Chargée au premier démarrage depuis `backend/donnees_demo/tracabenin_demo.sql.gz` |

## 1. Préparer les données (sur la machine de développement)

```bash
PGPASSWORD=<mot de passe local> PG_BIN=<dossier de pg_dump> bash scripts/exporter_donnees_demo.sh
```

Le script copie la base locale, **tire de nouveaux secrets** (les secrets du `.env` local ne quittent jamais la
machine), rechiffre les données personnelles, puis écrit :
- `backend/donnees_demo/tracabenin_demo.sql.gz` (≈ 3 Mo, commité) ;
- `deploiement/cle_render.txt` (`JWT_SECRET` et `CHIFFREMENT_CLE`, **ignoré par git**, à coller dans Render).

Commiter et pousser l'export.

## 2. Render (API + base)

1. Créer un compte sur https://render.com avec « Sign in with GitHub ».
2. **New → Blueprint**, autoriser l'accès au dépôt `tracabenin`, choisir la branche `main`.
3. Render lit `render.yaml` et demande les deux valeurs secrètes : coller `JWT_SECRET` et `CHIFFREMENT_CLE` depuis
   `deploiement/cle_render.txt`.
4. **Apply**. Premier déploiement : construction ≈ 10 min, puis chargement des données ≈ 2 à 5 min.
5. Noter l'adresse du service (en haut de sa page). Si ce n'est pas exactement
   `https://tracabenin-api.onrender.com`, la reporter dans `frontend/vercel.json` et pousser.

Contrôle : `https://tracabenin-api.onrender.com/api/v1/sante` répond.

## 3. Vercel (interface)

1. Créer un compte sur https://vercel.com avec « Continue with GitHub ».
2. **Add New → Project**, importer `tracabenin`.
3. **Root Directory : `frontend`** (le reste est lu dans `vercel.json`). **Deploy**.
4. L'adresse publique est du type `https://tracabenin-xxxx.vercel.app`.

## Limites de l'offre gratuite (à connaître avant une démo)

- **Mise en veille** : sans visite pendant 15 min, Render endort l'API ; la visite suivante attend ≈ 1 min.
  Ouvrir le site 5 minutes avant de présenter.
- **Nœud blockchain remis à zéro à chaque réveil ou redéploiement** : l'API redéploie les contrats et refait tous
  les ancrages en arrière-plan (≈ 4 000 sur les données de démo). Pendant ce temps, un lot peut s'afficher
  « en attente d'ancrage ». Ouvrir le site un peu avant la démo laisse le temps de rattraper.
- Pour éviter la mise en veille : un service de surveillance gratuit (UptimeRobot, cron-job.org) qui appelle
  `/api/v1/sante` toutes les 10 minutes. Render compte 750 h gratuites par mois, assez pour un service toujours actif.
- **Base gratuite Render : 30 jours**, puis supprimée si elle n'est pas passée en offre payante. Pour la recréer :
  nouveau Blueprint, les données se rechargent toutes seules.
- Le nœud Hardhat utilise les comptes publics de Hardhat : c'est un **réseau de démonstration**, pas une preuve
  opposable. Pour une preuve publique : Polygon Amoy (README, « Blockchain »).
