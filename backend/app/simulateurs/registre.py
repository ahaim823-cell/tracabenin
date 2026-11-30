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
        "disponible": False,
        "description": "Réflectances générées ; la formule NDVI est réelle.",
    },
    {
        "module": "Météo et indice d'assurance",
        "statut": "SIMULÉ",
        "phase": "P3",
        "disponible": False,
        "description": "Séries de pluie générées.",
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
        "module": "Modèles IA sur données simulées",
        "statut": "DÉMO",
        "phase": "P3",
        "disponible": False,
        "description": "Chaque modèle concerné est marqué DÉMO dans docs/MODELES.md.",
    },
]
