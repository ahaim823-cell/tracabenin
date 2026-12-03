"""Registre honnête des modules simulés ou de démonstration (CLAUDE.md règle n° 4, A16.8).

statut : "SIMULÉ" (intégration externe remplacée) ou "DÉMO" (modèle entraîné sur données simulées).
disponible : False tant que la phase correspondante n'est pas livrée.
"""

MODULES = [
    {
        "module": "SMS / OTP",
        "statut": "SIMULÉ",
        "phase": "P0",
        "disponible": True,
        "description": "Les SMS (dont les codes OTP) sont enregistrés en base, jamais envoyés à un opérateur.",
    },
    {
        "module": "WhatsApp, e-mail",
        "statut": "SIMULÉ",
        "phase": "P6",
        "disponible": True,
        "description": "Canaux choisis par l'utilisateur : chaque envoi est inscrit au journal d'envoi (statut "
        "« simule », destinataire masqué) mais aucun message n'est réellement envoyé. Le Web Push, lui, est réel.",
    },
    {
        "module": "Mobile money MTN / Moov / Celtiis, virements",
        "statut": "SIMULÉ",
        "phase": "P5",
        "disponible": True,
        "description": "Paiements fictifs : statuts en attente / succès / échec, notification de l'« opérateur » "
        "signée (HMAC-SHA256) et traitée comme un vrai webhook ; aucun argent ne circule.",
    },
    {
        "module": "Imagerie satellite Sentinel (NDVI, déforestation)",
        "statut": "SIMULÉ",
        "phase": "P3",
        "disponible": True,
        "description": "Réflectances rouge / proche infrarouge générées par parcelle (scénarios du seed : normal, "
        "déboisement après 2020, stress hydrique) ; la formule NDVI et les règles EUDR / stress sont réelles.",
    },
    {
        "module": "Météo et indice d'assurance",
        "statut": "SIMULÉ",
        "phase": "P3",
        "disponible": True,
        "description": "Météo par commune (30 jours passés, 7 jours prévus) générée selon la zone climatique ; "
        "alertes réelles sur ces données. Assurance indicielle (P5) : pluie cumulée calculée sur cette météo "
        "SIMULÉE ; déclenchement et versement de l'indemnité réels dans la plateforme (versement SIMULÉ).",
    },
    {
        "module": "Capteurs IoT et GPS de transport",
        "statut": "SIMULÉ",
        "phase": "P1",
        "disponible": True,
        "description": "Température, humidité, chocs, ouverture et trajets générés par le simulateur "
        "(POST /simulateurs/transports/{id}/trajet) ; aucun capteur ni GPS réel n'est connecté.",
    },
    {
        "module": "Signatures des transferts",
        "statut": "SIMULÉ",
        "phase": "P1",
        "disponible": True,
        "description": "Les signatures ECDSA sont réelles et vérifiables, mais les clés des acteurs sont "
        "conservées (chiffrées) par le serveur au lieu d'un portefeuille personnel.",
    },
    {
        "module": "Paiements du séquestre",
        "statut": "SIMULÉ",
        "phase": "P2",
        "disponible": True,
        "description": "Le contrat Sequestre est réel et testé ; les montants sont en monnaie de test du réseau local "
        "(1 FCFA représenté par 1 gwei). En production, les fonds viendraient du mobile money ou d'un virement.",
    },
    {
        "module": "Laboratoires d'analyse",
        "statut": "SIMULÉ",
        "phase": "P4",
        "disponible": True,
        "description": "Laboratoire fictif de démonstration : résultats déterministes (POST /simulateurs/laboratoire), "
        "marqués [SIMULÉ]. La saisie par un vrai laboratoire et la comparaison aux limites UE sont réelles.",
    },
    {
        "module": "Documents d'export",
        "statut": "SIMULÉ",
        "phase": "P4",
        "disponible": True,
        "description": "PDF de démonstration (certificat d'origine, phytosanitaire, fiche de traçabilité, "
        "déclaration de conformité, certificats) portant la mention « non officiel » ; empreinte ancrée et QR réels.",
    },
    {
        "module": "USSD / SMS opérateur (*123#)",
        "statut": "SIMULÉ",
        "phase": "P7",
        "disponible": True,
        "description": "Écran « Téléphone basique » : menu *123# et SMS entrants (RECOLTE <parcelle> <kg>) avec le numéro "
        "du compte connecté ; la récolte est réellement enregistrée (canal ussd / sms) mais aucun opérateur n'est "
        "connecté. L'entrée passerelle /ussd/passerelle (secret partagé) est prête pour un agrégateur, jamais testée "
        "avec un opérateur réel.",
    },
    {
        "module": "Consensus multi-nœuds",
        "statut": "SIMULÉ",
        "phase": "P2",
        "disponible": True,
        "description": "Un seul nœud Hardhat : le consortium (coopératives, ministère, laboratoires) est représenté par "
        "des comptes validateurs inscrits dans le contrat Gouvernance (quorum), pas par des nœuds réels.",
    },
    {
        "module": "Vision ananas / soja / karité",
        "statut": "DÉMO",
        "phase": "P3",
        "disponible": True,
        "description": "Pas de jeu d'images public pour ces filières : modèle entraîné sur des images générées, "
        "sans valeur sur de vraies photos. L'anacarde (amandes et feuilles) utilise des jeux publics réels.",
    },
    {
        "module": "Humidité et calibre estimés",
        "statut": "DÉMO",
        "phase": "P3",
        "disponible": True,
        "description": "Sans mesure saisie : humidité = capteur SIMULÉ converti par régression ; KOR estimé "
        "d'après la classe d'amande. Une mesure saisie remplace toujours l'estimation.",
    },
    {
        "module": "Prévisions de prix et de rendement",
        "statut": "DÉMO",
        "phase": "P3",
        "disponible": True,
        "description": "SARIMA / ARIMA réels (statsmodels) sur des séries de prix et de rendement SIMULÉES "
        "(aucune série publique fiable téléchargeable).",
    },
    {
        "module": "Score de crédit alternatif",
        "statut": "DÉMO",
        "phase": "P3",
        "disponible": True,
        "description": "Régression logistique entraînée sur 4 000 producteurs simulés ; formule exacte, "
        "variables influentes affichées.",
    },
    {
        "module": "Prix de référence bord-champ",
        "statut": "DÉMO",
        "phase": "P5",
        "disponible": True,
        "description": "Séries mensuelles SIMULÉES (aucune série publique fiable téléchargeable) ; les prix observés "
        "sur la plateforme (contrats signés) sont réels.",
    },
    {
        "module": "Programmes de subvention",
        "statut": "DÉMO",
        "phase": "P5",
        "disponible": True,
        "description": "Deux programmes fictifs ; le contrôle d'éligibilité et le versement (SIMULÉ) sont réels.",
    },
    {
        "module": "Notifications SMS",
        "statut": "SIMULÉ",
        "phase": "P4",
        "disponible": True,
        "description": "Rappels de produits et expirations de certificats : notification dans l'application (réelle) "
        "et SMS enregistré dans la boîte d'envoi simulée.",
    },
    {
        "module": "Pays du scan (géolocalisation IP)",
        "statut": "SIMULÉ",
        "phase": "P4",
        "disponible": True,
        "description": "Pas de base GeoIP embarquée : le pays est lu dans un en-tête posé par le serveur frontal "
        "(X-Pays-Client ou CF-IPCountry). Sans cet en-tête, la règle « pays incohérent » ne s'applique pas.",
    },
    {
        "module": "Référentiel de conformité",
        "statut": "DÉMO",
        "phase": "P4",
        "disponible": True,
        "description": "Sept normes réduites à des exigences vérifiables automatiquement (simplification documentée "
        "dans docs/FORMULES.md) ; à faire valider par un spécialiste de l'export.",
    },
    {
        "module": "Tâches planifiées (alertes quotidiennes, rapports hebdomadaires)",
        "statut": "SIMULÉ",
        "phase": "P6",
        "disponible": True,
        "description": "Pas de planificateur en démonstration : les 5 règles d'alerte et l'envoi des rapports "
        "planifiés se déclenchent par l'API ou un bouton de l'administration ; les règles et notifications sont réelles.",
    },
    {
        "module": "Audio des formations en fon et en yoruba",
        "statut": "SIMULÉ",
        "phase": "P6",
        "disponible": True,
        "description": "L'audio français est une synthèse vocale du texte. L'audio fon / yoruba est lu par une voix de "
        "synthèse française en attendant l'enregistrement par un locuteur natif ; les textes fon et yoruba sont "
        "provisoires, à faire relire.",
    },
    {
        "module": "Messages audio des 10 écrans clés en fon et en yoruba",
        "statut": "SIMULÉ",
        "phase": "P7",
        "disponible": True,
        "description": "Fichiers préenregistrés lus par une voix de synthèse française (texte fon / yoruba provisoire, "
        "à faire relire et enregistrer par des locuteurs natifs). La saisie vocale en français utilise la "
        "reconnaissance réelle du navigateur (Chrome, Edge, Android).",
    },
    {
        "module": "Jumeau numérique : positions entre deux relevés GPS",
        "statut": "SIMULÉ",
        "phase": "P7",
        "disponible": True,
        "description": "La carte anime les camions par interpolation entre la dernière position GPS reçue et la "
        "destination ; les traces GPS des transports du seed sont elles-mêmes simulées.",
    },
    {
        "module": "Seed final (≈ 1 000 lots, campagne 2025, transports en cours)",
        "statut": "DÉMO",
        "phase": "P7",
        "disponible": True,
        "description": "Données fictives générées (graines fixes) : 200 producteurs, 400 parcelles, ≈ 1 000 lots, "
        "34 fraudes injectées avec vérité terrain, 8 transports en route.",
    },
]
