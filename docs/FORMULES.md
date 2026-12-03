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
| 9. Carbone | `carbone.py` | Facteurs d'émission et sources : section « Conformité et environnement (P4) » ci-dessous. |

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

## Conformité et environnement (P4)

### Empreinte carbone d'un lot (formule 9, `formules/carbone.py`, `conformite/carbone.py`)
Périmètre : **du champ au port de Cotonou (FOB)** ; le fret maritime n'est pas compté.
E = E_intrants + E_transport + E_transformation, chaque poste étant quantité × facteur.

| Poste | Facteur | Source |
|---|---|---|
| Azote apporté (N2O direct au champ) | 0,01 × 44/28 × 273 = **4,29 kg CO2e / kg N** | GIEC 2019, vol. 4, chap. 11, tableau 11.1 (EF1 = 0,01) ; PRG100 du N2O = 273 (GIEC AR6, 2021) |
| Urée (hydrolyse) | 0,20 × 44/12 = **0,733 kg CO2 / kg d'urée** (en plus de l'azote) | GIEC 2006, vol. 4, chap. 11, éq. 11.13 |
| Teneur en azote | urée 46 %, NPK 15-15-15 15 %, sulfate d'ammonium 21 %, CAN 27 % ; engrais non reconnu : 15 % | composition des engrais |
| Engrais organique (compost, fumier) | 0 | simplification (émissions non comptées) |
| Herbicide / insecticide / fongicide (fabrication) | 6,3 / 5,1 / 3,9 kg C par kg m.a. × 44/12 = **23,1 / 18,7 / 14,3 kg CO2e / kg** | Lal R. (2004), *Carbon emission from farm operations*, Environment International 30, 981-990 |
| Pesticide de type non précisé | valeur des insecticides (18,7) | proche de la moyenne des trois |
| Camion (transport routier) | **0,107 kg CO2e / t·km** | facteurs GES du gouvernement britannique (DESNZ/DEFRA 2023), poids lourd diesel, chargement moyen, valeur arrondie |
| Gazole (transformation) | 74 100 kg CO2/TJ × 36 MJ/L = **2,67 kg CO2 / L** | GIEC 2006, vol. 2, tableau 2.2 |
| Électricité | **0,55 kg CO2e / kWh** — **HYPOTHÈSE** | ordre de grandeur d'un réseau thermique ; à remplacer par le facteur officiel du réseau béninois |
| Bois de chauffe | 0 | CO2 biogénique (convention GIEC) ; CH4 et N2O négligés |

Règles d'imputation :
- **Intrants** : apports sur les parcelles d'origine pendant les 12 mois précédant la création du lot, multipliés
  par la part de la récolte de la parcelle entrée dans le lot (`quantité du lot / récolte totale de la parcelle`).
  Dose par hectare × superficie ; **1 L de produit commercial est compté comme 1 kg de matière active (majorant)**.
- **Transport** : transports du lot et de ses lots parents directs (masse = quantité transférée) ; distance = trace
  GPS (somme des distances haversine) si elle existe, sinon longueur de l'itinéraire prévu.
- **Transformation** : énergie déclarée dans les événements (`electricite_kwh`, `diesel_l`, `bois_kg`). Rien de
  déclaré (ex. séchage solaire) → 0, signalé à l'écran.
- Exemple vérifié à la main (test unitaire) : Savalou → Cotonou ≈ 200 km, 2,4 t → 200 × 2,4 × 0,107 = 51,36 kg CO2e.

### Référentiel de conformité (A8.1, `conformite/referentiel.py`) — SIMPLIFICATION
Sept normes, chacune réduite à des exigences vérifiables par la plateforme, par filière × marché (UE, USA, Asie) :

| Norme | Champ retenu | Obligatoire |
|---|---|---|
| EUDR (UE 2023/1115) | **soja seulement** (anacarde, ananas et karité ne sont pas dans le champ du règlement) | UE |
| Exigences sanitaires UE (CE 178/2002, CE 396/2005, UE 2023/915) | toutes ; aflatoxines pour anacarde et soja, chaîne du froid pour l'ananas | UE |
| HACCP | toutes | USA (contrôles préventifs FSMA) ; volontaire ailleurs |
| Bio, Fairtrade, ISO 22000 | toutes | volontaire |
| GLOBALG.A.P. | ananas | volontaire |

Un lot est **conforme pour un marché** si toutes les exigences des normes obligatoires sont remplies. Les documents
d'export attendus (UE : 4 ; USA : 3 ; Asie : 2) sont listés à part : ils se génèrent à la demande. Un certificat ne
compte que s'il est **émis et non expiré** et porté par le lot, un de ses lots sources ou une organisation de sa
chaîne (producteurs d'origine, acteurs des événements, détenteur, propriétaire).

### Limites des analyses de laboratoire (A8.3)
Conforme si résultat ≤ limite (borne incluse).
- Aflatoxines totales ≤ **4,0 µg/kg** (règlement (UE) 2023/915, fruits à coque et graines oléagineuses destinés à la
  consommation directe).
- Résidus de pesticides ≤ **0,01 mg/kg** (LMR par défaut, règlement (CE) 396/2005, art. 18), appliquée à la somme des
  résidus détectés : approche prudente.
- Humidité (usage commercial, pas de limite réglementaire UE) : anacarde 10 %, soja 13 %, karité 8 %.
- Dépassement → non-conformité automatique **majeure** (≤ 2 × la limite, échéance 30 j) ou **critique** (> 2 ×,
  échéance 7 j) ; mineure : 60 j.

### Certificats : expiration et rappel (A8.4, `conformite/regles.py`)
- Date d'expiration = veille du même jour `durée` mois plus tard (15/03/2026 + 12 mois → 14/03/2027) ; si ce jour
  n'existe pas (31/01 + 1 mois), dernier jour du mois (28/02).
- État : `expiree` si aujourd'hui > expiration ; `a_renouveler` si l'expiration est dans 30 jours ou moins (rappel
  unique : alerte + notification + SMS simulé) ; sinon `valide`. Le certificat est valable le jour même de son
  expiration.
- Workflow (A8.6) : demandee → inspection → validee → emise ; inspection → refusee ; emise ⇄ suspendue ;
  emise → expiree (automatique). Toute autre transition est refusée (409).

### Rappel (A8.9, SPEC §5.13, `conformite/regles.py`)
1. Sources = lot en cause + ses ascendants (récursif) + lots créés sur les **mêmes parcelles d'origine** dans une
   fenêtre de ± 120 jours (paramètre `rappel_fenetre_jours` : même campagne).
2. Lots concernés = sources + tous leurs descendants (récursif).
Parcours en largeur sur le graphe chargé en 3 requêtes : O(lots + liens). Mesure : < 0,3 s pour 1 000 lots liés sur
la machine de développement. Chaque lot encore actif reçoit un événement `rappel` chaîné et ancré ; chaque
détenteur et propriétaire est notifié (application + SMS simulé).

### Page de scan : contrefaçon, part du producteur, avis (A9.5-A9.7)
- **Scan suspect** si : lot rappelé ; plus de N scans par heure (N = 50, `qr_scans_max_heure`) ; pays incohérent
  (lot non exporté scanné hors du Bénin, ou lot exporté scanné ailleurs qu'au Bénin et dans le pays de destination).
  Le pays vient d'un en-tête du serveur frontal (`X-Pays-Client` ou `CF-IPCountry`) : sans en-tête, pas de conclusion.
- **Part du producteur** = prix payé au producteur / prix export (FOB), lus dans les événements
  (`prix_producteur_fcfa_kg`, `prix_fob_fcfa_kg`) ; non affichée si l'un manque.
- **Avis** : 1 à 5 étoiles, un par appareil, par lot et par jour (empreinte d'un identifiant anonyme d'appareil).

### Agroforesterie et biodiversité (A13.2, A13.5, `conformite/environnement.py`)
- Anacarde : verger ≥ 60 arbres/ha (plantation classique 10 m × 10 m = 100/ha) ; > 156/ha (8 m × 8 m) = trop dense ;
  < 60/ha = clairsemé.
- Karité : parc agroforestier 5 à 60 arbres/ha ; < 5 = dégradé ; > 60 = dense.
- Ananas, soja : ≥ 10 arbres/ha = association agroforestière.
- Eau = volumes d'irrigation saisis sur 12 mois (m³ et m³/ha) ; intrants chimiques = traitements et kg/ha.

### Preuve « zéro déforestation » (A13.3)
Statut EUDR de chaque parcelle d'origine (formule 5, section P3) inclus dans le passeport numérique ; imagerie SIMULÉE.

## Valeur économique (P5, `economie/regles.py`)

### Enchères (A10.5)
Gagnant = offre de montant (FCFA/kg) le plus élevé ; à égalité, la plus ancienne. Pas de gagnant si la meilleure
offre est sous le prix de réserve (borne incluse : une offre égale à la réserve gagne). Une nouvelle offre doit
atteindre le prix de départ, puis dépasser la meilleure offre d'au moins 5 FCFA/kg (`enchere_pas_fcfa_kg`).
À la clôture (après la date de fin), un contrat est proposé au gagnant, signé par le vendeur.

### Mise en relation (A10.3)
Filière différente → 0. Sinon moyenne de cinq critères dans [0, 1] :
- quantité = min(1, q_offre / q_demande) ;
- prix = 1 si p_offre ≤ p_demande, sinon max(0, 1 − 5 × (p_offre − p_demande) / p_demande) ;
- grade = 1 si le grade offert atteint le grade minimal demandé (ou aucune exigence), sinon 0 ;
- certifications = part des certifications demandées détenues (1 si aucune) ;
- région = 1 si même département, 0,5 sinon.
Exemple vérifié à la main (test unitaire) : prix 420 contre 400, certifications 1/2, autres critères 1 → 0,85.

### Crédit (A11.3, A11.6)
Mensualité constante M = P · r / (1 − (1 + r)^(−n)), r = taux annuel / 12 (si r = 0 : M = P / n).
Intérêts d'une échéance = capital restant × r (arrondis au franc) ; capital = M − intérêts ; la dernière échéance
solde exactement le capital restant. Exemple : 1 200 000 FCFA à 12 % sur 12 mois → M = 106 618,55 FCFA, première
échéance 12 000 d'intérêts + 94 619 de capital. Un remboursement est imputé de l'échéance la plus ancienne à la
plus récente. Financement sur contrat (A11.4) : au plus **70 %** du montant d'un contrat de vente signé.

### Assurance indicielle (A11.5) [SIMULÉ météo]
Indice = pluie cumulée sur la période (somme des pluies quotidiennes du module météo SIMULÉ, bornes incluses).
Indemnité versée automatiquement à l'évaluation de la police échue si l'indice est **strictement** inférieur au
seuil. Prime = 8 % de l'indemnité (hypothèse de démonstration). Le seuil de la police du seed est fixé au-dessus de
la pluie simulée de juillet pour montrer un déclenchement : c'est un choix de démonstration.

### Paiements [SIMULÉ] (A10.7)
Statuts : en_attente → succes | echec. Notification de l'opérateur signée : `X-Signature = HMAC-SHA256(secret, corps)`
(secret `PAIEMENT_WEBHOOK_SECRET` du fichier .env) ; signature fausse → 401 ; notification rejouée → sans effet.

### Séquestre (A10.6)
Monnaie de test du réseau local : **1 FCFA = 1 gwei** (10⁹ wei). Identifiant du contrat sur la chaîne =
keccak256(numéro du contrat), du lot = keccak256(code). Le contrat Sequestre ne libère les fonds que si le registre
marque le lot livré, c'est-à-dire si un validateur du consortium a validé l'ancrage d'un événement « livraison ».
Limite : la marque « livré » est portée par le lot ; un lot déjà livré une fois ne peut donc plus servir de
condition (la plateforme refuse alors le séquestre et propose le paiement direct).

### Simulateur de valeur captée (A19.2)
Sans traçabilité : q × p × (1 − i_sans). Avec : q × [p × (1 + prime qualité + prime certification) × (1 − i_avec) −
coût de la traçabilité par kg]. Hypothèses par défaut (modifiables et affichées) : prime qualité 8 %, prime de
certification 5 %, intermédiaires 25 % sans / 10 % avec vente directe, coût 5 FCFA/kg ; prix de base saisi ou dernier
prix de référence [DÉMO]. Exemple : 1 000 kg à 400 FCFA/kg → 300 000 contre 401 800 FCFA (+33,9 %).

## Pilotage (P6, `formules/kpi.py`, `formules/gamification.py`, `pilotage/`)

### KPI (A12.6) — chacun testé sur un jeu calculé à la main (`tests/unit/test_pilotage.py`)
Chaque indicateur vaut « — » (None) quand il n'y a rien à mesurer, jamais un 0 % trompeur.
- **Taux de conformité** = lots conformes / lots évalués. Un lot est évalué s'il a au moins une analyse de laboratoire
  ou une non-conformité ; il est conforme si toutes ses analyses respectent les limites et qu'il n'a aucune
  non-conformité majeure ou critique. Exemple : 3 conformes sur 5 évalués → 0,6.
- **Taux de rejet** = transferts refusés par le destinataire / transferts conclus (effectifs + refusés) ; les
  transferts en attente sont ignorés. Exemple : 3 effectifs, 1 refusé, 2 en attente → 1/4 = 0,25.
- **Temps moyen de transit** = moyenne de (arrivée − départ) en heures sur les transports livrés. Exemple : 10 h,
  20 h, 6 h 30 → 36,5 / 3 = 12,17 h. Une arrivée antérieure au départ est refusée (erreur de saisie).
- **Part de valeur captée par le producteur** = Σ qᵢ·pᵢ / Σ qᵢ·Fᵢ (q : kg du lot, p : prix payé au producteur,
  F : valeur FOB, en FCFA/kg) : la part de A9.5 agrégée en pondérant par les volumes. Exemple : (1 000 kg, 400/750) et
  (3 000 kg, 500/800) → 1 900 000 / 3 150 000 = 0,6032 (la moyenne simple des parts donnerait 0,5792). Seuls les lots
  dont la chaîne porte les deux prix sont comptés ; dans le seed, c'est le lot vedette (prix FICTIFS).
- **Variation inter-saisons** (A12.8) = (actuel − précédent) / précédent ; saison = année de récolte (une campagne par
  an pour les quatre filières, simplification) ; région = département ; rendement = Σ récoltes / Σ superficie des
  parcelles récoltées (chaque parcelle comptée une fois par groupe).

### Carte thermique (A12.5)
Production d'une commune = Σ des récoltes de ses parcelles ; position = moyenne des centroïdes PostGIS des parcelles ;
intensité = production / production de la première commune (dans [0, 1]) : couleur et rayon du cercle (√intensité).

### Règles d'alerte (A14.2, `pilotage/alertes_metier.py`)
| Type | Règle | Destinataires |
|---|---|---|
| Météo [données SIMULÉES] | forte pluie > 50 mm/j, chaleur > 38 °C ou sécheresse (règles de P3) prévues dans la commune ; une alerte par type et par jour d'échéance | organisations ayant une exploitation dans la commune |
| Prix | baisse du prix bord-champ de la filière d'un mois sur l'autre strictement supérieure à 10 % : (précédent − actuel) / précédent > 0,10 | producteurs ayant une parcelle de la filière |
| Non-conformité | non-conformité non close après son échéance | organisation concernée |
| Retard de transport | transport en cours depuis plus longtemps que le délai maximal « transport » de la filière | transporteur et propriétaire du lot |
| Certificat expirant | J-30 et expiration (règle de P4) | titulaire |
Chaque alerte n'est créée qu'une fois (clé de déduplication) et notifiée une fois ; gravité haute → SMS SIMULÉ en plus.

### Badges et niveaux (A19.5)
| Badge | Condition | Points |
|---|---|---|
| Premier lot tracé | ≥ 1 lot | 10 |
| Traçabilité complète | ≥ 5 lots dont la chaîne est ancrée | 40 |
| Producteur formé | ≥ 1 attestation | 30 |
| Expert formé | ≥ 4 attestations | 60 |
| Zéro déforestation | ≥ 1 parcelle et toutes conformes EUDR | 50 |
| Qualité A | ≥ 3 lots de grade A | 40 |
| Producteur conforme | score C ≥ 0,8 | 80 |
| Partenaire fiable | ≥ 3 contrats payés | 50 |
Niveau selon le total de points (360 au maximum) : débutant < 50 ≤ bronze < 150 ≤ argent < 300 ≤ or.
Exemple : premier lot + traçabilité + formé + zéro déforestation + conforme = 210 points → argent (90 points avant or).

### Label « Made in Bénin certifié » (A19.6)
Label = C ≥ 0,8 ET chaîne vérifiée (vérificateur de P2 au statut « vérifié »). Pour un lot issu de plusieurs
producteurs (fusion), on retient le plus petit C : le label vaut pour tout le lot ou pas du tout.

### Formation (A15.3)
Score du quiz = bonnes réponses / nombre de questions (réponse manquante = fausse) ; réussi si score ≥ 0,7, soit au
moins 4 bonnes réponses sur 5. Une seule attestation par module et par personne.

### Web Push (A14.1)
Chiffrement RFC 8291 (aes128gcm) : ECDH P-256 entre une clé éphémère du serveur et la clé du navigateur, HKDF-SHA-256
avec le secret d'authentification, AES-128-GCM, un seul enregistrement de 4 096 octets ; authentification VAPID
(RFC 8292, JWT ES256 valable 12 h). Implémentation vérifiée sur le vecteur de test de l'annexe A de la RFC 8291.

## Finition (P7)

### Récapitulatif des seuils et de leur justification
Tous sont des **paramètres** (console d'administration) : valeurs de démonstration à calibrer sur données réelles.

| Seuil | Valeur | Justification |
|---|---|---|
| Anomalie de rendement \|z\| | 3 | Règle des 3 σ : sous hypothèse normale, 0,27 % des déclarations honnêtes dépassent ce seuil (≈ 1 faux positif pour 370 récoltes) ; une récolte × 5 donne z ≫ 3. |
| Bilan matière p_f, τ | par filière | voir le tableau des valeurs initiales (pertes post-récolte typiques par filière). |
| Déviation d'itinéraire D | 5 km | Supérieur à l'imprécision GPS (≈ 10-30 m) et aux contournements locaux (piste, marché) ; un détour de 15 km est un écart réel. |
| Chevauchement de parcelles | 5 % | Tolère l'imprécision d'un relevé GPS de téléphone (± 5-10 m sur le contour d'une parcelle de 1 ha ≈ 2-4 %). |
| Chaîne du froid (ananas) | 12 °C pendant 30 min | Ananas frais : conservation recommandée vers 7-12 °C ; une courte excursion (porte ouverte) est tolérée. |
| Doublon de producteur | similarité ≥ 0,85 et (téléphone ou < 100 m) | Les variantes d'écriture (ordre, casse, lettre doublée) dépassent 0,85 ; la 2ᵉ condition évite d'accuser deux homonymes. |
| Doublon de lot | quantité ± 1 %, < 48 h | Deux lots honnêtes d'une même parcelle sont livrés à des jours d'écart et avec des quantités différentes. |
| Label « Made in Bénin certifié » | C ≥ 0,8 | Score « bon » sur toutes les composantes (documents, traçabilité, qualité, environnement, livraisons). |

### Synchronisation hors ligne : idempotence (A3.6)
Pour une clé k : la 1ʳᵉ requête (utilisateur u, chemin c, corps b) est exécutée ; la réponse r est mémorisée si
2xx. Toute requête ultérieure (k, u, c, b) renvoie r sans effet ; (k, u', …) ou (k, u, c', …) → 409 ;
(k, u, c, b') avec SHA-256(b') ≠ SHA-256(b) → 422. Un échec n'est pas mémorisé (la clé est libérée).
Conséquence : rejouer n fois la file produit exactement les mêmes objets qu'un seul envoi (testé).

### Quantité dictée (A3.7, `lib/nombresVocaux.ts`)
Chiffres : espaces de milliers et virgule décimale (« 1 250,5 » → 1250,5). Lettres : cumul des unités et dizaines,
« cent » multiplie le groupe courant (deux cent = 200), « mille » multiplie et clôt le groupe (trois mille deux
cents = 3 200), « quatre-vingt » = 80, « et » ignoré ; « tonne(s) » × 1 000. Testé dans `src/tests/p7.test.tsx`.

### Jumeau numérique (A19.8)
Progression d'un transport : `ST_LineLocatePoint(itinéraire prévu, dernière position GPS)` ∈ [0, 1]. Animation :
position estimée au temps t = point de l'itinéraire à la fraction min(progression + 0,0015 · t, 0,99)
(interpolation linéaire par segment) — **SIMULÉE**, affichée distinctement de la dernière position GPS réelle.
Flux : Σ kg des lots par (commune d'origine des parcelles → magasin ou étape courante).

### Seed final (SPEC §7)
Campagne 2025 : une récolte par parcelle (rendements de la filière), 1 lot (50 %) ou 2 lots (≈ 60 % / 38 % de
98 % de la récolte, livrés à 5-15 jours d'écart). Transports en cours : lots stockés dont l'attente depuis le
stockage reste < 50 % du délai maximal de la filière (sinon l'alerte de délai serait légitime).
Résultat (base de démonstration) : 1 003 lots, 34 fraudes injectées détectées sur 34, 0 faux positif.
