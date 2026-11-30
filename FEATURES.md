# FEATURES : cahier des charges complet (19 sections)

Toutes les fonctionnalités ci-dessous sont à construire. Les intégrations externes impossibles en vrai (mobile money, satellite, laboratoires, douanes, USSD opérateur) sont à SIMULER proprement et à marquer "SIMULÉ".

## 1. Gestion des acteurs et des identités
- Inscription et profil des producteurs, coopératives, transformateurs, transporteurs, exportateurs, laboratoires, certificateurs, acheteurs, banques et institutions
- Identité numérique décentralisée (DID) pour chaque acteur
- Vérification d'identité (KYC léger : pièce d'identité, numéro de téléphone, attestation de coopérative)
- Gestion des rôles et permissions (producteur, agent de terrain, validateur, auditeur, administrateur)
- Rattachement d'un producteur à une coopérative ou à un groupement
- Profil public de l'exploitation (histoire, photos, pratiques) pour valoriser le producteur
- Connexion par téléphone, OTP, et biométrie en option
- Gestion multi-utilisateurs pour une même organisation

## 2. Enregistrement des exploitations et des parcelles
- Fiche exploitation : superficie, culture, variétés, historique
- Géolocalisation GPS des parcelles et traçage du polygone par marche autour de la parcelle
- Photos géolocalisées et horodatées
- Cartographie interactive des parcelles
- Vérification de non-chevauchement entre parcelles
- Enregistrement du statut foncier (optionnel)
- Historique des cultures et rotations
- Suivi des conversions (ex. passage au bio)

## 3. Collecte des données de production
- Calendrier cultural : semis, entretien, traitements, récolte
- Journal des intrants : engrais, pesticides, semences (nom, dose, date, fournisseur)
- Suivi de l'irrigation et de l'usage de l'eau
- Enregistrement de la récolte : date, quantité, estimation de rendement
- Pratiques durables : compostage, agroforesterie, gestion des déchets
- Saisie hors ligne avec synchronisation automatique dès que le réseau revient
- Saisie vocale et en langues locales (fon, yoruba, bariba, dendi, etc.)
- Saisie par USSD/SMS pour les téléphones basiques
- Rappels et alertes (SMS, notifications) : dates de traitement, délais avant récolte

## 4. Création et gestion des lots
- Génération d'un identifiant unique de lot
- QR code ou code-barres, étiquette imprimable ; option RFID/NFC
- Association d'un lot à une ou plusieurs parcelles
- Fusion et division de lots (mélange de récoltes, fractionnement)
- Pesée et enregistrement du poids à chaque étape
- Gestion des stocks (magasins, entrepôts, coopératives)
- Bilan matière : quantités entrées et sorties, pour détecter les pertes ou les ajouts frauduleux
- Gestion des dates de péremption et de la durée de conservation

## 5. Suivi de la chaîne d'approvisionnement
- Enregistrement de chaque étape : récolte, collecte, séchage, stockage, transformation, conditionnement, transport, douane, export
- Transferts de propriété et de garde entre acteurs, avec signature numérique des deux parties
- Suivi du transport : véhicule, chauffeur, itinéraire, GPS en temps réel
- Capteurs IoT en option : température, humidité, chocs, ouverture de conteneur (simulés)
- Alertes en cas de déviation d'itinéraire ou de rupture de la chaîne du froid
- Preuve de livraison (photo, signature, scan)
- Suivi des délais à chaque étape
- Gestion des points de contrôle (postes, ports, aéroport de Cotonou)

## 6. Blockchain
- Enregistrement des événements clés sous forme d'empreintes (hash) pour limiter les coûts et protéger les données
- Contrats intelligents (smart contracts) : règles de transfert, validation, paiements conditionnels
- Horodatage infalsifiable
- Registre permissionné (consortium) ou réseau public à bas coût
- Journal d'audit consultable et exportable
- Stockage hors chaîne des fichiers lourds (photos, documents) avec leur empreinte sur la chaîne (IPFS ou serveur sécurisé)
- Mécanismes de consensus et gestion des nœuds (coopératives, ministère, laboratoires)
- Vérificateur public : un tiers prouve l'intégrité d'une donnée sans accès complet
- Jetons ou certificats numériques représentant un lot, une certification, un avantage

## 7. Intelligence artificielle
### a) Contrôle qualité par vision
- Classification de la qualité à partir de photos : calibre et défauts des noix de cajou, maturité et défauts de l'ananas, qualité des grains de soja, aspect des noix de karité
- Détection de moisissures, de parasites, d'impuretés
- Estimation de la teneur en humidité à partir d'images ou de capteurs
- Attribution automatique d'un grade (A, B, C)
### b) Télédétection et satellite
- Vérification de l'existence et de la culture déclarée de la parcelle (NDVI, images Sentinel)
- Détection de la déforestation et conformité au règlement UE sur la déforestation
- Suivi de la santé des cultures et alerte sur le stress hydrique
### c) Détection d'anomalies et de fraude
- Rendements incohérents avec la superficie ou la saison
- Volumes sortants supérieurs aux volumes entrants
- Itinéraires et délais suspects
- Doublons de lots ou de producteurs
- Score de risque par lot et par acteur
### d) Prédiction et aide à la décision
- Prévision de rendement et de récolte
- Prévision des prix et de la demande
- Recommandation de la meilleure période de vente ou de récolte
- Conseils agronomiques personnalisés (traitement, fertilisation)
- Détection précoce de maladies à partir d'une photo de plante
- Prévision météo et alertes climatiques
### e) Assistant conversationnel
- Chatbot multilingue (texte et voix) pour répondre aux producteurs : normes, prix, démarches, bonnes pratiques
- Assistant pour les acheteurs : "d'où vient ce produit ?"
### f) Scoring
- Score de qualité du lot
- Score de conformité du producteur
- Score de crédit alternatif pour les banques et micro-finances, fondé sur l'historique de production, de livraison et de qualité

## 8. Certification et conformité
- Suivi des standards : bio, commerce équitable, GlobalG.A.P., HACCP, ISO, normes UE, exigences des importateurs
- Check-list de conformité automatique par filière et par marché cible
- Téléversement des certificats et analyses de laboratoire (résidus de pesticides, aflatoxines, humidité)
- Vérification de la validité et de l'expiration des certificats, avec rappels
- Génération automatique de documents d'export : certificat d'origine, certificat phytosanitaire, fiche de traçabilité, déclaration de conformité
- Workflow d'audit : demande, inspection, validation, émission de la certification
- Passeport numérique du produit
- Gestion des non-conformités et des actions correctives
- Rappel de lots (recall) : identification rapide des lots concernés et notification des acteurs

## 9. Interface consommateur et acheteur
- Scan du QR code : fiche produit, origine, producteur, parcours, certifications, date de récolte
- Carte interactive de l'itinéraire
- Histoire du producteur et de la coopérative (storytelling)
- Empreinte carbone et indicateurs environnementaux
- Indicateurs sociaux : part de revenu reversée au producteur, travail équitable
- Avis et notation des produits
- Authentification anti-contrefaçon (alerte si un QR est scanné de façon anormale ou dupliqué)
- Possibilité de soutenir ou de commander directement auprès du producteur
- Version multilingue (français, anglais, langues locales)

## 10. Place de marché et mise en relation
- Annuaire de producteurs et de lots disponibles, avec filtres (filière, qualité, certification, région, volume)
- Publication d'offres et de demandes (acheteurs et vendeurs)
- Mise en relation avec des acheteurs internationaux
- Négociation et contrats numériques
- Enchères ou appels d'offres
- Paiement sécurisé et paiement conditionnel via smart contract (libération des fonds à la livraison validée)
- Intégration du mobile money (MTN, Moov, Celtiis) et de virements bancaires (SIMULÉ)
- Suivi des commandes et de la facturation
- Gestion des prix de référence et affichage de l'évolution des prix

## 11. Accès au financement
- Profil financier du producteur construit à partir de l'historique vérifié
- Score de crédit alternatif partageable avec consentement
- Demande de microcrédit ou de préfinancement directement depuis l'application
- Financement basé sur les contrats ou les récoltes futures
- Micro-assurance agricole (indicielle, liée à la météo) avec déclenchement automatique
- Suivi des remboursements
- Tableau de bord pour banques, micro-finances et bailleurs
- Intégration des subventions et programmes publics

## 12. Tableaux de bord et analytique
- Producteur : mes lots, mes revenus, ma conformité, mes alertes
- Coopérative : membres, volumes collectés, qualité, paiements, stocks
- Exportateur : lots prêts à l'export, documents manquants, délais, risques
- Institutions (ministère, ANSSA, douanes, etc.) : volumes par filière et par commune, cartes de production, indicateurs de conformité, détection de fraude, statistiques pour les politiques publiques
- Cartes thermiques de production
- Indicateurs clés (KPI) : taux de conformité, taux de rejet, temps moyen de transit, part de valeur captée par le producteur
- Rapports exportables (PDF, Excel) et planifiés
- Comparaison inter-saisons, inter-régions, inter-filières

## 13. Environnement et durabilité
- Calcul de l'empreinte carbone par lot et par étape
- Suivi de l'usage de l'eau, des intrants chimiques, de la biodiversité
- Preuve de zéro déforestation
- Certificats de durabilité et éventuelle valorisation de crédits carbone
- Suivi de l'agroforesterie (karité, anacarde)

## 14. Notifications et communication
- Notifications push, SMS, e-mail, WhatsApp (SIMULÉS pour SMS/WhatsApp)
- Alertes : météo, prix, non-conformité, retard de transport, certificat expirant
- Messagerie interne entre acteurs
- Diffusion d'informations par la coopérative ou l'institution (avis, campagnes)
- Annonces de formations et d'événements

## 15. Formation et accompagnement
- Modules de formation courts (vidéo, audio, illustrés) en langues locales
- Bonnes pratiques agricoles et normes d'export
- Quiz et attestations de formation inscrites au profil
- Bibliothèque de ressources (guides, fiches techniques)
- Forum ou communauté d'entraide entre producteurs
- Mode agent de terrain : un agent aide les producteurs à saisir les données

## 16. Administration et gouvernance
- Console d'administration : utilisateurs, rôles, filières, paramètres
- Gestion des validateurs et des partenaires
- Journal d'activité complet
- Gestion des litiges et des réclamations
- Règles de gouvernance du réseau (qui peut valider, ajouter un nœud, modifier une règle)
- Gestion du consentement et des droits sur les données
- Paramétrage par filière (champs, étapes et normes propres à l'anacarde, à l'ananas, au soja, au karité)

## 17. Sécurité, confidentialité et conformité légale
- Chiffrement des données au repos et en transit
- Authentification forte, gestion des sessions
- Contrôle d'accès granulaire : chaque acteur ne voit que ce qui le concerne
- Confidentialité des prix et des données commerciales
- Preuves à divulgation nulle (zero-knowledge) en option pour prouver une conformité sans révéler les données
- Sauvegardes et reprise après sinistre
- Respect de la protection des données personnelles (loi béninoise, Code du numérique)
- Consentement explicite des producteurs, droit d'accès et de retrait

## 18. Technique et interopérabilité
- Application mobile (Android prioritaire, via PWA), application web, version USSD/SMS (simulateur)
- Mode hors ligne complet avec synchronisation
- Application légère, adaptée aux petits smartphones
- API ouverte pour intégrer ERP, systèmes douaniers, banques, plateformes de paiement
- Standards d'interopérabilité (GS1, EPCIS, GeoJSON)
- Import et export de données (CSV, Excel, PDF)
- Passage à l'échelle : ajout facile d'une nouvelle filière (cacao, café, manioc, etc.)
- Journalisation et supervision du système

## 19. Fonctionnalités bonus pour la démo
- Démo avec un lot fictif suivi de bout en bout : un scan de QR raconte l'histoire d'un sac d'anacarde de Savalou jusqu'au port de Cotonou
- Simulateur de la "valeur captée" : visualiser combien de plus gagne un producteur grâce à la traçabilité
- Mode "vérification express" : un douanier ou un acheteur vérifie un lot en 5 secondes
- Mode vocal complet pour les producteurs peu lettrés
- Gamification : badges, niveaux de réputation pour les producteurs conformes
- Marque collective "Made in Bénin certifié"
- Passeport numérique conforme aux futures exigences UE
- Jumeau numérique de la filière (carte vivante des flux)
