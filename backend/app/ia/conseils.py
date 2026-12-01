"""Conseils agronomiques par règles (A7.d3) : pas d'IA générative, chaque conseil cite la règle qui l'a produit.

Une règle s'applique si la filière correspond (« * » = toutes), si le mois est dans sa période (None = toute
l'année) et si sa condition est vraie dans le contexte (None = sans condition).
Contexte : {"alertes": ["forte_pluie", ...], "stress_hydrique": bool, "mode": "bio"|..., "statut_eudr": str}.
Les contenus sont des bonnes pratiques générales, à faire valider par les conseillers agricoles (ATDA/INRAB).
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Regle:
    code: str
    filiere: str
    mois: frozenset[int] | None
    condition: str | None
    titre: str
    conseil: str


def _m(*mois: int) -> frozenset[int]:
    return frozenset(mois)


REGLES = [
    # --- Anacarde ---
    Regle("ACJ-PAREFEU", "anacarde", _m(11, 12, 1), None, "Pare-feu",
          "Désherbez sous les arbres et ouvrez un pare-feu de 5 m autour du verger avant les feux de saison sèche."),
    Regle("ACJ-RAMASSAGE", "anacarde", _m(2, 3, 4, 5), None, "Ramassage des noix",
          "Ramassez les noix tombées tous les 2 à 3 jours, séparez la pomme et séchez les noix au soleil sur bâche "
          "2 à 3 jours, jusqu'à 8 % d'humidité (condition du grade A)."),
    Regle("ACJ-STOCK-PLUIE", "anacarde", _m(2, 3, 4, 5, 6), "forte_pluie", "Stockage à l'abri",
          "Fortes pluies annoncées : rentrez les noix en sacs de jute sur palettes, dans un magasin aéré, pour éviter "
          "les moisissures."),
    Regle("ACJ-TAILLE", "anacarde", _m(6, 7, 8), None, "Taille sanitaire",
          "Après la campagne, taillez les branches mortes ou malades et brûlez-les hors du verger (anthracnose)."),
    # --- Ananas ---
    Regle("ANA-TIF", "ananas", None, None, "Induction florale",
          "Réalisez le traitement d'induction florale 10 à 12 mois après la plantation pour grouper la récolte."),
    Regle("ANA-FROID", "ananas", None, None, "Chaîne du froid",
          "Récoltez aux heures fraîches et gardez les fruits sous 12 °C pendant le transport vers l'export."),
    Regle("ANA-SECHERESSE", "ananas", None, "secheresse", "Irrigation d'appoint",
          "Pluies insuffisantes : paillez les lignes et prévoyez une irrigation d'appoint (environ 20 m³/ha par apport)."),
    # --- Soja ---
    Regle("SOJ-SEMIS", "soja", _m(5, 6, 7), None, "Semis",
          "Semez après une pluie utile de 20 mm, en lignes espacées de 40 cm, avec des semences inoculées (rhizobium)."),
    Regle("SOJ-RECOLTE", "soja", _m(9, 10, 11), None, "Récolte et séchage",
          "Récoltez quand 95 % des gousses sont brunes ; séchez jusqu'à 13 % d'humidité et vannez pour ôter les "
          "impuretés (grade A : défauts ≤ 2 %)."),
    # --- Karité ---
    Regle("KAR-RAMASSAGE", "karite", _m(5, 6, 7, 8), None, "Ramassage des noix",
          "Ramassez les fruits chaque jour, dépulpez-les vite : une noix laissée plus de 3 jours au sol germe ou moisit."),
    Regle("KAR-SECHAGE", "karite", _m(6, 7, 8, 9), None, "Séchage des amandes",
          "Bouillez puis séchez les amandes jusqu'à 7 % d'humidité, à l'abri de la fumée (acidité du beurre)."),
    Regle("KAR-PAREFEU", "karite", _m(11, 12, 1, 2), None, "Protection du parc",
          "Protégez les jeunes karités des feux de brousse : pare-feu et désherbage autour des pieds."),
    # --- Toutes filières ---
    Regle("TOUS-STRESS", "*", None, "stress_hydrique", "Stress hydrique",
          "La végétation de la parcelle a reculé de plus de 20 % en 30 jours : paillez, arrosez si possible et "
          "vérifiez l'état des plants sur place."),
    Regle("TOUS-CHALEUR", "*", None, "chaleur", "Chaleur extrême",
          "Travaillez aux heures fraîches et gardez les récoltes à l'ombre : la chaleur dégrade la qualité."),
    Regle("TOUS-BIO", "*", None, "bio", "Agriculture biologique",
          "Parcelle bio ou en conversion : aucun pesticide de synthèse ; utilisez des extraits de neem ou la lutte "
          "biologique et notez chaque traitement."),
    Regle("TOUS-EUDR", "*", None, "deforestation", "Déforestation",
          "La parcelle a perdu son couvert forestier depuis 2020 : ses produits ne sont pas exportables vers l'UE "
          "(EUDR). Contactez votre coopérative pour un plan d'agroforesterie."),
]  # fmt: skip


def conditions_vraies(contexte: dict) -> set[str]:
    vraies = set(contexte.get("alertes", []))
    if contexte.get("stress_hydrique"):
        vraies.add("stress_hydrique")
    if contexte.get("mode") in ("bio", "conversion_bio"):
        vraies.add("bio")
    if contexte.get("statut_eudr") == "non_conforme":
        vraies.add("deforestation")
    return vraies


def conseils(filiere: str, mois: int, contexte: dict | None = None) -> list[dict]:
    vraies = conditions_vraies(contexte or {})
    resultat = []
    for r in REGLES:
        if r.filiere not in ("*", filiere):
            continue
        if r.mois is not None and mois not in r.mois:
            continue
        if r.condition is not None and r.condition not in vraies:
            continue
        resultat.append({"regle": r.code, "titre": r.titre, "conseil": r.conseil, "condition": r.condition})
    # Les conseils déclenchés par une condition (alerte) passent en premier
    return sorted(resultat, key=lambda c: c["condition"] is None)
