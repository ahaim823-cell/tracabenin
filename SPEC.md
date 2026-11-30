# SPEC : TraçaBénin

Spécification fonctionnelle et technique. Référence pour toutes les phases (PLAN.md).
Convention : **[SIMULÉ]** = intégration externe remplacée par un simulateur ; **[DÉMO]** = modèle entraîné sur données simulées ; **[OPTION]** = livré en version minimale, désactivable.

---

## 1. Architecture

```
┌─────────────────┐   HTTPS/JSON   ┌──────────────────────┐    web3.py    ┌──────────────────┐
│ Front React PWA │ ─────────────► │ Backend FastAPI      │ ────────────► │ Hardhat (local)  │
│ (Vite, TS,      │                │  ├ api/  (routes)    │               │ Contrats :       │
│  Tailwind,      │ ◄───────────── │  ├ services/ (métier)│               │  LotRegistry     │
│  Leaflet,       │                │  ├ formules/ (purs)  │               │  CertificatNFT   │
│  IndexedDB)     │                │  ├ ia/ (modèles)     │               │  Sequestre       │
└─────────────────┘                │  ├ simulateurs/      │               │  Gouvernance     │
        ▲                          │  └ workers (tâches)  │               └──────────────────┘
        │ scan QR (public)         └─────────┬────────────┘
   Consommateur / douanier                   │ SQLAlchemy + Alembic
                                   ┌─────────▼────────────┐   ┌───────────────────────┐
                                   │ PostgreSQL + PostGIS │   │ Stockage fichiers     │
                                   └──────────────────────┘   │ (volume local, hash   │
                                                              │  SHA-256 ancré)       │
                                                              └───────────────────────┘
```

Services docker-compose : `db` (postgis/postgis:16), `hardhat` (nœud + déploiement auto des contrats), `backend` (uvicorn, migrations + seed au démarrage si `SEED_ON_START=true`), `frontend` (Vite build servi par nginx, ou `vite dev` en mode dev).

Principes :
- Les **formules** (docs/FORMULES.md) vivent dans `backend/app/formules/`, fonctions pures sans dépendance à la base, testées par des valeurs calculées à la main.
- Toute intégration externe passe par une interface `Fournisseur` avec une implémentation `Simulee` (sélectionnée par variables `*_MODE` du `.env`). L'interface admin affiche la liste des modules simulés.
- Données lourdes hors chaîne ; seule l'empreinte `H_n` (chaînage) est ancrée.

---

## 2. Rôles et permissions

### 2.1 Types d'acteurs (organisation ou personne)
`producteur`, `cooperative`, `transformateur`, `transporteur`, `exportateur`, `laboratoire`, `certificateur`, `acheteur`, `banque` (inclut micro-finance, assureur), `institution` (ministère, ANSSA, douanes).

### 2.2 Rôles applicatifs (portés par un utilisateur, cumulables)
| Rôle | Description |
|---|---|
| `producteur` | gère ses parcelles, sa production, ses lots |
| `agent_terrain` | saisit au nom des producteurs de sa coopérative (mode assisté, trace `saisi_par`) |
| `gestionnaire_org` | gère une organisation (coopérative, transformateur, exportateur…) et ses membres |
| `validateur` | valide des événements, pesées, inspections (coopérative, laboratoire, certificateur) |
| `auditeur` | lecture seule étendue + journal d'audit (institution) |
| `financeur` | consulte les scores partagés avec consentement, gère crédits/assurances |
| `acheteur` | place de marché, commandes |
| `admin` | console d'administration complète |
| *(public)* | scan QR, vérificateur, passeport produit, sans compte |

### 2.3 Matrice (extrait normatif ; L = lecture, E = écriture, V = validation, — = interdit)
| Ressource | producteur | agent_terrain | gestionnaire_org | validateur | auditeur | financeur | acheteur | admin | public |
|---|---|---|---|---|---|---|---|---|---|
| Ses parcelles / production | L E | L E (membres) | L (membres) | L | L | — | — | L E | — |
| Lots | L E (siens) | L E (membres) | L E (org) | L V | L | L (si consentement) | L (publiés) | L E | passeport |
| Événements chaîne | E (siens) | E | E | V | L | — | — | L | résumé |
| Prix / transactions | L (siens) | — | L (org) | — | L agrégé | L (consentement) | L (siens) | L | — |
| Scores crédit | L (sien) | — | — | — | — | L (consentement) | — | L | — |
| Certifications | L | L | L E (demande) | V (certificateur) | L | — | L | L E | L (validité) |
| Journal d'audit | L (sien) | — | L (org) | L | L | — | — | L | — |

Règle générale : **filtrage par organisation** au niveau du service (pas seulement de l'UI) — un acteur ne voit que les objets liés à lui, à son organisation, ou ce qui a été explicitement partagé (consentement).

---

## 3. Entités et schéma de base de données

Clés primaires UUID ; colonnes communes `cree_le`, `modifie_le`, `cree_par`. Géométries PostGIS en SRID 4326.

### 3.1 Identités
| Table | Colonnes principales |
|---|---|
| `organisation` | id, type_acteur, nom, commune, departement, telephone, did, kyc_statut (`en_attente`/`verifie`/`rejete`), profil_public (jsonb : histoire, pratiques), parent_id (groupement → coopérative) |
| `utilisateur` | id, telephone (unique), nom, langue (`fr`/`en`/`fon`/`yo`), mot_de_passe_hash (optionnel), biometrie_active (bool), organisation_id, actif |
| `role_utilisateur` | utilisateur_id, role, organisation_id |
| `otp` | telephone, code_hash, expire_le, tentatives |
| `session` | id, utilisateur_id, refresh_hash, expire_le, revoquee |
| `kyc_document` | organisation_id, type (`piece_identite`/`attestation_coop`/`telephone`), fichier_id, statut, verifie_par |
| `adhesion` | producteur_org_id, cooperative_id, date_debut, date_fin |
| `did_document` | did (`did:tracabenin:<hash>`), organisation_id, cle_publique, document (jsonb), hash_ancre |

### 3.2 Filières et paramétrage
| Table | Colonnes |
|---|---|
| `filiere` | code (`anacarde`/`ananas`/`soja`/`karite` + extensible), nom_i18n (jsonb), perte_normale_pf, seuil_tau, etapes (jsonb ordonné), champs_specifiques (jsonb schema), seuils_grade (jsonb), duree_conservation_jours |
| `parametre` | cle, valeur (jsonb), description — ex. D_deviation_km, facteurs d'émission |

### 3.3 Exploitations et production
| Table | Colonnes |
|---|---|
| `exploitation` | id, organisation_id (producteur), nom, superficie_ha, historique (jsonb) |
| `parcelle` | id, exploitation_id, filiere, varietes (text[]), geom (POLYGON), superficie_ha (calculée PostGIS), commune, statut_foncier (optionnel), mode (`conventionnel`/`conversion_bio`/`bio`), date_conversion |
| `photo` | id, objet_type, objet_id, fichier_id, lat, lon, prise_le |
| `culture_historique` | parcelle_id, campagne, filiere, rendement_t_ha |
| `activite_culturale` | parcelle_id, type (`semis`/`entretien`/`traitement`/`irrigation`/`recolte`/`pratique_durable`), date, details (jsonb), saisi_par, canal (`web`/`hors_ligne`/`ussd`/`voix`) |
| `intrant` | activite_id, nom, categorie (`engrais`/`pesticide`/`semence`), dose, unite, fournisseur, delai_avant_recolte_j |
| `recolte` | id, parcelle_id, date, quantite_kg, rendement_estime |

### 3.4 Lots, stocks, chaîne
| Table | Colonnes |
|---|---|
| `lot` | id, code (`TB-<FIL>-<AAAA>-<6 car.>`), filiere, quantite_kg_courante, statut (`cree`/`en_transit`/`stocke`/`transforme`/`exporte`/`rappele`/`fusionne`/`divise`), detenteur_org_id, proprietaire_org_id, date_peremption, grade, hash_courant (H_n), dernier_ancrage_tx |
| `lot_parcelle` | lot_id, parcelle_id, quantite_kg |
| `lot_lien` | parent_id, enfant_id, type (`fusion`/`division`), quantite_kg |
| `evenement` | id, lot_id, sequence (n), type (`recolte`/`collecte`/`sechage`/`stockage`/`transformation`/`conditionnement`/`transport`/`douane`/`export`/`pesee`/`inspection`/`transfert`/`rappel`), horodatage, acteur_org_id, lieu (POINT), donnees (jsonb), quantite_entree_kg, quantite_sortie_kg, hash_precedent, hash (H_n), signatures (jsonb), valide_par, ancre (bool), tx_hash |
| `entrepot` | id, organisation_id, nom, geom (POINT), capacite_kg |
| `mouvement_stock` | entrepot_id, lot_id, sens (`entree`/`sortie`), quantite_kg, date |
| `transfert` | id, lot_id, de_org_id, vers_org_id, type (`propriete`/`garde`), signature_cedant, signature_cessionnaire, statut |
| `transport` | id, lot_id, vehicule, chauffeur, itineraire_prevu (LINESTRING), statut, depart_le, arrivee_le, preuve_livraison (jsonb) |
| `point_gps` | transport_id, horodatage, geom (POINT) |
| `mesure_iot` | transport_id/entrepot_id, type (`temperature`/`humidite`/`choc`/`ouverture`), valeur, horodatage **[SIMULÉ]** |
| `point_controle` | id, nom (poste, Port de Cotonou, aéroport), type, geom |
| `qr_scan` | lot_id, horodatage, ip_hash, pays, user_agent_hash, suspect (bool) |

### 3.5 Blockchain
| Table | Colonnes |
|---|---|
| `ancrage` | id, lot_id, hash, tx_hash, bloc, horodatage_chaine, reseau, statut (`en_attente`/`confirme`/`echec`) |
| `fichier` | id, chemin, sha256, mime, taille, hash_ancre |
| `jeton` | id, type (`lot`/`certification`/`badge`), token_id, contrat, objet_id |
| `noeud` | id, organisation_id, adresse, role (`validateur`), actif |

### 3.6 IA
| Table | Colonnes |
|---|---|
| `analyse_qualite` | id, lot_id, photo_id, filiere, modele_version, classe, probabilites (jsonb), grade, humidite_estimee, defauts (jsonb), demo (bool) |
| `anomalie` | id, type (`rendement`/`bilan_matiere`/`itineraire`/`delai`/`doublon_lot`/`doublon_producteur`/`qr_duplique`/`chaine_froid`), objet_type, objet_id, score (0-1), details (jsonb), statut (`ouverte`/`confirmee`/`rejetee`) |
| `score` | objet_type, objet_id, type (`qualite_lot`/`conformite`/`risque`/`credit`), valeur, details (jsonb : termes s_i ou variables influentes), calcule_le |
| `prevision` | type (`rendement`/`prix`/`demande`), filiere, commune, horizon, valeurs (jsonb), modele |
| `ndvi_mesure` | parcelle_id, date, ndvi, source (`sentinel_simule`) **[SIMULÉ]** |
| `conversation` | utilisateur_id, messages (jsonb), langue |

### 3.7 Conformité, environnement
| Table | Colonnes |
|---|---|
| `standard` | code (`bio`/`fairtrade`/`globalgap`/`haccp`/`iso22000`/`eudr`/`ue_sanitaire`), exigences (jsonb par filière et marché) |
| `certification` | id, organisation_id ou lot_id, standard, statut (`demandee`/`inspection`/`validee`/`emise`/`expiree`/`suspendue`), emise_le, expire_le, certificateur_org_id, fichier_id, jeton_id |
| `analyse_labo` | lot_id, laboratoire_org_id, type (`residus_pesticides`/`aflatoxines`/`humidite`), resultat, limite, conforme, fichier_id **[SIMULÉ si labo fictif]** |
| `audit` | id, certification_id, etape, inspecteur, rapport (jsonb), date |
| `non_conformite` | id, objet, description, gravite, action_corrective, statut, echeance |
| `rappel` | id, motif, lot_origine_id, lots_concernes (uuid[]), statut, notifie_le |
| `document_export` | id, lot_id, type (`certificat_origine`/`phytosanitaire`/`fiche_tracabilite`/`declaration_conformite`/`passeport`), fichier_id, hash |
| `empreinte_carbone` | lot_id, e_intrants, e_transport, e_transformation, e_total, details (jsonb) |

### 3.8 Économie, communication, formation, gouvernance
| Table | Colonnes |
|---|---|
| `annonce` | id, type (`offre`/`demande`), filiere, quantite_kg, prix_fcfa_kg, grade_min, certifications, commune, auteur_org_id, statut |
| `enchere` / `offre_enchere` | annonce_id, date_fin, prix_reserve / auteur, montant |
| `contrat` | id, vendeur, acheteur, lot_id, prix, conditions (jsonb), signatures, statut, escrow_tx |
| `commande` / `facture` | contrat_id, statut, montant, echeance |
| `paiement` | id, contrat_id, canal (`mtn`/`moov`/`celtiis`/`virement`), montant, statut, reference **[SIMULÉ]** |
| `prix_reference` | filiere, marche, date, prix_fcfa_kg, source |
| `consentement` | producteur_org_id, beneficiaire_org_id, portee (`score_credit`/`donnees_production`), accorde_le, retire_le |
| `credit` / `echeance_credit` | demandeur, financeur, montant, type (`microcredit`/`prefinancement`/`sur_contrat`), statut / date, montant, paye |
| `police_assurance` / `declenchement` | producteur, indice (`pluie_cumulee`), seuil, indemnite / date, valeur_indice, montant **[SIMULÉ météo]** |
| `subvention` | programme, beneficiaire, montant, statut |
| `notification` | utilisateur_id, canal (`push`/`sms`/`email`/`whatsapp`), type, contenu, envoye_le, lu **[SIMULÉ sms/whatsapp/email]** |
| `message` | de, vers, contenu, lu |
| `diffusion` | auteur_org_id, cible (filtre), contenu, canal |
| `module_formation` / `quiz` / `attestation` | titre_i18n, media, langue / questions / utilisateur, score, date |
| `ressource` | titre, type, fichier_id |
| `forum_sujet` / `forum_message` | … |
| `avis_produit` | lot_id, note (1-5), commentaire |
| `litige` | id, objet, plaignant, statut, resolution |
| `regle_gouvernance` | action (`valider_evenement`/`ajouter_noeud`/`modifier_regle`), roles_autorises, quorum |
| `journal_activite` | horodatage, utilisateur_id, action, objet, details, ip_hash — **append-only** (trigger interdisant UPDATE/DELETE) |
| `badge` | utilisateur/organisation, code, niveau |

---

## 4. API (FastAPI, préfixe `/api/v1`, OpenAPI sur `/docs`)

Authentification : JWT court (accès) + refresh token en base. Erreurs au format `{code, message, details}`. Pagination `?page&taille`. Toutes les routes non publiques exigent un rôle.

| Module | Endpoints principaux |
|---|---|
| auth | `POST /auth/otp/demande`, `POST /auth/otp/verifie`, `POST /auth/refresh`, `POST /auth/logout`, `POST /auth/biometrie/enregistrer` [OPTION WebAuthn], `GET /moi` |
| acteurs | `CRUD /organisations`, `POST /organisations/{id}/kyc`, `POST /kyc/{id}/valider`, `GET /organisations/{id}/did`, `POST /adhesions`, `GET /organisations/{id}/profil-public` (public), `CRUD /organisations/{id}/membres` |
| parcelles | `CRUD /exploitations`, `CRUD /parcelles` (GeoJSON), `POST /parcelles/verifier-chevauchement`, `GET /parcelles/carte?bbox=` (GeoJSON FeatureCollection), `POST /photos` |
| production | `CRUD /parcelles/{id}/activites`, `/intrants`, `/recoltes`, `GET /calendrier`, `POST /sync` (lot d'opérations hors ligne, idempotent par `client_id`) |
| lots | `POST /lots`, `GET /lots/{code}`, `POST /lots/fusion`, `POST /lots/{id}/division`, `GET /lots/{id}/etiquette.pdf`, `GET /lots/{id}/qr.png`, `GET /lots/{id}/bilan-matiere` |
| stocks | `CRUD /entrepots`, `POST /mouvements`, `GET /entrepots/{id}/stock` |
| chaîne | `POST /lots/{id}/evenements`, `GET /lots/{id}/evenements`, `POST /transferts`, `POST /transferts/{id}/signer`, `CRUD /transports`, `POST /transports/{id}/gps`, `POST /iot/mesures`, `POST /transports/{id}/livraison` |
| blockchain | `POST /lots/{id}/ancrer`, `GET /ancrages/{id}`, `GET /verifier/{code}` (public), `POST /verifier/preuve` (public : donnée + chemin → valide ?), `GET /audit/export.csv` |
| ia | `POST /ia/qualite` (photo), `GET /ia/anomalies`, `POST /ia/anomalies/analyser`, `GET /ia/scores/{type}/{id}`, `GET /ia/previsions`, `POST /ia/chat`, `GET /parcelles/{id}/ndvi` |
| conformité | `GET /conformite/checklist?lot&marche`, `CRUD /certifications`, `POST /certifications/{id}/audit`, `POST /analyses-labo`, `POST /lots/{id}/documents/{type}`, `GET /passeport/{code}` (public), `CRUD /non-conformites`, `POST /rappels` |
| environnement | `GET /lots/{id}/carbone`, `GET /parcelles/{id}/deforestation` |
| public | `GET /scan/{code}`, `POST /scan/{code}/avis`, `GET /scan/{code}/verification-express` |
| marché | `CRUD /annonces`, `POST /annonces/{id}/encheres`, `CRUD /contrats`, `POST /contrats/{id}/signer`, `POST /paiements`, `POST /paiements/webhook-simule`, `GET /prix` |
| finance | `CRUD /consentements`, `GET /finance/profil/{org}`, `CRUD /credits`, `POST /credits/{id}/remboursements`, `CRUD /assurances`, `POST /assurances/evaluer`, `CRUD /subventions` |
| pilotage | `GET /tableaux/{role}`, `GET /kpi`, `GET /rapports/{type}.pdf|.xlsx`, `GET /carte-thermique` |
| communication | `GET /notifications`, `POST /messages`, `POST /diffusions` |
| formation | `GET /formations`, `POST /quiz/{id}/reponses`, `GET /ressources`, `CRUD /forum` |
| admin | `CRUD /admin/utilisateurs|filieres|parametres|validateurs|regles`, `GET /admin/journal`, `CRUD /litiges`, `GET /admin/simulations` |
| interop | `GET /export/epcis/{lot}` (EPCIS 2.0 JSON-LD), `GET /export/{ressource}.csv|.xlsx`, `POST /import/{ressource}.csv` |
| canaux | `POST /ussd` (simulateur, protocole type Africa's Talking), `POST /sms/entrant` [SIMULÉ] |
| système | `GET /sante`, `GET /metriques` (Prometheus) |

---

## 5. Règles métier

1. **Chaînage** : `H_0 = SHA-256("GENESIS")` ; `H_n = SHA-256(JSON_canonique(evt_n) ‖ H_(n−1))`. JSON canonique = RFC 8785 (clés triées, sans espace, UTF-8). Concaténation sur la représentation hexadécimale minuscule de `H_(n−1)`. Un événement est immuable une fois créé (correction = nouvel événement `correction` référant l'original).
2. **Ancrage** : seul `H_n` du lot est envoyé au contrat `LotRegistry.ancrer(lotId, H_n)` ; ancrage à chaque événement clé (récolte, transfert, transformation, export) et à la demande. Vérification publique = recalcul de la chaîne depuis les événements + comparaison avec la valeur sur chaîne.
3. **Fusion** : la quantité de l'enfant = Σ quantités parents ; les parents passent en `fusionne`. **Division** : Σ enfants ≤ quantité du parent ; parent `divise`. Les liens conservent la généalogie (origine parcellaire héritée).
4. **Bilan matière** : `écart = (Σ entrées − Σ sorties)/Σ entrées` ; anomalie si `|écart − p_f| > τ`. Valeurs initiales (à documenter et justifier dans FORMULES.md) : anacarde p=0,05 τ=0,05 ; ananas p=0,10 τ=0,07 ; soja p=0,03 τ=0,04 ; karité p=0,08 τ=0,05. Un écart négatif (plus de sorties que d'entrées) est toujours signalé.
5. **Rendement** : `z = (y − μ_(f,r))/σ_(f,r)`, anomalie si `|z|>3` (μ, σ calculés sur l'historique de la filière et du département, minimum 10 observations sinon niveau national).
6. **Déviation d'itinéraire** : alerte si un point GPS est à plus de `D` km (défaut 5 km) du segment le plus proche de l'itinéraire prévu (distance haversine). Délai : alerte si durée d'étape > délai max paramétré par filière.
7. **Chaîne du froid** (ananas) : alerte si température > 12 °C pendant > 30 min (paramétrable).
8. **Transfert** : effectif seulement quand les deux signatures (ECDSA côté serveur, clé par acteur) sont présentes ; change `detenteur` (garde) ou `proprietaire` (propriété).
9. **Grade** : A/B/C selon seuils par filière sur calibre, humidité, taux de défauts (ex. anacarde : A si KOR ≥ 48 lbs et humidité ≤ 8 % et défauts ≤ 5 %…; valeurs dans `filiere.seuils_grade`).
10. **Conformité** : `C = 0,25·s_doc + 0,25·s_trac + 0,20·s_qual + 0,15·s_env + 0,15·s_livr` ; chaque s_i affiché.
11. **Crédit** : `p = σ(β0 + Σβ_j x_j)` ; partage au financeur uniquement si consentement actif (retrait → accès révoqué immédiatement).
12. **Carbone** : `E = E_intrants + E_transport + E_transformation`, `E_transport = d × m × facteur`.
13. **Rappel** : à partir d'un lot, sélection récursive descendants + ascendants partageant une parcelle/un lot source ; notification de tous les détenteurs/propriétaires.
14. **QR anti-contrefaçon** : scan suspect si > N scans/heure, ou scans depuis des pays incohérents avec le statut du lot, ou lot rappelé/non exporté scanné à l'étranger.
15. **Chevauchement parcelles** : refus si `ST_Area(ST_Intersection)/ST_Area(nouvelle) > 5 %` avec une parcelle d'un autre producteur.
16. **Paiement conditionnel** : fonds en séquestre (contrat `Sequestre`), libérés quand l'événement `livraison` validé est ancré.
17. **Assurance indicielle** : déclenchement automatique si cumul de pluie (simulé) sur la période < seuil.
18. **Journal** : toute écriture produit une entrée `journal_activite` (non modifiable).

---

## 6. Critères d'acceptation par fonctionnalité (FEATURES.md)

Chaque critère est prouvé par un test automatisé (U = unitaire, I = intégration API, E = bout en bout Playwright, H = test Hardhat) ou une commande de démonstration (D).

### §1 Acteurs et identités (P0/P1)
- A1.1 Inscription des 10 types d'acteurs ; profil créé et relu via API (I).
- A1.2 Chaque organisation reçoit un DID `did:tracabenin:…` unique, résolvable via `GET /organisations/{id}/did`, document W3C DID valide (clé publique) ; hash ancré (I, H).
- A1.3 KYC : dépôt de 3 types de pièces ; validation par un validateur ; un acteur non vérifié ne peut pas créer de lot (I).
- A1.4 Rôles : la matrice §2.3 est testée sur au moins 12 couples (rôle, ressource) avec 403 attendus (I).
- A1.5 Rattachement producteur ↔ coopérative ; historique d'adhésion (I).
- A1.6 Profil public consultable sans authentification, sans données privées (téléphone, prix) (I).
- A1.7 Connexion OTP : code à 6 chiffres, expire en 5 min, 5 essais max ; OTP affiché dans la console admin **[SIMULÉ SMS]** (I, E). Biométrie : WebAuthn [OPTION].
- A1.8 Une organisation peut avoir ≥ 2 utilisateurs avec rôles différents (I).

### §2 Exploitations et parcelles (P1)
- A2.1 Fiche exploitation complète (superficie, culture, variétés, historique) (I).
- A2.2 Création de parcelle par polygone GeoJSON ou par « marche » (suite de points GPS → polygone fermé) ; superficie calculée à ±1 % d'une valeur de référence (U, E).
- A2.3 Photos avec lat/lon/horodatage EXIF ou navigateur (I).
- A2.4 Carte Leaflet affichant les 400 parcelles de démo en < 2 s (E).
- A2.5 Chevauchement > 5 % refusé avec message explicite (I).
- A2.6 Statut foncier optionnel ; historique de cultures ; suivi de conversion bio avec date (I).

### §3 Collecte de production (P1, P7 pour hors ligne/USSD/voix)
- A3.1 Calendrier cultural par parcelle (création, liste chronologique) (I).
- A3.2 Journal des intrants (nom, dose, date, fournisseur) (I).
- A3.3 Irrigation et volumes d'eau (I). A3.4 Récolte avec quantité et rendement estimé (I).
- A3.5 Pratiques durables enregistrées et utilisées dans s_env (U).
- A3.6 Hors ligne : en mode avion, création d'une récolte + d'un lot ; à la reconnexion, synchronisation sans doublon (E).
- A3.7 Saisie vocale : Web Speech API en français ; libellés et messages audio préenregistrés en fon/yoruba pour 10 écrans clés ; bariba/dendi : libellés seulement [OPTION] (E).
- A3.8 USSD/SMS : simulateur de téléphone basique dans le navigateur ; déclaration de récolte de bout en bout via menu `*123#` **[SIMULÉ]** (I, E).
- A3.9 Rappels : délai avant récolte d'un pesticide → notification générée à J-1 (U).

### §4 Lots (P1)
- A4.1 Code de lot unique, format `TB-ANA-2026-XXXXXX`, collision testée sur 10 000 générations (U).
- A4.2 QR (PNG) et étiquette PDF imprimable ; le QR pointe vers `/scan/{code}` (I). RFID/NFC : identifiant NFC stockable [OPTION].
- A4.3 Lot lié à 1..n parcelles avec quantités (I).
- A4.4 Fusion et division respectant §5.3 ; tentative de division > quantité refusée (U, I).
- A4.5 Pesée à chaque étape (champ quantité entrée/sortie) (I).
- A4.6 Stocks par entrepôt = Σ entrées − Σ sorties (I).
- A4.7 Bilan matière conforme à la formule, testé sur 3 cas calculés à la main (U).
- A4.8 Date de péremption calculée ; alerte à J-7 (U).

### §5 Chaîne d'approvisionnement (P1)
- A5.1 Les 9 étapes types enregistrables, ordre contrôlé par la configuration de la filière (I).
- A5.2 Transfert à double signature ; transfert non signé par le cessionnaire = sans effet (I).
- A5.3 Transport : véhicule, chauffeur, itinéraire, points GPS ; simulateur de trajet Savalou → Cotonou (D).
- A5.4 Capteurs IoT simulés (température, humidité, choc, ouverture) **[SIMULÉ]** (I).
- A5.5 Alerte déviation > D km et rupture de froid générées (U, I).
- A5.6 Preuve de livraison : photo + signature + scan (I).
- A5.7 Délai par étape mesuré, alerte de dépassement (U).
- A5.8 Points de contrôle (Port de Cotonou, aéroport, postes frontière) sur la carte et utilisables comme lieu d'événement (I).

### §6 Blockchain (P2)
- A6.1 Seuls des hash sont envoyés à la chaîne ; aucune donnée personnelle dans les transactions (H, I).
- A6.2 Contrats : `LotRegistry` (ancrage, validation par validateur autorisé), `Sequestre` (paiement conditionnel), `CertificatNFT` (ERC-721), `Gouvernance` (liste de validateurs, quorum) ; couverture des tests Hardhat ≥ 90 % des lignes (H).
- A6.3 Horodatage = `block.timestamp` affiché sur la page de vérification (I).
- A6.4 Réseau local Hardhat par défaut ; script de déploiement sur Polygon Amoy fourni et documenté (déploiement réel non garanti sans clé de l'utilisateur) (D).
- A6.5 Journal d'audit exportable CSV (I).
- A6.6 Fichiers stockés hors chaîne, empreinte SHA-256 ancrée ; altération d'un fichier détectée par le vérificateur (I).
- A6.7 Consensus : réseau consortium simulé = validateurs inscrits dans `Gouvernance` (coopératives, ministère, labo) ; un non-validateur ne peut pas valider (H). Pas de multi-nœuds réels **[SIMULÉ]**.
- A6.8 Vérificateur public : modification d'un événement en base → la vérification passe au rouge (I, E). Preuve de Merkle d'un événement sans révéler les autres (U).
- A6.9 Jetons : lot et certification représentés en ERC-721 ; badge en jeton non transférable (H).

### §7 IA (P3)
- A7.a1 Vision : **une filière réellement entraînée d'abord (anacarde, sur jeu public d'images de noix de cajou si disponible ; sinon transfert d'apprentissage MobileNetV3 sur jeu simulé marqué [DÉMO])**. Métriques (précision, rappel, F1, matrice de confusion) dans docs/MODELES.md. Autres filières : même pipeline, marquées [DÉMO] si données simulées.
- A7.a2 Détection moisissures/parasites/impuretés = classes du classifieur (I).
- A7.a3 Humidité estimée : régression sur capteur simulé ou saisie ; marquée [DÉMO] (U).
- A7.a4 Grade A/B/C attribué automatiquement selon §5.9 (U).
- A7.b1 NDVI calculé par la formule (U, valeurs à la main) sur tuiles **[SIMULÉ Sentinel]**.
- A7.b2 Déforestation : comparaison de couverture 2020 vs actuelle (simulée), statut EUDR par parcelle (I).
- A7.b3 Stress hydrique : alerte si NDVI baisse > 20 % sur 30 j (U).
- A7.c1-c4 Les fraudes injectées dans le seed (rendements ×5, bilans négatifs, itinéraires déviés, doublons) sont toutes détectées : rappel ≥ 90 % sur les fraudes injectées, faux positifs rapportés (I, rapport dans MODELES.md).
- A7.c5 Score de risque par lot et par acteur dans [0,1] (U).
- A7.d1 Prévision de rendement et de prix (statsmodels SARIMA ou Prophet) avec MAE/MAPE sur jeu de test (MODELES.md) ; séries de prix **[DÉMO]** si pas de série publique fiable.
- A7.d2 Recommandation de période de vente : mois de prix prévu max (U).
- A7.d3 Conseils agronomiques : moteur de règles par filière (pas d'IA générative non vérifiée) (U).
- A7.d4 Maladies des plantes : classifieur sur jeu public (ex. PlantVillage n'a pas ces filières → **[DÉMO]** ou transfert sur images publiques de feuilles d'anacardier si trouvées) (I).
- A7.d5 Météo : **[SIMULÉ]** (ou Open-Meteo si accès réseau, désactivable) ; alertes climatiques (I).
- A7.e1 Chatbot : base de connaissances (FAQ normes, prix, démarches) + recherche par similarité (TF-IDF) en fr/en, réponses préparées en fon/yoruba pour 20 questions ; voix via Web Speech API. LLM externe [OPTION] désactivé par défaut (I).
- A7.e2 Assistant acheteur : « d'où vient ce produit ? » à partir d'un code de lot → réponse générée depuis les données du lot (I).
- A7.f1-f3 Scores qualité, conformité (formule exacte, test à la main), crédit (régression logistique, variables influentes affichées, [DÉMO]) (U).

### §8 Certification et conformité (P4)
- A8.1 7 standards modélisés avec exigences par filière × marché (UE, USA, Asie) (I).
- A8.2 Check-list automatique : liste des exigences remplies/manquantes pour un lot et un marché (I).
- A8.3 Téléversement certificats et analyses labo (résidus, aflatoxines, humidité) avec limites UE ; dépassement = non conforme (U).
- A8.4 Expiration : certificat expiré → statut `expiree` + rappel à J-30 (U).
- A8.5 4 documents d'export générés en PDF avec hash et QR de vérification (I). Mention « document de démonstration, non officiel ».
- A8.6 Workflow d'audit demande → inspection → validation → émission (machine à états, transitions illégales refusées) (U, I).
- A8.7 Passeport numérique produit (JSON-LD + page publique), champs alignés sur le futur DPP UE (I).
- A8.8 Non-conformités avec action corrective et échéance (I).
- A8.9 Rappel : à partir d'un lot, liste des lots liés en < 2 s sur 1000 lots, notifications créées pour chaque acteur concerné (I, E).

### §9 Consommateur et acheteur (P2 page de scan, enrichie en P4/P5)
- A9.1 Scan QR → fiche (origine, producteur, parcours, certifications, date de récolte) en < 2 s mobile (E).
- A9.2 Carte de l'itinéraire (E). A9.3 Storytelling producteur et coopérative (E).
- A9.4 Empreinte carbone et indicateurs environnementaux (I).
- A9.5 Part de revenu producteur = prix payé producteur / prix export (I).
- A9.6 Avis 1–5 étoiles, un avis par appareil/jour (I).
- A9.7 Alerte contrefaçon selon §5.14 (U, I).
- A9.8 Bouton soutenir/commander → annonce place de marché (E).
- A9.9 Page disponible en fr/en/fon/yo (E).

### §10 Place de marché (P5)
- A10.1 Annuaire filtrable (filière, grade, certification, région, volume) (I).
- A10.2 Offres et demandes ; A10.3 mise en relation (correspondance offre/demande) (I).
- A10.4 Contrat numérique signé par les deux parties (I). A10.5 Enchère : meilleure offre gagne à échéance (U).
- A10.6 Paiement conditionnel : séquestre libéré à la livraison ancrée (H, I, E).
- A10.7 Mobile money MTN/Moov/Celtiis et virement **[SIMULÉ]** avec statuts (en_attente, succès, échec) et webhook simulé (I).
- A10.8 Commandes et factures PDF (I). A10.9 Prix de référence et courbe d'évolution (I).

### §11 Financement (P5)
- A11.1 Profil financier depuis l'historique vérifié (I). A11.2 Partage du score avec consentement ; retrait → 403 pour le financeur (I).
- A11.3 Demande de microcrédit/préfinancement ; A11.4 financement sur contrat (I).
- A11.5 Assurance indicielle : déclenchement automatique quand l'indice simulé franchit le seuil (U, I) **[SIMULÉ]**.
- A11.6 Échéancier et remboursements (I). A11.7 Tableau de bord financeur (E). A11.8 Subventions/programmes (I).

### §12 Tableaux de bord (P6)
- A12.1-4 Tableaux producteur, coopérative, exportateur, institution, chacun avec ≥ 4 indicateurs listés dans FEATURES.md (E).
- A12.5 Carte thermique de production par commune (E).
- A12.6 KPI : taux de conformité, taux de rejet, temps moyen de transit, part de valeur producteur — chaque KPI testé sur un jeu calculé à la main (U).
- A12.7 Rapports PDF et Excel ; rapport planifié (tâche hebdomadaire simulée envoyée en notification) (I).
- A12.8 Comparaisons inter-saisons/régions/filières (I).

### §13 Environnement (P4)
- A13.1 Carbone par lot et par étape, facteurs documentés avec source dans FORMULES.md (U).
- A13.2 Eau, intrants chimiques, biodiversité (indicateur arbres/ha) par parcelle (I).
- A13.3 Preuve zéro déforestation (§7.b2) incluse dans le passeport (I).
- A13.4 Certificats de durabilité ; crédits carbone : estimation indicative [OPTION, SIMULÉ].
- A13.5 Agroforesterie (densité d'arbres karité/anacarde) (I).

### §14 Notifications (P6)
- A14.1 Canaux push (Web Push), SMS, e-mail, WhatsApp **[SIMULÉS sauf push]** : journal d'envoi visible (I).
- A14.2 5 types d'alertes déclenchées par les règles métier (météo, prix, non-conformité, retard, certificat expirant) (I).
- A14.3 Messagerie interne (I). A14.4 Diffusion ciblée par une coopérative (I). A14.5 Annonces d'événements (I).

### §15 Formation (P6)
- A15.1 ≥ 4 modules courts (1 par filière) avec audio fr + fon ou yoruba, illustrés (E).
- A15.2 Bonnes pratiques et normes d'export (I). A15.3 Quiz → attestation au profil (score ≥ 70 %) et contribution aux badges (I).
- A15.4 Bibliothèque de ressources (I). A15.5 Forum (I). A15.6 Mode agent de terrain : saisie au nom d'un producteur, tracée (I, E).

### §16 Administration (P6)
- A16.1 Console : utilisateurs, rôles, filières, paramètres (E). A16.2 Validateurs et partenaires (synchro contrat `Gouvernance`) (I, H).
- A16.3 Journal d'activité append-only (UPDATE/DELETE refusés par la base) (I).
- A16.4 Litiges et réclamations (I). A16.5 Règles de gouvernance appliquées (I).
- A16.6 Consentements : vue et retrait (I). A16.7 Ajout d'une 5ᵉ filière (cacao) par configuration seule, sans code (I).
- A16.8 Page « Modules simulés » listant tout ce qui est SIMULÉ/DÉMO.

### §17 Sécurité (transverse, vérifié en P0 et P7)
- A17.1 TLS en production (reverse proxy documenté) ; chiffrement au repos des champs sensibles (téléphone, pièce d'identité) via pgcrypto/Fernet (I).
- A17.2 Sessions : expiration, révocation, limitation de débit sur OTP (I).
- A17.3 Isolation : un producteur ne lit pas les lots d'un autre (I).
- A17.4 Prix confidentiels masqués dans les vues publiques (I).
- A17.5 Preuve sans divulgation [OPTION] : preuve de Merkle (divulgation sélective) et engagement « valeur ≤ seuil » simplifié ; un vrai ZK-SNARK est hors périmètre, noté comme tel.
- A17.6 Sauvegarde/restauration : script `pg_dump` + test de restauration (D).
- A17.7 Export de mes données et suppression/anonymisation (droit d'accès et de retrait) (I).

### §18 Technique (P7)
- A18.1 PWA installable (manifest, service worker), score Lighthouse PWA OK, bundle initial < 300 Ko gzip (D).
- A18.2 Hors ligne complet sur les écrans producteur (cf. A3.6) (E).
- A18.3 API ouverte documentée OpenAPI + clés d'API pour partenaires (I).
- A18.4 Export EPCIS 2.0 JSON-LD, GS1 (GTIN/SGTIN dans le passeport), GeoJSON (I).
- A18.5 Import/export CSV, Excel, PDF (I).
- A18.6 Nouvelle filière par configuration (A16.7).
- A18.7 Logs JSON structurés + `/metriques` Prometheus (I).

### §19 Bonus démo (P7)
- A19.1 Lot vedette Savalou → Port de Cotonou : scan QR racontant l'histoire complète, vérification verte (E).
- A19.2 Simulateur de valeur captée (prix avec/sans traçabilité, hypothèses affichées) (E).
- A19.3 Vérification express : saisie/scan d'un code → feu vert/rouge en < 5 s (E).
- A19.4 Mode vocal producteur (A3.7). A19.5 Badges et niveaux (U). A19.6 Label « Made in Bénin certifié » si C ≥ 0,8 et chaîne vérifiée (U).
- A19.7 Passeport UE (A8.7). A19.8 Jumeau numérique : carte animée des flux de lots en transit (E).

---

## 7. Exigences non fonctionnelles
- Mobile d'abord (360 px), boutons ≥ 48 px, icônes + texte, contraste AA, pictogrammes par filière.
- i18n : fr (défaut), en complet ; fon et yoruba pour les libellés clés (≈ 80 chaînes) — **traductions à faire relire par un locuteur**, marquées « à valider ».
- Démarrage : `cp .env.example .env && docker compose up` sur machine neuve.
- Performances démo : pages < 2 s sur données seed.
- Données de démonstration : 200 producteurs, 400 parcelles (communes imposées), 1000 lots, fraudes injectées connues (fichier de vérité terrain pour mesurer la détection).
