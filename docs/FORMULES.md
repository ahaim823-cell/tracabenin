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
