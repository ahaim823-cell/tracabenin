"""Contenu des modules de formation (A15.1, A15.2) et de la bibliothèque (A15.4).

Textes rédigés pour la démonstration à partir des références citées dans chaque module (règlements UE, bonnes
pratiques usuelles des filières). Les résumés en fon et en yoruba sont PROVISOIRES : à faire relire par un locuteur
natif, comme les libellés de l'interface. Les fichiers audio sont produits par synthèse vocale (voir
scripts/generer_audio_formation.ps1) : l'audio français est une vraie lecture du texte ; l'audio fon / yoruba est
une lecture SIMULÉE par une voix française en attendant l'enregistrement par un locuteur natif.
"""

SEUIL_REUSSITE = 0.7

MODULES: list[dict] = [
    {
        "code": "anacarde-sechage",
        "filiere": "anacarde",
        "theme": "bonnes_pratiques",
        "duree_min": 6,
        "titre": {
            "fr": "Anacarde : récolter, sécher et stocker les noix",
            "en": "Cashew: harvesting, drying and storing nuts",
            "fon": "Kajú : kɔ́n, xú bo bɛ́ kwɛ́ɖé lɛ",
            "yo": "Kaṣú: kíkórè, gbígbẹ àti ìpamọ́ èso",
        },
        "resume": "Ramassez les noix tombées au sol tous les deux à trois jours, séparez la pomme, séchez les noix "
        "au soleil sur une bâche jusqu'à 10 % d'humidité, puis stockez-les dans des sacs de jute au sec.",
        "resume_local": {
            "langue": "fon",
            "texte": "Kɔ́n kajú e jɛ ayi lɛ azǎn we alǒ atɔn ɖé bǐ, ɖè sinsɛ́n ɔ sín kwɛ́ɖé ɔ wu, xú yě ɖò "
            "hwe mɛ ɖò bashi jí, bo bɛ́ yě ɖò akpo mɛ ɖò fí e fǐ ɖé ma ɖè é.",
        },
        "sections": [
            {
                "titre": "Récolte",
                "texte": "Ne cueillez pas les noix sur l'arbre : ramassez-les quand elles tombent avec la pomme mûre. "
                "Passez tous les 2 à 3 jours pour éviter la moisissure au contact du sol humide.",
            },
            {
                "titre": "Séchage",
                "texte": "Séchez 2 à 3 jours au soleil sur une bâche ou une aire cimentée, jamais à même le sol. "
                "Remuez plusieurs fois par jour. L'objectif est une humidité inférieure ou égale à 10 % : une noix "
                "sèche « sonne » quand on secoue une poignée.",
            },
            {
                "titre": "Stockage et traçabilité",
                "texte": "Stockez dans des sacs de jute propres, sur des palettes, dans un magasin aéré. Notez la "
                "récolte et la parcelle dans TraçaBénin avant de vendre : le lot gardera son origine jusqu'à l'export.",
            },
        ],
        "quiz": [
            {
                "question": "Quand faut-il ramasser les noix de cajou ?",
                "choix": [
                    "Sur l'arbre, avant maturité",
                    "Quand elles tombent avec la pomme mûre",
                    "Une fois par mois",
                ],
                "reponse": 1,
            },
            {
                "question": "Quelle humidité viser après séchage ?",
                "choix": ["10 % ou moins", "20 %", "30 %"],
                "reponse": 0,
            },
            {
                "question": "Où sécher les noix ?",
                "choix": ["À même le sol", "Sur une bâche ou une aire cimentée", "Dans un sac fermé"],
                "reponse": 1,
            },
            {
                "question": "Dans quels sacs stocker les noix ?",
                "choix": ["Sacs plastiques étanches", "Sacs de jute propres", "Sacs d'engrais réutilisés"],
                "reponse": 1,
            },
            {
                "question": "Pourquoi enregistrer la parcelle de la récolte ?",
                "choix": [
                    "Pour garder l'origine du lot jusqu'à l'export",
                    "Ce n'est pas utile",
                    "Pour payer moins d'impôts",
                ],
                "reponse": 0,
            },
        ],
        "references": [
            "Bonnes pratiques post-récolte de la noix de cajou (fiche technique de démonstration)"
        ],
    },
    {
        "code": "ananas-export",
        "filiere": "ananas",
        "theme": "normes_export",
        "duree_min": 6,
        "titre": {
            "fr": "Ananas : qualité et résidus de pesticides pour l'export",
            "en": "Pineapple: quality and pesticide residues for export",
            "fon": "Agonde : ɖagbe tɔn kpo atínmɛ nǔ lɛ kpo",
            "yo": "Ọ̀pẹ̀ òyìnbó: dídára àti ìyókù oògùn kòkòrò fún ọjà òkèèrè",
        },
        "resume": "Récoltez à la bonne maturité, manipulez les fruits sans choc, respectez le délai avant récolte de "
        "chaque traitement et visez une teneur en résidus sous la limite européenne (0,01 mg/kg par défaut).",
        "resume_local": {
            "langue": "yo",
            "texte": "Ẹ kórè ní àkókò tí ó tọ́, ẹ má ṣe gbá èso, ẹ bọ̀wọ̀ fún àkókò ìdádúró lẹ́yìn oògùn, kí "
            "ìyókù oògùn má ju ìwọ̀n Europe lọ.",
        },
        "sections": [
            {
                "titre": "Maturité et récolte",
                "texte": "Récoltez quand la base du fruit commence à jaunir. Coupez avec 2 cm de pédoncule, posez "
                "les fruits sans les jeter, à l'ombre.",
            },
            {
                "titre": "Pesticides : délai avant récolte",
                "texte": "Chaque produit a un délai minimal entre le dernier traitement et la récolte. TraçaBénin "
                "vous envoie un rappel la veille de la date autorisée. Sans limite spécifique, le règlement (CE) "
                "n° 396/2005 fixe la limite de résidus par défaut à 0,01 mg/kg.",
            },
            {
                "titre": "Chaîne du froid",
                "texte": "Pour l'ananas frais, gardez les fruits entre 7 et 10 °C pendant le transport. Les capteurs "
                "du camion alertent si la température sort de cette plage.",
            },
        ],
        "quiz": [
            {
                "question": "Quand récolter l'ananas pour l'export ?",
                "choix": ["Quand la base commence à jaunir", "Totalement vert", "Très mûr et mou"],
                "reponse": 0,
            },
            {
                "question": "Limite de résidus par défaut dans l'UE (CE 396/2005) ?",
                "choix": ["1 mg/kg", "0,1 mg/kg", "0,01 mg/kg"],
                "reponse": 2,
            },
            {
                "question": "Que respecter entre le dernier traitement et la récolte ?",
                "choix": ["Le délai avant récolte du produit", "Rien", "Une semaine pour tous les produits"],
                "reponse": 0,
            },
            {
                "question": "À quelle température transporter l'ananas frais ?",
                "choix": ["Entre 7 et 10 °C", "Au-dessus de 30 °C", "Sous 0 °C"],
                "reponse": 0,
            },
            {
                "question": "Comment poser les fruits après la coupe ?",
                "choix": ["Les jeter dans la benne", "Les poser sans choc, à l'ombre", "Au soleil"],
                "reponse": 1,
            },
        ],
        "references": [
            "Règlement (CE) n° 396/2005 (limites maximales de résidus)",
            "https://eur-lex.europa.eu/eli/reg/2005/396/oj",
        ],
    },
    {
        "code": "soja-eudr",
        "filiere": "soja",
        "theme": "normes_export",
        "duree_min": 5,
        "titre": {
            "fr": "Soja : zéro déforestation et règlement européen (EUDR)",
            "en": "Soy: zero deforestation and the EU regulation (EUDR)",
            "fon": "Sɔja : ma sú zùn ɖé ǎ",
            "yo": "Sọ́yà: kò sí igbó gígé àti òfin Europe (EUDR)",
        },
        "resume": "Pour vendre du soja dans l'Union européenne, chaque parcelle doit être géolocalisée et ne pas "
        "avoir été déboisée après le 31 décembre 2020. Tracez le contour de vos parcelles dans l'application.",
        "resume_local": {
            "langue": "fon",
            "texte": "Bo na sà sɔja ɖò Ewlópu ɔ, a ɖó na ɖe gle towe sín ali xlɛ́, bo zùn ɖé ɖé ma ɖó na ko sú "
            "ɖò gle ɔ mɛ sín 31 décembre 2020 ɔ.",
        },
        "sections": [
            {
                "titre": "Ce que demande l'EUDR",
                "texte": "Le règlement (UE) 2023/1115 interdit la mise sur le marché européen de soja produit sur "
                "des terres déboisées après le 31 décembre 2020. L'acheteur doit connaître la position de chaque "
                "parcelle (polygone au-delà de 4 ha).",
            },
            {
                "titre": "Géolocaliser ses parcelles",
                "texte": "Dans TraçaBénin, tracez le contour de la parcelle sur la carte ou en marchant autour avec "
                "le GPS du téléphone. La plateforme vérifie l'absence de chevauchement avec un autre producteur.",
            },
            {
                "titre": "Humidité et stockage",
                "texte": "Séchez les grains jusqu'à 13 % d'humidité au plus avant stockage pour éviter les "
                "moisissures, et gardez les sacs à l'abri sur des palettes.",
            },
        ],
        "quiz": [
            {
                "question": "Date limite de déforestation retenue par l'EUDR ?",
                "choix": ["31 décembre 2020", "1er janvier 2000", "31 décembre 2025"],
                "reponse": 0,
            },
            {
                "question": "Que faut-il fournir pour chaque parcelle ?",
                "choix": ["Sa position (contour)", "Une photo de famille", "Rien"],
                "reponse": 0,
            },
            {
                "question": "Humidité maximale conseillée pour stocker le soja ?",
                "choix": ["13 %", "25 %", "40 %"],
                "reponse": 0,
            },
            {
                "question": "Quel règlement européen porte sur la déforestation ?",
                "choix": ["(UE) 2023/1115", "(CE) 396/2005", "(UE) 2023/915"],
                "reponse": 0,
            },
            {
                "question": "Que vérifie la plateforme quand vous tracez une parcelle ?",
                "choix": ["Le chevauchement avec une autre parcelle", "La couleur du sol", "Le prix du jour"],
                "reponse": 0,
            },
        ],
        "references": ["Règlement (UE) 2023/1115 (EUDR)", "https://eur-lex.europa.eu/eli/reg/2023/1115/oj"],
    },
    {
        "code": "karite-qualite",
        "filiere": "karite",
        "theme": "bonnes_pratiques",
        "duree_min": 6,
        "titre": {
            "fr": "Karité : des amandes saines et un beurre de qualité",
            "en": "Shea: healthy kernels and quality butter",
            "fon": "Limú : kwɛ́ɖé ɖagbe lɛ kpo amí ɖagbe kpo",
            "yo": "Òrí: èso tó dára àti bọ́tà òrí tó péye",
        },
        "resume": "Ramassez les fruits tombés, faites bouillir les noix sans tarder, séchez les amandes jusqu'à "
        "7 % d'humidité et évitez les moisissures : elles produisent des aflatoxines, contrôlées à l'export.",
        "resume_local": {
            "langue": "yo",
            "texte": "Ẹ ṣa èso tí ó já sílẹ̀, ẹ sè wọ́n kíákíá, ẹ gbẹ ẹ̀kọ́ èso náà dáadáa, kí ẹ sì yẹra fún "
            "èèbù tí ń mú aflatoxin wá.",
        },
        "sections": [
            {
                "titre": "Collecte et ébullition",
                "texte": "Ramassez les fruits tombés chaque jour, dépulpez-les et faites bouillir les noix dans les "
                "trois jours : cela arrête la germination et limite les moisissures.",
            },
            {
                "titre": "Séchage des amandes",
                "texte": "Séchez les amandes au soleil sur une claie jusqu'à environ 7 % d'humidité. Une amande mal "
                "séchée moisit : les moisissures produisent des aflatoxines.",
            },
            {
                "titre": "Aflatoxines et export",
                "texte": "Les laboratoires mesurent les aflatoxines ; le règlement (UE) 2023/915 fixe des teneurs "
                "maximales (par exemple 4 µg/kg pour la somme des aflatoxines sur plusieurs fruits à coque). Un lot "
                "au-dessus de la limite ouvre une non-conformité.",
            },
        ],
        "quiz": [
            {
                "question": "Dans quel délai faire bouillir les noix de karité ?",
                "choix": ["Dans les 3 jours", "Après un mois", "Jamais"],
                "reponse": 0,
            },
            {
                "question": "Humidité visée pour les amandes ?",
                "choix": ["Environ 7 %", "Environ 30 %", "Environ 50 %"],
                "reponse": 0,
            },
            {
                "question": "Que produisent les moisissures ?",
                "choix": ["Des aflatoxines", "Du sucre", "Rien de grave"],
                "reponse": 0,
            },
            {
                "question": "Quel règlement fixe les teneurs maximales en aflatoxines ?",
                "choix": ["(UE) 2023/915", "(UE) 2023/1115", "Aucun"],
                "reponse": 0,
            },
            {
                "question": "Que se passe-t-il si un lot dépasse la limite ?",
                "choix": ["Une non-conformité est ouverte", "Le prix augmente", "Rien"],
                "reponse": 0,
            },
        ],
        "references": [
            "Règlement (UE) 2023/915 (contaminants)",
            "https://eur-lex.europa.eu/eli/reg/2023/915/oj",
        ],
    },
    {
        "code": "normes-export",
        "filiere": None,
        "theme": "normes_export",
        "duree_min": 7,
        "titre": {
            "fr": "Normes d'export : documents et certifications",
            "en": "Export standards: documents and certifications",
            "fon": "Sɛ́n e ɖo nǔ sà ɖò toxwé lɛ : wěma lɛ",
            "yo": "Ìlànà ọjà òkèèrè: ìwé àti ìwé-ẹ̀rí",
        },
        "resume": "Chaque marché (Union européenne, États-Unis, Asie) demande des documents : certificat d'origine, "
        "certificat phytosanitaire, analyses de laboratoire, et parfois une certification (bio, Fairtrade).",
        "resume_local": {
            "langue": "fon",
            "texte": "Axi ɖokpo ɖokpo ɖó wěma e é byɔ́ lɛ : wěma fí nǔ ɔ gosin é, wěma atínmɛ tɔn, kpo nǔ e "
            "laboratwa ɖe xlɛ́ é kpo.",
        },
        "sections": [
            {
                "titre": "Les documents de base",
                "texte": "Certificat d'origine, certificat phytosanitaire, déclaration de conformité et, pour les "
                "produits équitables, le certificat Fairtrade. TraçaBénin génère des modèles marqués « NON OFFICIEL » "
                "à présenter aux autorités compétentes.",
            },
            {
                "titre": "La check-list par marché",
                "texte": "Sur la page d'un lot, la check-list indique pour chaque marché les exigences remplies et "
                "celles qui manquent. Un exportateur voit d'un coup d'œil les lots prêts et les documents à compléter.",
            },
            {
                "titre": "Certifications",
                "texte": "Une certification suit des étapes : demande, inspection, validation, émission. Elle expire : "
                "la plateforme rappelle son renouvellement 30 jours avant.",
            },
        ],
        "quiz": [
            {
                "question": "Quel document prouve l'origine béninoise du produit ?",
                "choix": ["Le certificat d'origine", "La facture d'électricité", "Le permis de conduire"],
                "reponse": 0,
            },
            {
                "question": "Quand la plateforme rappelle-t-elle un renouvellement ?",
                "choix": ["30 jours avant l'expiration", "Le jour même", "Jamais"],
                "reponse": 0,
            },
            {
                "question": "Les documents générés par TraçaBénin sont-ils officiels ?",
                "choix": [
                    "Non, ce sont des modèles marqués NON OFFICIEL",
                    "Oui, toujours",
                    "Seulement le lundi",
                ],
                "reponse": 0,
            },
            {
                "question": "Où voir les exigences manquantes d'un lot ?",
                "choix": ["Dans la check-list du lot", "Sur la carte météo", "Dans le forum"],
                "reponse": 0,
            },
            {
                "question": "Première étape d'une certification ?",
                "choix": ["La demande", "L'émission", "L'expiration"],
                "reponse": 0,
            },
        ],
        "references": ["Référentiel des normes de la plateforme (page Conformité)"],
    },
    {
        "code": "pesticides-securite",
        "filiere": None,
        "theme": "bonnes_pratiques",
        "duree_min": 5,
        "titre": {
            "fr": "Traiter sans danger : pesticides et protection",
            "en": "Safe spraying: pesticides and protection",
            "fon": "Atínmɛ nǔ lɛ zinzan ɖò ali ɖagbe nu",
            "yo": "Lílo oògùn kòkòrò láìsí ewu",
        },
        "resume": "Lisez l'étiquette, portez gants, masque et bottes, respectez la dose et le délai avant récolte, "
        "et enregistrez chaque traitement : la plateforme vous rappellera la date de récolte autorisée.",
        "resume_local": {
            "langue": "yo",
            "texte": "Ẹ ka àmì orí oògùn, ẹ wọ ìbọ̀wọ́, ìbòjú àti bàtà, ẹ tẹ̀lé ìwọ̀n, kí ẹ sì kọ gbogbo "
            "ìtọ́jú sílẹ̀.",
        },
        "sections": [
            {
                "titre": "Avant de traiter",
                "texte": "Lisez l'étiquette : dose, cultures autorisées, délai avant récolte. N'utilisez que des "
                "produits homologués.",
            },
            {
                "titre": "Pendant le traitement",
                "texte": "Portez gants, masque, lunettes et bottes. Ne traitez pas par grand vent ni avant la pluie. "
                "Ne mangez pas et ne fumez pas pendant l'application.",
            },
            {
                "titre": "Après",
                "texte": "Enregistrez le traitement dans TraçaBénin (produit, dose, date). Un rappel vous est envoyé "
                "la veille de la date de récolte autorisée. Rincez le matériel loin des points d'eau.",
            },
        ],
        "quiz": [
            {
                "question": "Que lire avant de traiter ?",
                "choix": ["L'étiquette du produit", "Le journal", "Rien"],
                "reponse": 0,
            },
            {
                "question": "Quel équipement porter ?",
                "choix": ["Gants, masque, lunettes, bottes", "Aucun", "Seulement un chapeau"],
                "reponse": 0,
            },
            {
                "question": "Quand ne pas traiter ?",
                "choix": ["Par grand vent ou avant la pluie", "Le matin calme", "Par temps sec sans vent"],
                "reponse": 0,
            },
            {
                "question": "Pourquoi enregistrer le traitement ?",
                "choix": [
                    "Pour recevoir le rappel de la date de récolte autorisée",
                    "Pour rien",
                    "Pour le forum",
                ],
                "reponse": 0,
            },
            {
                "question": "Où rincer le matériel ?",
                "choix": ["Loin des points d'eau", "Dans la rivière", "Dans le puits"],
                "reponse": 0,
            },
        ],
        "references": ["Bonnes pratiques phytosanitaires (fiche technique de démonstration)"],
    },
]

RESSOURCES: list[dict] = [
    {
        "code": f"fiche-{m['code']}",
        "titre": f"Fiche technique — {m['titre']['fr']}",
        "type": "fiche_technique",
        "filiere": m["filiere"],
        "module": m["code"],
        "lien": f"/api/v1/formation/ressources/fiche-{m['code']}.pdf",
    }
    for m in MODULES
] + [
    {
        "code": "reg-ue-2023-1115",
        "titre": "Règlement (UE) 2023/1115 — produits sans déforestation (EUDR)",
        "type": "texte_officiel",
        "filiere": "soja",
        "lien": "https://eur-lex.europa.eu/eli/reg/2023/1115/oj",
    },
    {
        "code": "reg-ue-2023-915",
        "titre": "Règlement (UE) 2023/915 — teneurs maximales en contaminants (aflatoxines)",
        "type": "texte_officiel",
        "filiere": None,
        "lien": "https://eur-lex.europa.eu/eli/reg/2023/915/oj",
    },
    {
        "code": "reg-ce-396-2005",
        "titre": "Règlement (CE) n° 396/2005 — limites maximales de résidus de pesticides",
        "type": "texte_officiel",
        "filiere": None,
        "lien": "https://eur-lex.europa.eu/eli/reg/2005/396/oj",
    },
]


def module(code: str) -> dict | None:
    return next((m for m in MODULES if m["code"] == code), None)


def corriger(m: dict, reponses: list[int]) -> tuple[float, list[bool]]:
    """Score = bonnes réponses / nombre de questions ; une réponse manquante compte faux."""
    justes = [i < len(reponses) and reponses[i] == q["reponse"] for i, q in enumerate(m["quiz"])]
    return sum(justes) / len(justes), justes


def reussi(score: float) -> bool:
    return score >= SEUIL_REUSSITE
