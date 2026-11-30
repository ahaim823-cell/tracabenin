"""Initialisation idempotente : filières, paramètres globaux et premier administrateur.

Usage : python -m app.scripts.initialiser
Les valeurs p_f et τ sont des valeurs initiales indicatives, justifiées dans docs/FORMULES.md,
à calibrer avec les coopératives.
"""

from sqlalchemy.orm import Session

from app.core.config import parametres
from app.db import FabriqueSession
from app.modeles import Filiere, Organisation, Parametre
from app.services.auth import creer_utilisateur, trouver_par_telephone

ETAPES_COMPLETES = [
    "recolte",
    "collecte",
    "sechage",
    "stockage",
    "transformation",
    "conditionnement",
    "transport",
    "douane",
    "export",
]

# Traductions fon et yoruba : à faire relire par des locuteurs (voir PROGRESS.md)
FILIERES = [
    {
        "code": "anacarde",
        "nom_i18n": {"fr": "Anacarde", "en": "Cashew", "fon": "Akajú", "yo": "Kaṣú"},
        "perte_normale_pf": 0.05,
        "seuil_tau": 0.05,
        "etapes": ETAPES_COMPLETES,
        "champs_specifiques": {
            "kor_lbs": "Rendement à l'amande (KOR, lbs/80 kg)",
            "nombre_noix_kg": "Grainage",
        },
        "seuils_grade": {
            "A": {"calibre": {"min": 48}, "humidite": {"max": 8}, "defauts": {"max": 5}},
            "B": {"calibre": {"min": 44}, "humidite": {"max": 10}, "defauts": {"max": 10}},
        },
        "duree_conservation_jours": 365,
    },
    {
        "code": "ananas",
        "nom_i18n": {"fr": "Ananas", "en": "Pineapple", "fon": "Ananá", "yo": "Ọ̀pẹ̀ òyìnbó"},
        "perte_normale_pf": 0.10,
        "seuil_tau": 0.07,
        "etapes": [
            "recolte",
            "collecte",
            "stockage",
            "transformation",
            "conditionnement",
            "transport",
            "douane",
            "export",
        ],
        "champs_specifiques": {"variete": "Pain de sucre / Cayenne lisse", "brix": "Taux de sucre (°Brix)"},
        "seuils_grade": {
            "A": {"calibre": {"min": 1.5}, "brix": {"min": 13}, "defauts": {"max": 5}},
            "B": {"calibre": {"min": 1.0}, "brix": {"min": 12}, "defauts": {"max": 10}},
        },
        "duree_conservation_jours": 14,
    },
    {
        "code": "soja",
        "nom_i18n": {"fr": "Soja", "en": "Soybean", "fon": "Sojá", "yo": "Ẹ̀wà sóyà"},
        "perte_normale_pf": 0.03,
        "seuil_tau": 0.04,
        "etapes": ETAPES_COMPLETES,
        "champs_specifiques": {"impuretes": "Impuretés (%)", "grains_casses": "Grains cassés (%)"},
        "seuils_grade": {
            "A": {"humidite": {"max": 13}, "defauts": {"max": 2}},
            "B": {"humidite": {"max": 14}, "defauts": {"max": 5}},
        },
        "duree_conservation_jours": 365,
    },
    {
        "code": "karite",
        "nom_i18n": {"fr": "Karité", "en": "Shea", "fon": "Limú", "yo": "Òrí"},
        "perte_normale_pf": 0.08,
        "seuil_tau": 0.05,
        "etapes": ETAPES_COMPLETES,
        "champs_specifiques": {"matiere_grasse": "Teneur en matière grasse (%)", "acidite": "Acidité (%)"},
        "seuils_grade": {
            "A": {"humidite": {"max": 7}, "defauts": {"max": 5}, "matiere_grasse": {"min": 45}},
            "B": {"humidite": {"max": 10}, "defauts": {"max": 10}, "matiere_grasse": {"min": 40}},
        },
        "duree_conservation_jours": 270,
    },
]

PARAMETRES = [
    ("deviation_itineraire_km", 5, "D : distance maximale au trajet prévu avant alerte (km)"),
    (
        "chaine_froid",
        {"temperature_max_c": 12, "duree_max_min": 30},
        "Rupture de la chaîne du froid (ananas)",
    ),
    ("chevauchement_max", 0.05, "Part maximale de recouvrement entre parcelles de producteurs différents"),
    ("seuil_z_rendement", 3, "Seuil |z| d'anomalie de rendement"),
]


def initialiser(session: Session) -> None:
    for f in FILIERES:
        if session.get(Filiere, f["code"]) is None:
            session.add(Filiere(**f))
    for cle, valeur, description in PARAMETRES:
        if session.get(Parametre, cle) is None:
            session.add(Parametre(cle=cle, valeur=valeur, description=description))
    tel_admin = parametres().admin_telephone
    if tel_admin and trouver_par_telephone(session, tel_admin) is None:
        org = Organisation(
            type_acteur="institution",
            nom="Administration TraçaBénin",
            commune="Cotonou",
            departement="Littoral",
            profil_public={},
            kyc_statut="verifie",
        )
        session.add(org)
        session.flush()
        creer_utilisateur(session, tel_admin, "Administrateur", "fr", org, ["admin"])
    session.flush()


def main() -> None:
    with FabriqueSession() as session:
        initialiser(session)
        session.commit()
    print("Initialisation terminée")


if __name__ == "__main__":
    main()
