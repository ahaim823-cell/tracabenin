# IA : entraînement des modèles de vision

Les modèles servis par le backend sont des fichiers **ONNX** (quelques Mo) avec une fiche JSON de métriques, dans
`backend/app/ia/modeles/`. Ils sont versionnés pour que `docker compose up` fonctionne sans entraînement. Les images
ne sont **pas** versionnées : `ia/donnees/` est ignoré par git et se re-télécharge.

## 1. Environnement (PyTorch CPU)

```bash
cd ia
uv sync          # torch + torchvision CPU, onnx, scikit-learn
```

## 2. Données

| Jeu | Source | Licence | Usage |
|---|---|---|---|
| Cashewnuts Datasets | `kaggle datasets download muthumphil11/cashewnuts-datasets -p donnees/brut/noix --unzip` | CC0-1.0 | grade des amandes de cajou (réel) |
| cashew-image-dataset | `kaggle datasets download ayushbpanchal/cashew-image-dataset -p donnees/brut/feuilles --unzip` | MIT | maladies des feuilles d'anacardier (réel) |
| Images générées | `uv run python scripts/generer_images_demo.py` | — | ananas, soja, karité **[DÉMO]** |

Le téléchargement Kaggle demande un compte et un jeton (`~/.kaggle`). **Attention** : le jeu des amandes ne contient
que 93 images distinctes (7 500 fichiers dupliqués, « test » = copies de l'entraînement). Le script dédoublonne par
empreinte MD5 et évalue par validation croisée par image unique (voir `docs/MODELES.md`).

## 3. Entraînement

```bash
IA_PASSAGES=6 uv run python scripts/entrainer_vision.py noix
IA_PASSAGES=1 IA_MAX_PAR_CLASSE=100 uv run python scripts/entrainer_vision.py demo
IA_PASSAGES=1 IA_MAX_PAR_CLASSE=150 uv run python scripts/entrainer_vision.py feuilles
```

Chaque commande écrit `backend/app/ia/modeles/<nom>.onnx` et `<nom>.json` (classes, métriques, matrice de confusion).
Le score de crédit [DÉMO] s'entraîne côté backend : `cd backend && python -m app.ia.entrainer_credit`.
