"""Référentiel de conformité : 7 normes, exigences par filière × marché, limites de laboratoire.

SIMPLIFICATION ASSUMÉE (à faire valider par un spécialiste de l'export avant tout usage réel) : chaque norme est
réduite à une liste d'exigences vérifiables automatiquement à partir des données de la plateforme. Les règles
retenues et leurs sources sont résumées dans docs/FORMULES.md (section « Conformité (P4) »).
"""

FILIERES = ("anacarde", "ananas", "soja", "karite")
MARCHES = {"UE": "Union européenne", "USA": "États-Unis", "ASIE": "Asie (Inde, Viêt Nam, Chine)"}

# Exigences élémentaires : code → libellé (le contrôle correspondant est dans app/conformite/checklist.py)
EXIGENCES = {
    "tracabilite_complete": "Traçabilité complète : origine parcellaire connue et chaîne d'événements intègre",
    "geolocalisation_parcelles": "Toutes les parcelles d'origine géolocalisées (polygone)",
    "zero_deforestation": "Aucune déforestation après le 31/12/2020 sur les parcelles d'origine",
    "kyc_producteurs": "Identité des producteurs vérifiée",
    "analyse_residus": "Analyse de résidus de pesticides conforme (≤ LMR)",
    "analyse_aflatoxines": "Analyse d'aflatoxines conforme (≤ teneur maximale)",
    "analyse_humidite": "Humidité conforme (analyse de laboratoire)",
    "delai_avant_recolte": "Délais avant récolte des pesticides respectés",
    "chaine_du_froid": "Chaîne du froid respectée pendant le transport",
    "registre_intrants": "Registre des intrants tenu (activités et traitements saisis)",
    "parcelles_bio": "Parcelles d'origine conduites en agriculture biologique",
    "sans_pesticide_chimique": "Aucun pesticide chimique sur les parcelles d'origine",
    "producteurs_organises": "Producteurs regroupés en coopérative",
    "certificat_bio": "Certificat biologique valide",
    "certificat_fairtrade": "Certificat Fairtrade valide",
    "certificat_globalgap": "Certificat GLOBALG.A.P. valide",
    "certificat_haccp": "Plan HACCP certifié chez un acteur de la chaîne",
    "certificat_iso22000": "Certificat ISO 22000 valide chez un acteur de la chaîne",
}

# Exigence « certificat » → standard dont un certificat valide (émis, non expiré) est demandé
CERTIFICAT_REQUIS = {
    "certificat_bio": "bio",
    "certificat_fairtrade": "fairtrade",
    "certificat_globalgap": "globalgap",
    "certificat_haccp": "haccp",
    "certificat_iso22000": "iso22000",
}


def _partout(obligatoire_ue: bool, obligatoire_usa: bool, obligatoire_asie: bool, codes: list[str]) -> dict:
    return {
        "UE": {"obligatoire": obligatoire_ue, "exigences": codes},
        "USA": {"obligatoire": obligatoire_usa, "exigences": codes},
        "ASIE": {"obligatoire": obligatoire_asie, "exigences": codes},
    }


def _sanitaire_ue(filiere: str) -> dict:
    codes = ["tracabilite_complete", "analyse_residus", "delai_avant_recolte"]
    if filiere in ("anacarde", "soja"):
        codes.append(
            "analyse_aflatoxines"
        )  # fruits à coque et graines oléagineuses : règlement (UE) 2023/915
    if filiere == "ananas":
        codes.append("chaine_du_froid")
    return {"UE": {"obligatoire": True, "exigences": codes}}


STANDARDS = {
    "eudr": {
        "nom": "Règlement européen contre la déforestation (EUDR)",
        "organisme": "Union européenne, règlement (UE) 2023/1115",
        "description": "Diligence raisonnée : produits sans déforestation après le 31/12/2020, parcelles "
        "géolocalisées, légalité. Parmi les quatre filières, seul le soja figure dans le champ du règlement.",
        "duree_validite_mois": 12,
        # Champ d'application : bovins, cacao, café, palmier à huile, caoutchouc, soja, bois → soja seulement ici
        "exigences": {
            "soja": {
                "UE": {
                    "obligatoire": True,
                    "exigences": [
                        "tracabilite_complete",
                        "geolocalisation_parcelles",
                        "zero_deforestation",
                        "kyc_producteurs",
                    ],
                }
            }
        },
    },
    "ue_sanitaire": {
        "nom": "Exigences sanitaires de l'Union européenne",
        "organisme": "Union européenne : règlements (CE) 178/2002, (CE) 396/2005, (UE) 2023/915",
        "description": "Traçabilité un pas en amont / un pas en aval, limites maximales de résidus de pesticides, "
        "teneurs maximales en contaminants (aflatoxines).",
        "duree_validite_mois": 12,
        "exigences": {f: _sanitaire_ue(f) for f in FILIERES},
    },
    "haccp": {
        "nom": "HACCP (analyse des dangers, points critiques)",
        "organisme": "Codex Alimentarius CXC 1-1969 ; FSMA (États-Unis)",
        "description": "Plan de maîtrise sanitaire chez le transformateur ou l'exportateur ; exigé pour le marché "
        "américain (contrôles préventifs FSMA), recommandé ailleurs.",
        "duree_validite_mois": 12,
        "exigences": {
            f: _partout(False, True, False, ["certificat_haccp", "tracabilite_complete"]) for f in FILIERES
        },
    },
    "bio": {
        "nom": "Agriculture biologique",
        "organisme": "Règlement (UE) 2018/848 ; USDA NOP (États-Unis)",
        "description": "Production sans intrants chimiques de synthèse, parcelles converties, certificat délivré "
        "par un organisme agréé. Volontaire.",
        "duree_validite_mois": 12,
        "exigences": {
            f: _partout(
                False,
                False,
                False,
                ["certificat_bio", "parcelles_bio", "sans_pesticide_chimique", "registre_intrants"],
            )
            for f in FILIERES
        },
    },
    "fairtrade": {
        "nom": "Fairtrade (commerce équitable)",
        "organisme": "Fairtrade International / FLOCERT",
        "description": "Prix minimum et prime au producteur, organisation démocratique des producteurs. "
        "Volontaire.",
        "duree_validite_mois": 36,
        "exigences": {
            f: _partout(
                False, False, False, ["certificat_fairtrade", "producteurs_organises", "kyc_producteurs"]
            )
            for f in ("anacarde", "ananas", "karite", "soja")
        },
    },
    "globalgap": {
        "nom": "GLOBALG.A.P. (bonnes pratiques agricoles)",
        "organisme": "FoodPLUS GmbH",
        "description": "Bonnes pratiques agricoles exigées par de nombreux distributeurs européens pour les fruits "
        "frais. Volontaire.",
        "duree_validite_mois": 12,
        "exigences": {
            "ananas": _partout(
                False, False, False, ["certificat_globalgap", "registre_intrants", "delai_avant_recolte"]
            )
        },
    },
    "iso22000": {
        "nom": "ISO 22000 (management de la sécurité des aliments)",
        "organisme": "Organisation internationale de normalisation (ISO)",
        "description": "Système de management de la sécurité des aliments du transformateur. Volontaire.",
        "duree_validite_mois": 36,
        "exigences": {f: _partout(False, False, False, ["certificat_iso22000"]) for f in FILIERES},
    },
}

# Documents d'export attendus par marché (en plus des normes) ; PDF générés par la plateforme (non officiels)
DOCUMENTS = {
    "certificat_origine": "Certificat d'origine",
    "phytosanitaire": "Certificat phytosanitaire",
    "fiche_tracabilite": "Fiche de traçabilité",
    "declaration_conformite": "Déclaration de conformité",
}
DOCUMENTS_PAR_MARCHE = {
    "UE": ["certificat_origine", "phytosanitaire", "fiche_tracabilite", "declaration_conformite"],
    "USA": ["certificat_origine", "phytosanitaire", "fiche_tracabilite"],
    "ASIE": ["certificat_origine", "phytosanitaire"],
}

# Limites des analyses de laboratoire (A8.3). Dépassement = non conforme.
# Aflatoxines totales (B1+B2+G1+G2), µg/kg : règlement (UE) 2023/915, annexe I, fruits à coque et graines
# oléagineuses destinés à la consommation humaine directe = 4,0. Résidus : LMR par défaut 0,01 mg/kg
# (règlement (CE) 396/2005, art. 18) appliquée à la somme des résidus détectés, approche prudente.
# Humidité : valeurs commerciales usuelles par filière (pas de limite réglementaire UE), paramétrables.
LIMITES_LABO = {
    "aflatoxines": {
        "unite": "µg/kg",
        "defaut": 4.0,
        "par_filiere": {},
        "reference": "Règlement (UE) 2023/915, annexe I : aflatoxines totales ≤ 4,0 µg/kg "
        "(fruits à coque et graines oléagineuses, consommation directe)",
    },
    "residus_pesticides": {
        "unite": "mg/kg",
        "defaut": 0.01,
        "par_filiere": {},
        "reference": "Règlement (CE) 396/2005, art. 18 : LMR par défaut 0,01 mg/kg",
    },
    "humidite": {
        "unite": "%",
        "defaut": 10.0,
        "par_filiere": {"anacarde": 10.0, "soja": 13.0, "karite": 8.0, "ananas": 90.0},
        "reference": "Usage commercial (pas de limite réglementaire UE) : noix de cajou brutes ≤ 10 %, soja ≤ 13 %, "
        "amandes de karité ≤ 8 % ; paramétrable",
    },
}


def limite_labo(type_: str, filiere: str) -> tuple[float, str, str]:
    """(limite, unité, référence) pour un type d'analyse et une filière."""
    regle = LIMITES_LABO[type_]
    return regle["par_filiere"].get(filiere, regle["defaut"]), regle["unite"], regle["reference"]


def est_conforme(resultat: float, limite: float) -> bool:
    """Conforme si le résultat ne dépasse pas la limite (borne incluse)."""
    return resultat <= limite


def standards_applicables(filiere: str, marche: str) -> list[tuple[str, dict]]:
    """(code, {obligatoire, exigences}) des normes qui s'appliquent à cette filière sur ce marché."""
    resultat = []
    for code, s in STANDARDS.items():
        regle = s["exigences"].get(filiere, {}).get(marche)
        if regle:
            resultat.append((code, regle))
    return resultat
