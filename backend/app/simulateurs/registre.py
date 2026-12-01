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
        "disponible": False,
        "description": "Messages journalisés, non envoyés.",
    },
    {
        "module": "Mobile money MTN / Moov / Celtiis, virements",
        "statut": "SIMULÉ",
        "phase": "P5",
        "disponible": False,
        "description": "Paiements fictifs avec statuts et webhook simulés.",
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
        "alertes réelles sur ces données. Indice d'assurance : P5.",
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
        "(branchement au mobile money en P5).",
    },
    {
        "module": "Laboratoires d'analyse",
        "statut": "SIMULÉ",
        "phase": "P4",
        "disponible": False,
        "description": "Résultats d'analyses fictifs.",
    },
    {
        "module": "Documents d'export",
        "statut": "SIMULÉ",
        "phase": "P4",
        "disponible": False,
        "description": "Documents de démonstration, sans valeur officielle.",
    },
    {
        "module": "USSD opérateur",
        "statut": "SIMULÉ",
        "phase": "P7",
        "disponible": False,
        "description": "Simulateur de téléphone basique dans le navigateur.",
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
]
