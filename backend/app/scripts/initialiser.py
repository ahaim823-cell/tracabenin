"""Initialisation idempotente : filières, paramètres globaux et premier administrateur.

Usage : python -m app.scripts.initialiser
Les valeurs p_f et τ sont des valeurs initiales indicatives, justifiées dans docs/FORMULES.md,
à calibrer avec les coopératives.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.conformite.referentiel import STANDARDS
from app.core.config import parametres
from app.db import FabriqueSession
from app.modeles import Filiere, Organisation, Parametre, PointControle, Standard
from app.services.auth import creer_utilisateur, trouver_par_telephone
from app.services.identite_numerique import creer_did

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

DELAIS_PRODUITS_SECS = {
    # Délai maximal (heures) passé à une étape avant alerte (A5.7) : valeurs initiales à calibrer
    "recolte": 72,
    "collecte": 72,
    "sechage": 240,
    "stockage": 2160,
    "transformation": 168,
    "conditionnement": 72,
    "transport": 48,
    "douane": 120,
    "export": 720,
}
DELAIS_ANANAS = {
    # Produit frais : la chaîne doit être rapide
    "recolte": 24,
    "collecte": 24,
    "stockage": 72,
    "transformation": 48,
    "conditionnement": 24,
    "transport": 24,
    "douane": 48,
    "export": 240,
}

# Traductions fon et yoruba : à faire relire par des locuteurs (voir PROGRESS.md)
FILIERES = [
    {
        "code": "anacarde",
        "code_court": "ACJ",
        "delais_etapes_h": DELAIS_PRODUITS_SECS,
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
        "code_court": "ANA",
        "delais_etapes_h": DELAIS_ANANAS,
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
        "code_court": "SOJ",
        "delais_etapes_h": DELAIS_PRODUITS_SECS,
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
        "code_court": "KAR",
        "delais_etapes_h": DELAIS_PRODUITS_SECS,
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
        {"temperature_max_c": 12, "duree_max_min": 30, "filieres": ["ananas"]},
        "Rupture de la chaîne du froid (ananas)",
    ),
    ("chevauchement_max", 0.05, "Part maximale de recouvrement entre parcelles de producteurs différents"),
    ("seuil_z_rendement", 3, "Seuil |z| d'anomalie de rendement"),
    ("alerte_peremption_jours", 7, "Nombre de jours avant péremption déclenchant une alerte"),
    ("choc_max_g", 4, "Accélération (g) au-delà de laquelle un choc est signalé (capteur SIMULÉ)"),
    ("qr_scans_max_heure", 50, "Nombre de scans d'un même QR par heure au-delà duquel le scan est suspect"),
    ("enchere_pas_fcfa_kg", 5, "Écart minimal entre deux offres d'enchère (FCFA/kg)"),
    (
        "rappel_fenetre_jours",
        120,
        "Rappel : lots d'une même parcelle créés à ± N jours du lot rappelé (même campagne)",
    ),
]

# Points de contrôle (A5.8) : coordonnées approximatives (WGS84), utilisables comme lieu d'événement
POINTS_CONTROLE = [
    ("Port autonome de Cotonou", "port", "Cotonou", 6.3480, 2.4330),
    ("Aéroport international de Cotonou", "aeroport", "Cotonou", 6.3573, 2.3844),
    ("Poste frontière de Sèmè-Kraké", "poste_frontiere", "Sèmè-Podji", 6.3800, 2.7050),
    ("Poste frontière de Hillacondji", "poste_frontiere", "Grand-Popo", 6.2240, 1.6650),
    ("Poste frontière de Malanville", "poste_frontiere", "Malanville", 11.8650, 3.3880),
    ("Poste de pesage de Bohicon", "pesage", "Bohicon", 7.1780, 2.0670),
    ("Poste de pesage de Glazoué", "pesage", "Glazoué", 7.9740, 2.2400),
]


def initialiser(session: Session) -> None:
    for f in FILIERES:
        existante = session.get(Filiere, f["code"])
        if existante is None:
            session.add(Filiere(**f))
        elif not existante.delais_etapes_h:
            existante.delais_etapes_h = f["delais_etapes_h"]
    for cle, valeur, description in PARAMETRES:
        if session.get(Parametre, cle) is None:
            session.add(Parametre(cle=cle, valeur=valeur, description=description))
    # Référentiel de conformité (P4) : mis à jour à chaque initialisation depuis app/conformite/referentiel.py
    for code, std in STANDARDS.items():
        existant = session.get(Standard, code) or Standard(code=code)
        existant.nom, existant.organisme, existant.description = (
            std["nom"],
            std["organisme"],
            std["description"],
        )
        existant.exigences, existant.duree_validite_mois = std["exigences"], std["duree_validite_mois"]
        session.add(existant)
    for nom, type_, commune, lat, lon in POINTS_CONTROLE:
        if session.scalar(select(PointControle).where(PointControle.nom == nom)) is None:
            session.add(
                PointControle(nom=nom, type=type_, commune=commune, geom=f"SRID=4326;POINT({lon} {lat})")
            )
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
        creer_did(session, org)
        creer_utilisateur(session, tel_admin, "Administrateur", "fr", org, ["admin"])
    session.flush()


def main() -> None:
    with FabriqueSession() as session:
        initialiser(session)
        session.commit()
    print("Initialisation terminée")


if __name__ == "__main__":
    main()
