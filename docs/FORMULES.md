# Formules utilisées dans TraçaBénin

Toutes les formules sont énoncées explicitement ; chaque formule doit avoir une fonction dédiée et un test unitaire avec un exemple calculé à la main.

## 1. Chaînage cryptographique des événements
H_0 = SHA-256("GENESIS")
H_n = SHA-256( JSON_canonique(événement_n) || H_(n-1) )
Seule l'empreinte H_n d'un lot est ancrée sur la blockchain (smart contract). Toute modification d'un événement passé change tous les H suivants.

## 2. Distance d'itinéraire (haversine)
d = 2R · arcsin( sqrt( sin²(Δφ/2) + cos(φ1) · cos(φ2) · sin²(Δλ/2) ) )
avec R = 6371 km, φ = latitude, λ = longitude (en radians), Δφ = φ2 − φ1, Δλ = λ2 − λ1.
Usage : écart entre l'itinéraire déclaré et la trace GPS ; alerte si un point s'éloigne de plus de D km du trajet prévu.

## 3. Bilan matière d'un lot
écart = (Σ entrées − Σ sorties) / Σ entrées
Anomalie si |écart − p_f| > τ, où p_f est la perte normale de la filière f (séchage, manutention) et τ un seuil paramétrable (valeurs initiales à documenter et justifier).

## 4. Détection d'anomalies de rendement
y = quantité récoltée / superficie de la parcelle
z = (y − μ_(f,r)) / σ_(f,r)  (f : filière, r : région)
Anomalie si |z| > 3. Complément : Isolation Forest (scikit-learn), avec score d'anomalie normalisé dans [0,1].

## 5. Indice de végétation (NDVI)
NDVI = (NIR − Rouge) / (NIR + Rouge), valeurs dans [−1, 1].
Usage : vérifier qu'une parcelle déclarée est bien cultivée ; suivre la santé de la culture.

## 6. Score de conformité du producteur
C = Σ_i w_i · s_i, avec s_i dans [0,1]
w_documents = 0,25 ; w_traçabilité = 0,25 ; w_qualité = 0,20 ; w_environnement = 0,15 ; w_livraison = 0,15 (somme = 1)
Le détail de chaque terme s_i est affiché à l'utilisateur (transparence).

## 7. Score de crédit alternatif
p = 1 / (1 + exp( −(β0 + Σ_j β_j · x_j) ))
Régression logistique entraînée sur variables d'historique (régularité de livraison, qualité moyenne, conformité, ancienneté, volumes). Afficher les variables les plus influentes. Marquer "DÉMO" si entraîné sur données simulées.

## 8. Qualité d'un lot
Grade A / B / C selon des seuils paramétrables par filière sur : calibre, humidité (%), taux de défauts (%).

## 9. Empreinte carbone d'un lot
E_lot = E_intrants + E_transport + E_transformation
E_transport = distance (km) × masse (t) × facteur d'émission (kg CO2e / t·km)
Chaque facteur d'émission est documenté avec sa source.

---

## Conventions d'implémentation (code : `backend/app/formules/`)

| Formule | Fichier | Précisions |
|---|---|---|
| 1. Chaînage | `chainage.py` | JSON canonique = RFC 8785 (clés triées, sans espace, UTF-8). « ‖ » = octets du JSON suivis de H_(n−1) en hexadécimal minuscule (ASCII). H_0 = `901131d8…1416a`. |
| 2. Haversine | `haversine.py` | Distance point → itinéraire : minimum des distances haversine aux points d'échantillonnage de chaque segment (pas ≤ 100 m). |
| 3. Bilan matière | `bilan_matiere.py` | Σ entrées doit être > 0. Règle complémentaire : écart < 0 (sorties > entrées) est toujours signalé. |
| 4. Rendement | `rendement.py` | σ = écart-type d'échantillon (ddof = 1). Anomalie si \|z\| strictement > 3. |
| 5. NDVI | `ndvi.py` | Indéfini (erreur) si NIR + Rouge = 0. |
| 6. Conformité | `conformite.py` | Renvoie C et le détail w_i·s_i affiché à l'utilisateur. |
| 7. Crédit | `credit.py` | Sigmoïde numériquement stable. |
| 8. Grade | `qualite.py` | Premier grade (A puis B) dont toutes les bornes sont respectées, bornes incluses ; sinon C. Mesure manquante = condition non respectée. |
| 9. Carbone | `carbone.py` | Facteurs d'émission et sources : complétés en phase P4. |

Chaque fonction est vérifiée par des valeurs calculées à la main dans `backend/tests/unit/test_formules.py`.

## Valeurs initiales de p_f (perte normale) et τ (seuil) du bilan matière

Valeurs **indicatives** retenues pour la démonstration, modifiables par filière dans la console d'administration (`PUT /api/v1/admin/filieres/{code}`). Elles devront être calibrées avec les coopératives à partir des pesées réelles.

| Filière | p_f | τ | Justification |
|---|---|---|---|
| Anacarde | 0,05 | 0,05 | Perte d'eau au séchage des noix brutes (≈ 10 % → 7-8 % d'humidité) et manutention : quelques pour cent. |
| Ananas | 0,10 | 0,07 | Produit frais et périssable : pertes post-récolte élevées (meurtrissures, tri, chaleur). |
| Soja | 0,03 | 0,04 | Grain sec stockable : pertes faibles (tri, manutention, insectes si le stockage est bien conduit). |
| Karité | 0,08 | 0,05 | Amandes bouillies puis séchées : perte d'eau importante et tri des amandes défectueuses. |

Interprétation : pour l'anacarde, un écart entre 0 % et 10 % est normal ; au-delà de 10 % (pertes excessives, détournement possible) ou en dessous de 0 % (ajout de produit d'origine inconnue), une anomalie est levée.

## Seuils de grade initiaux (formule 8)

| Filière | Grade A | Grade B |
|---|---|---|
| Anacarde | calibre (KOR) ≥ 48 lbs, humidité ≤ 8 %, défauts ≤ 5 % | KOR ≥ 44, humidité ≤ 10 %, défauts ≤ 10 % |
| Ananas | poids ≥ 1,5 kg, Brix ≥ 13, défauts ≤ 5 % | poids ≥ 1,0 kg, Brix ≥ 12, défauts ≤ 10 % |
| Soja | humidité ≤ 13 %, défauts ≤ 2 % | humidité ≤ 14 %, défauts ≤ 5 % |
| Karité | humidité ≤ 7 %, défauts ≤ 5 %, matière grasse ≥ 45 % | humidité ≤ 10 %, défauts ≤ 10 %, matière grasse ≥ 40 % |

Valeurs indicatives inspirées des pratiques commerciales courantes (KOR pour l'anacarde, Brix pour l'ananas), à confirmer avec les acheteurs et les normes visées.

## Application des formules dans la chaîne (P1)

### Bilan matière d'un lot (formule 3)
- **Σ entrées** = quantité initiale du lot (somme des quantités prélevées sur les parcelles, ou somme des parents pour un lot issu d'une fusion, ou part reçue pour un lot issu d'une division).
- **Σ sorties** = quantité courante (dernière pesée) + quantités transmises aux lots enfants (fusion, division).
- Les pesées sont saisies à chaque étape (`quantite_entree_kg`, `quantite_sortie_kg`) ; le détail des pertes par étape est affiché.
- **Quand une alerte est levée** : un écart négatif (plus de sorties que d'entrées) est signalé **immédiatement**. La comparaison à la perte normale `|écart − p_f| > τ` est faite **à l'export** (fin de chaîne) : en cours de chaîne, la perte normale n'est pas encore atteinte et chaque lot frais serait signalé à tort. Le bilan reste consultable à tout moment (`GET /lots/{id}/bilan-matiere`).

### Distance à l'itinéraire (formule 2)
Alerte de déviation quand un point GPS est à plus de **D = 5 km** (paramètre `deviation_itineraire_km`) de l'itinéraire prévu. Une seule alerte ouverte par transport, mise à jour avec la distance maximale atteinte.

### Superficie des parcelles
Valeur de référence calculée par PostGIS sur l'ellipsoïde WGS84 : `ST_Area(geom::geography) / 10 000` (ha). L'aperçu hors ligne (navigateur) utilise une projection équivalente locale `x = R·λ·cos φ_moyen, y = R·φ` et la formule du lacet, précise à mieux que 1 % pour des parcelles agricoles (testé sur un carré de 0,001° à Savalou : référence 1,2195 ha).

### Chevauchement de parcelles
`part = ST_Area(ST_Intersection(existante, nouvelle)) / ST_Area(nouvelle)` (sur l'ellipsoïde) ; refus si `part > 5 %` (paramètre `chevauchement_max`) avec une parcelle d'un **autre** producteur.

### Composante environnementale s_env (formule 6) à partir des pratiques durables
`s_env = clamp( min(1, nb de pratiques durables distinctes / 3) − 0,1 × nb de traitements chimiques , 0, 1 )`.
Pratiques reconnues : compost, agroforesterie, rotation, paillage, lutte biologique, zéro brûlis, haie vive, économie d'eau. Convention simple et explicable, à calibrer en P4 (déforestation, carbone).

### Délais maximaux par étape (A5.7)
Durée d'une étape = temps entre l'événement de cette étape et l'événement de l'étape suivante. Valeurs initiales (heures), modifiables par filière :

| Étape | Anacarde, soja, karité | Ananas (produit frais) |
|---|---|---|
| Récolte → étape suivante | 72 | 24 |
| Collecte | 72 | 24 |
| Séchage | 240 | — |
| Stockage | 2 160 (90 jours) | 72 |
| Transformation | 168 | 48 |
| Conditionnement | 72 | 24 |
| Transport | 48 | 24 |
| Douane | 120 | 48 |

### Chaîne du froid (ananas)
Alerte si la température dépasse **12 °C pendant plus de 30 min** (paramètre `chaine_froid`) : une période commence à la première mesure au-dessus du seuil et se termine à la première mesure revenue sous le seuil.

### Péremption et rappels
- Date de péremption = date de création du lot + durée de conservation de la filière (anacarde 365 j, ananas 14 j, soja 365 j, karité 270 j) ; alerte à J-7.
- Rappel pesticide : la veille (J-1) de la date de récolte autorisée = date du traitement + délai avant récolte du produit.

## Blockchain (P2)

### Ancrage de H_n (formule 1, SPEC §5.2)
`LotRegistry.ancrer(lotId, H_n, racine, n, livraison)` avec `lotId = keccak256(code du lot)` : le code lui-même n'est pas écrit sur la chaîne. Ancrage automatique aux événements clés (récolte, collecte, transfert, transformation, livraison, export, fusion, division, rappel) et à la demande. Horodatage de référence : `block.timestamp` du bloc.

### Arbre de Merkle des événements (preuve sélective, A6.8)
- feuille_i = SHA-256(JSON_canonique(événement_i)) (même JSON canonique RFC 8785 que le chaînage) ;
- parent = SHA-256(gauche ‖ droite) sur les 32 octets bruts ; un niveau impair duplique son dernier élément ;
- la racine des événements 1..n est ancrée avec H_n.
Une preuve = le contenu d'UN événement + la liste des hash frères (avec leur position) : elle prouve que l'événement appartient à l'historique ancré sans révéler les autres. Valeurs de test vérifiées avec `sha256sum` (`backend/tests/unit/test_merkle.py`).

### Vérification publique
1. Le contenu de chaque événement est **reconstruit à partir des colonnes de la base** (pas de la copie stockée) ; H_0 → H_n est recalculé.
2. Pour chaque ancrage on-chain (séquence k), on compare H_k et la racine de Merkle des événements 1..k recalculés.
Statuts : `verifie` (tout ancré et conforme), `partiel` (dernières étapes pas encore ancrées), `non_ancre`, `non_conforme` (toute différence), `indisponible` (nœud injoignable : contrôle local seul).

### Fichiers et DID
Empreinte SHA-256 du contenu du fichier (`ancrerFichier`) ; document DID : `ancrerDid(SHA-256(did), SHA-256(JSON_canonique(document)))`.

---

## Intelligence artificielle (P3)

### Rendement (formule 4) appliqué aux récoltes
y = quantité récoltée (t) / superficie PostGIS (ha). μ et σ (écart-type d'échantillon) sont calculés sur l'**historique** des
campagnes précédentes (`culture_historique`) de la filière et du département, au moins 10 observations, sinon au niveau
national. Utiliser l'historique et non la campagne courante évite qu'une fraude massive gonfle σ et se masque elle-même.

### Score d'une anomalie et score de risque (A7.c5, `formules/risque.py`)
- Score d'une anomalie : s = min(1, |mesure| / (2 × seuil)) : 0,5 au seuil exact, 1 à deux fois le seuil.
  Mesures : |z| (seuil 3) ; |écart − p_f| (seuil τ, au moins 0,6 si écart négatif) ; distance max au trajet (seuil D) ;
  durée d'étape (seuil délai max). Doublons : s = 0,5·similarité du nom + 0,3·[même téléphone] + 0,2·[parcelles < 100 m].
- Risque d'un lot ou d'un acteur : **R = 1 − Π (1 − s_k)** sur ses anomalies ouvertes ou confirmées (les rejetées ne
  comptent plus). Exemple : s = 0,6, 0,5, 0,2 → R = 1 − 0,4 × 0,5 × 0,8 = 0,84.
- Isolation Forest (200 arbres) sur [écart de bilan, déviation max, nb d'alertes, rendement / médiane de la filière] :
  indice d'atypicité normalisé dans [0, 1], affiché à côté de R mais sans créer d'anomalie à lui seul.

### Doublons
- Producteurs : noms normalisés (minuscules, sans accents, mots triés, « Exploitation » retiré), similarité
  `difflib` ≥ 0,85 **et** (même téléphone **ou** parcelles à moins de 100 m, distance PostGIS sur l'ellipsoïde).
- Lots : mêmes parcelles d'origine, quantités à 1 % près, déclarés (premier événement) à moins de 48 h d'écart.

### NDVI : stress hydrique et déforestation (A7.b, `formules/ndvi.py`)
- Baisse relative = (NDVI_avant − NDVI_après) / NDVI_avant ; **stress hydrique** si baisse > 20 % en 30 jours.
- **Statut EUDR** (date butoir 31/12/2020) : NDVI moyen de saison sèche (décembre-janvier) 2020-2021 comparé à la
  dernière saison sèche. Forêt en 2020 si NDVI ≥ 0,60 ; « non_conforme » si couvert actuel < 0,40 ; « a_verifier » si
  baisse > 20 % sans passer sous 0,40 ; « conforme » sinon. Seuils indicatifs, à calibrer sur imagerie réelle.
- Réflectances SIMULÉES : rouge tiré dans [0,04 ; 0,08], NIR = rouge × (1 + NDVI_cible) / (1 − NDVI_cible), si bien
  que la formule NDVI réelle redonne la cible (test unitaire).

### Termes du score de conformité (formule 6, `ia/scores.py`)
- s_doc = 0,6 × [pièce d'identité vérifiée] + 0,4 × part des parcelles au statut foncier renseigné ;
- s_trac = part des récoltes rattachées à au moins un lot ;
- s_qual = moyenne des scores qualité des lots (A = 1 ; B = 0,6 ; C = 0,2) ;
- s_env = moyenne par parcelle de s_env (pratiques durables), mis à 0 pour une parcelle non conforme EUDR ;
- s_livr = transferts effectifs / transferts proposés.
Sans donnée, le terme vaut 0,5 et l'écran affiche « non mesuré ».

### Crédit (formule 7) [DÉMO]
x_j standardisées : x_j = (valeur − moyenne) / écart-type (moyennes et écarts-types du jeu d'entraînement, dans
`ia/modeles/credit.json`). Contribution affichée de chaque variable : β_j · x_j (positive = favorable).

### Grade par l'image (formule 8)
- défauts (%) = 100 × Σ P(classe) × poids du défaut (amande noircie ou brisée : 1 ; roussie : 0,5) ;
- KOR estimé [DÉMO] = Σ P(c) × KOR indicatif(c) / Σ P(c) sur les classes d'amandes (240 : 52 ; White : 48 ; SW : 46 ;
  Split : 44 ; Black : 40 lbs/80 kg ; hypothèse de démonstration, non étalonnée) ; si la noix brute domine, pas d'estimation ;
- humidité [DÉMO] : régression linéaire (moindres carrés) sur 20 couples simulés (lecture capteur, humidité) ;
- une mesure saisie remplace toujours l'estimation ; un critère manquant interdit les grades A et B.

### Prévisions (A7.d)
- MAE = moyenne |y − ŷ| ; MAPE = 100 × moyenne |y − ŷ| / |y|, mesurées sur les 12 derniers mois (prix) ou les
  3 dernières campagnes (rendement), jamais vus à l'entraînement.
- Mois de vente conseillé = argmax des prix prévus (en cas d'égalité, le plus proche).

### Chatbot (A7.e1)
TF-IDF : tf = 1 + ln(f), idf = ln((1 + N) / (1 + df)) + 1, vecteurs normalisés, similarité cosinus. Termes = mots et
trigrammes de caractères (robustes aux fautes et aux accents). Seuil de réponse 0,35, sinon « je ne sais pas ».
