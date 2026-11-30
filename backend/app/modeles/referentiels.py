"""Valeurs de référence (types d'acteurs, rôles, langues). Chaînes simples pour rester extensible."""

TYPES_ACTEUR = (
    "producteur",
    "cooperative",
    "transformateur",
    "transporteur",
    "exportateur",
    "laboratoire",
    "certificateur",
    "acheteur",
    "banque",
    "institution",
)

ROLES = (
    "producteur",
    "agent_terrain",
    "gestionnaire_org",
    "validateur",
    "auditeur",
    "financeur",
    "acheteur",
    "admin",
)

LANGUES = ("fr", "en", "fon", "yo")

STATUTS_KYC = ("en_attente", "verifie", "rejete")

# Rôle attribué par défaut au créateur d'une organisation, selon son type
ROLE_PAR_DEFAUT = {
    "producteur": "producteur",
    "cooperative": "gestionnaire_org",
    "transformateur": "gestionnaire_org",
    "transporteur": "gestionnaire_org",
    "exportateur": "gestionnaire_org",
    "laboratoire": "validateur",
    "certificateur": "validateur",
    "acheteur": "acheteur",
    "banque": "financeur",
    "institution": "auditeur",
}
