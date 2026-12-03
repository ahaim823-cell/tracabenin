# Modèles d'intelligence artificielle (P3, mis à jour en P7)

Ce document décrit, pour chaque modèle : données, licence, protocole d'évaluation, métriques et limites.
Règle du projet : tout modèle entraîné sur des données simulées est marqué **[DÉMO]** dans le code, l'API (`demo: true`),
l'interface et la console d'administration (page « Modules simulés » et liste des modèles).

| Modèle | Données | Statut | Métrique principale |
|---|---|---|---|
| Grade des amandes de cajou (vision) | Kaggle, réel, CC0 | Réel, **jeu très petit** | exactitude 93,5 %, F1 macro 0,88 (validation croisée, 93 images) |
| Maladies des feuilles d'anacardier (vision) | Kaggle, réel, MIT | Réel | exactitude 87,9 %, F1 macro 0,88 (validation croisée, 750 images) |
| Défauts ananas / soja / karité (vision) | images générées | **[DÉMO]** | exactitude 98 % sur dessins (sans valeur réelle), §3 |
| Humidité estimée | capteur simulé | **[DÉMO]** | régression linéaire, voir §4 |
| Détection d'anomalies et de fraudes | seed + fraudes injectées | règles réelles, données fictives | voir §5 |
| Prévisions de prix et de rendement | séries simulées | **[DÉMO]** | voir §6 |
| Score de crédit | producteurs simulés | **[DÉMO]** | AUC 0,81 |
| Chatbot | base de connaissances rédigée | réel (fon / yoruba à valider) | voir §8 |

## 1. Grade des amandes de cajou (A7.a1-a4)

- **Données** : « Cashewnuts Datasets » (Kaggle `muthumphil11/cashewnuts-datasets`), licence **CC0-1.0**. 6 classes :
  `240` (amande entière, gros calibre), `White` (entière blanche), `SW` (roussie), `Split` (brisée),
  `Blackcashew` (noircie : défaut de séchage, moisissure ou insectes), `Rawcashew` (noix brute non décortiquée).
- **Problème découvert et corrigé** : le jeu annonce 7 200 images (5 400 d'entraînement, 1 800 de test) mais, après
  comparaison des empreintes MD5, il ne contient que **93 images distinctes** ; 1 800 des 1 801 images de « test » sont
  des copies exactes d'images d'entraînement. Une évaluation sur ce « test » aurait donné des chiffres trompeurs.
  Le script `ia/scripts/entrainer_vision.py` dédoublonne donc les images avant tout.
- **Méthode** : transfert d'apprentissage MobileNetV3-Small (ImageNet, convolutions gelées) ; tête 576 → 256 → 6
  entraînée sur la version propre et 6 versions augmentées de chaque image (fond, rotation, symétrie, luminosité,
  contraste) ; perte pondérée par l'inverse de l'effectif des classes. Export ONNX (4,3 Mo), inférence onnxruntime.
- **Protocole** : validation croisée stratifiée en 4 plis **par image unique** (une image et ses augmentations ne sont
  jamais à la fois en apprentissage et en évaluation). Chaque image est prédite une fois par un modèle qui ne l'a pas vue.

| Classe | Images | Précision | Rappel | F1 |
|---|---|---|---|---|
| 240 | 37 | 0,947 | 0,973 | 0,960 |
| Blackcashew | 15 | 1,000 | 0,867 | 0,929 |
| Rawcashew | 22 | 0,917 | 1,000 | 0,957 |
| SW | 4 | 0,500 | 0,500 | 0,500 |
| Split | 6 | 1,000 | 1,000 | 1,000 |
| White | 9 | 1,000 | 0,889 | 0,941 |
| **Global** | **93** | exactitude **0,935** | | F1 macro **0,881** |

Matrice de confusion (lignes = vraie classe, colonnes = prédiction, ordre 240, Black, Raw, SW, Split, White) :

```
240      36  0  0  1  0  0
Black     0 13  2  0  0  0
Raw       0  0 22  0  0  0
SW        2  0  0  2  0  0
Split     0  0  0  0  6  0
White     0  0  0  1  0  8
```

- **Du classifieur au grade** (formule 8, docs/FORMULES.md) : défauts = 100 × Σ P(classe) × poids ; KOR estimé
  d'après la classe **[DÉMO, hypothèse non étalonnée]** ; humidité saisie, sinon estimée **[DÉMO]** ; grade selon
  `filiere.seuils_grade`. Une mesure saisie remplace toujours l'estimation.
- **Limites** :
  - 93 images seulement, photographiées une par une sur fond neutre (détourées) : les métriques ont une forte
    incertitude (SW : 4 images) et ne garantissent rien sur des photos de terrain (tas de noix, éclairage variable) ;
  - le jeu classe des **amandes** (après décorticage) ; le commerce béninois porte surtout sur la **noix brute**, dont la
    qualité se mesure par un test de coupe (KOR) : la photo ne remplace pas ce test ;
  - pas de classe « impuretés » dans ce jeu (impuretés couvertes seulement par le modèle [DÉMO] du soja) ;
  - à refaire avec des photos béninoises annotées par des contrôleurs qualité.

## 2. Maladies des feuilles d'anacardier (A7.d4)

- **Données** : « cashew-image-dataset » (Kaggle `ayushbpanchal/cashew-image-dataset`), licence **MIT**, photos de
  feuilles d'anacardier prises au champ. 5 classes : `anthracnose`, `gumosis` (gommose), `healthy` (saine),
  `leaf miner` (mineuse), `red rust` (rouille rouge).
- **Fuite découverte et neutralisée** : 25 811 fichiers, 24 145 images distinctes ; **1 665 images figurent à la fois
  dans l'entraînement et le test d'origine** (anthracnose 152, gommose 182, saine 575, mineuse 130, rouille 626).
  Comme au §1, les images sont dédoublonnées (MD5) et le « test » fourni n'est pas utilisé.
- **Méthode** : identique au §1. Pour tenir dans le temps de calcul de la machine (CPU seul), **150 images uniques par
  classe** sont retenues (tirage à graine fixe, 750 au total), avec 1 version augmentée chacune. Entraînement : 9 min.
- **Protocole** : validation croisée stratifiée en 5 plis par image unique.

| Classe | Images | Précision | Rappel | F1 |
|---|---|---|---|---|
| anthracnose | 150 | 0,784 | 0,773 | 0,779 |
| gumosis | 150 | 0,987 | 0,987 | 0,987 |
| healthy | 150 | 0,848 | 0,853 | 0,851 |
| leaf miner | 150 | 0,842 | 0,853 | 0,848 |
| red rust | 150 | 0,933 | 0,927 | 0,930 |
| **Global** | **750** | exactitude **0,879** | | F1 macro **0,879** |

Matrice de confusion (ordre anthracnose, gumosis, healthy, leaf miner, red rust) :

```
anthracnose 116   0  13  15   6
gumosis       0 148   2   0   0
healthy      12   2 128   7   1
leaf miner   12   0   7 128   3
red rust      8   0   1   2 139
```

- **Limites** : l'anthracnose se confond avec la mineuse et les feuilles saines (taches précoces) ; 3 % seulement du
  jeu disponible est utilisé (un entraînement sur GPU avec toutes les images devrait améliorer ces chiffres) ;
  origine géographique et conditions de prise de vue des photos non documentées (à valider sur des feuilles béninoises) ; le modèle signale
  une maladie probable, il ne remplace pas un diagnostic d'agent phytosanitaire.

## 3. Défauts ananas / soja / karité [DÉMO]

- **Données** : aucun jeu public étiqueté n'a été trouvé pour les défauts d'ananas, de soja et de noix de karité.
  Les images sont **dessinées par programme** (`ia/scripts/generer_images_demo.py`, PIL, graine fixe) : 9 classes
  (ananas sain / meurtri / moisi, soja sain / cassé / impuretés, karité sain / moisi / parasité). 100 images uniques par
  classe retenues (900 au total), 1 version augmentée chacune.
- **Méthode et protocole** : identiques au §1 (MobileNetV3-Small, validation croisée stratifiée en 5 plis).
- **Résultats** : exactitude **0,980**, F1 macro **0,980**. Toutes les classes ananas et karité ≥ 0,99 ; soja cassé 0,98,
  soja impuretés 0,92 (rappel 0,89), soja sain 0,93.
- **Limites — à lire avant toute démonstration** : ces chiffres mesurent seulement la capacité du modèle à reconnaître
  des dessins réguliers ; ils ne disent **rien** de sa performance sur de vraies photos. Le modèle est marqué
  **[DÉMO]** partout (API `demo: true`, badge dans l'interface, liste des modèles de l'administration). Il sert à
  montrer le parcours complet (photo → grade) pour les quatre filières en attendant des photos réelles annotées.

## 4. Humidité estimée [DÉMO] (A7.a3)

Sans humidimètre, la valeur vient d'un **capteur capacitif SIMULÉ** (lecture 0-1023) converti par une régression linéaire
(moindres carrés, `numpy.polyfit`) sur 20 couples (lecture, humidité) simulés : lecture = 300 + 38 × humidité + bruit
(σ = 6). La pente obtenue (≈ 0,026 %/unité) retrouve la relation simulée ; test unitaire : lecture 604 → 8,0 % ± 0,3.
Valeur de démonstration uniquement : une humidité saisie la remplace toujours.

## 5. Détection d'anomalies et de fraudes (A7.c1-c5)

- **Méthode** : règles explicables (formules de docs/FORMULES.md) + Isolation Forest (scikit-learn, 200 arbres) comme
  indice d'atypicité complémentaire ; score de risque R = 1 − Π(1 − s_k) par lot et par acteur.
- **Vérité terrain** : `app/scripts/fraudes.py` injecte dans le seed 34 fraudes connues (graine fixe), enregistrées dans
  le paramètre `verite_terrain` : 10 rendements × 5, 8 bilans matière négatifs (pesée gonflée de 12 %), 6 transports
  déviés de 15 km (plus 6 transports normaux témoins), 5 producteurs inscrits en double (nom réécrit, même téléphone,
  parcelle superposée), 5 lots déclarés deux fois. Rapport : `python -m app.scripts.evaluer_detection`.
- **Résultats sur le seed final P7** (1 003 lots dont ≈ 600 de la campagne 2025, 405 parcelles, 226 organisations ;
  mêmes résultats qu'en P3 sur 404 lots) :

| Type | Injectées | Détectées | Faux positifs |
|---|---|---|---|
| Rendement (z-score) | 10 | 10 | 0 |
| Bilan matière | 8 | 8 | 0 |
| Itinéraire | 6 | 6 | 0 |
| Producteur en double | 5 | 5 | 0 |
| Lot en double | 5 | 5 | 0 |
| **Total** | **34** | **34 (rappel 100 %)** | **0 (précision 100 %)** |

  Le test d'intégration `test_ia_anomalies.py` rejoue la mesure sur un seed réduit (40 producteurs) et exige un rappel
  ≥ 90 % par type ; il vérifie aussi qu'un seed sans fraude ne produit aucune anomalie.
- **Faux positifs corrigés pendant le développement** (rapportés honnêtement) : les 2 parcelles du lot vedette avaient
  un rendement sous-déclaré (0,17 t/ha, z = −4) à cause d'une superficie trop grande dans le seed (corrigée à 3,1 ha) ;
  des doublons de lots signalaient l'original au lieu de la copie (date d'insertion identique : on compare désormais
  la date du premier événement) ; des anomalies corrigées restaient ouvertes (elles sont maintenant retirées à
  l'analyse suivante, sauf si un auditeur les a confirmées ou rejetées).
- **Faux positifs évités au seed final (P7)** : la première version des « transports en cours » faisait partir
  aujourd'hui des lots stockés depuis des mois → 6 anomalies « délai de stockage » légitimes du point de vue des
  règles, mais fausses pour la démo. Le seed ne fait plus partir que des lots encore dans le délai de leur filière ;
  le test `test_seed_final_campagne_2025_et_jumeau` exige zéro alerte sur des données propres.
- **Limites** : les fraudes injectées sont « franches » (× 5, + 12 %, 15 km) ; des fraudes plus subtiles (rendement × 1,5,
  détour de 3 km) passeraient sous les seuils. Les seuils (|z| > 3, D = 5 km, τ par filière) sont paramétrables.
  Le rendement suppose ≥ 10 campagnes historiques par filière et département (sinon niveau national).

## 6. Prévisions [DÉMO] (A7.d1-d2)

- **Données SIMULÉES** : aucune série publique fiable et téléchargeable de prix bord-champ au Bénin n'a été trouvée.
  Séries mensuelles de prix 2016-01 → mois dernier (tendance + saisonnalité avec creux à la récolte + bruit de 3 %) et
  séries annuelles de rendement 2010-2025, graine fixe (`app/ia/previsions.py`).
- **Modèles réels** (statsmodels) : SARIMA(1,1,1)(0,1,1)₁₂ sur log(prix) ; ARIMA(1,0,0) avec tendance pour le rendement.
  Prophet n'est pas utilisé (installation lourde sous Windows ; SARIMA suffit).
- **Évaluation** : apprentissage sans la fin de série, puis comparaison avec les 12 derniers mois (prix) ou les
  3 dernières campagnes (rendement) :

| Filière | Prix : MAE (FCFA/kg) | Prix : MAPE | Rendement : MAPE |
|---|---|---|---|
| Anacarde | 16,6 | 2,6 % | 10,2 % |
| Ananas | 6,2 | 2,8 % | 3,9 % |
| Soja | 11,4 | 2,9 % | 4,6 % |
| Karité | 9,7 | 4,0 % | 6,2 % |

- **Limites** : ces erreurs sont faibles parce que la série simulée a exactement la structure que SARIMA modélise ;
  elles ne disent rien de la précision sur de vrais marchés (chocs de prix, politique de prix plancher, change).
  Mois de vente conseillé = mois de prix prévu maximal, sans tenir compte du coût de stockage (affiché comme conseil).

## 7. Score de crédit [DÉMO] (A7.f3)

- **Données** : 4 000 producteurs **simulés** (superficie, ancienneté, conformité C, campagnes, rendement relatif,
  risque, livraisons) ; remboursement tiré selon une loi logistique « vraie » fixée à la main (`app/ia/entrainer_credit.py`).
- **Modèle** : régression logistique scikit-learn sur variables standardisées ; 3 000 producteurs d'apprentissage,
  1 000 de test. **AUC 0,806**, exactitude 0,895 (taux de remboursement simulé 0,888 : l'exactitude seule est peu
  informative, d'où l'AUC).
- **En production** : seule la formule p = σ(β0 + Σ β_j x_j) est appliquée (coefficients dans `modeles/credit.json`) ;
  les contributions β_j·x_j sont affichées, triées par influence.
- **Limites** : aucune donnée réelle de remboursement ; le modèle ne fait que retrouver les effets simulés. Partage avec
  un financeur uniquement après consentement (P5) ; en attendant, visible par le producteur et l'administrateur seuls.

## 8. Chatbot (A7.e1-e2)

- Base de connaissances `app/ia/connaissances.json` : 32 questions-réponses (démarches, qualité, prix, export,
  agronomie, application) en français et en anglais ; **21 réponses préparées en fon et en yoruba**, traductions
  provisoires **à faire relire par des locuteurs**.
- Recherche TF-IDF (mots + trigrammes de caractères, cosinus), seuil 0,35. Mesure sur des questions de contrôle : les
  bonnes questions obtiennent 0,54 à 1,0 ; des questions hors sujet (« recette du gâteau », « bonjour » avant l'ajout
  de l'entrée de salutation) obtenaient 0,25 à 0,29, d'où le seuil.
- Assistant acheteur : un code TB-… déclenche une réponse construite **uniquement** à partir des données publiques du
  lot (origine, parcours, statut de vérification blockchain). Aucun LLM externe : rien ne sort du serveur.

## 9. Saisie vocale et audio (P7, A3.7)

Aucun modèle n'est entraîné par le projet. La saisie vocale utilise la reconnaissance vocale **du navigateur**
(Web Speech API, `fr-FR` : Chrome, Edge, Android ; le son est traité par le service du navigateur, ce qu'il faut
signaler aux utilisateurs). Le texte reconnu est converti en quantité par des règles (`lib/nombresVocaux.ts`, testées) ;
il est toujours affiché pour vérification avant l'envoi. Pas de reconnaissance en fon ou en yoruba (aucun modèle
disponible dans les navigateurs) : ces langues ont des messages audio **préenregistrés** pour 10 écrans,
**SIMULÉS** (voix de synthèse française lisant le texte local, à remplacer par des enregistrements de locuteurs).
