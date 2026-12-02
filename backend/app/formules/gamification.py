"""Badges, niveaux de réputation (A19.5) et label « Made in Bénin certifié » (A19.6).

Règles simples et publiques (docs/FORMULES.md) : chaque badge a une condition vérifiable sur l'historique du
producteur et rapporte des points ; le niveau dépend du total de points.
"""

# code → (condition sur les statistiques, points, libellé)
BADGES: dict[str, dict] = {
    "premier_lot": {"points": 10, "libelle": "Premier lot tracé", "condition": "au moins 1 lot créé"},
    "tracabilite_complete": {
        "points": 40,
        "libelle": "Traçabilité complète",
        "condition": "au moins 5 lots dont la chaîne est ancrée sur la blockchain",
    },
    "producteur_forme": {"points": 30, "libelle": "Producteur formé", "condition": "au moins 1 attestation"},
    "expert_forme": {"points": 60, "libelle": "Expert formé", "condition": "au moins 4 attestations"},
    "zero_deforestation": {
        "points": 50,
        "libelle": "Zéro déforestation",
        "condition": "toutes les parcelles (au moins 1) conformes EUDR",
    },
    "qualite_a": {"points": 40, "libelle": "Qualité A", "condition": "au moins 3 lots de grade A"},
    "conforme": {"points": 80, "libelle": "Producteur conforme", "condition": "score de conformité C ≥ 0,8"},
    "partenaire_fiable": {
        "points": 50,
        "libelle": "Partenaire fiable",
        "condition": "au moins 3 contrats payés",
    },
}

# Seuils de points (inclus) des niveaux, du plus haut au plus bas
NIVEAUX: list[tuple[int, str]] = [(300, "or"), (150, "argent"), (50, "bronze"), (0, "debutant")]

SEUIL_LABEL = 0.8


def badges_obtenus(stats: dict) -> list[str]:
    """Badges dont la condition est remplie. `stats` : nb_lots, nb_lots_ancres, nb_attestations,
    nb_parcelles, parcelles_conformes (toutes conformes EUDR), nb_lots_grade_a, score_c, nb_contrats_payes."""
    obtenus = []
    if stats.get("nb_lots", 0) >= 1:
        obtenus.append("premier_lot")
    if stats.get("nb_lots_ancres", 0) >= 5:
        obtenus.append("tracabilite_complete")
    if stats.get("nb_attestations", 0) >= 1:
        obtenus.append("producteur_forme")
    if stats.get("nb_attestations", 0) >= 4:
        obtenus.append("expert_forme")
    if stats.get("nb_parcelles", 0) >= 1 and stats.get("parcelles_conformes", False):
        obtenus.append("zero_deforestation")
    if stats.get("nb_lots_grade_a", 0) >= 3:
        obtenus.append("qualite_a")
    if (stats.get("score_c") or 0) >= SEUIL_LABEL:
        obtenus.append("conforme")
    if stats.get("nb_contrats_payes", 0) >= 3:
        obtenus.append("partenaire_fiable")
    return obtenus


def points(badges: list[str]) -> int:
    return sum(BADGES[b]["points"] for b in badges)


def niveau(total_points: int) -> str:
    for seuil, nom in NIVEAUX:
        if total_points >= seuil:
            return nom
    raise ValueError("points négatifs")


def prochain_niveau(total_points: int) -> tuple[str, int] | None:
    """(niveau suivant, points manquants) ; None au niveau maximal."""
    for seuil, nom in reversed(NIVEAUX):
        if seuil > total_points:
            return nom, seuil - total_points
    return None


def label_made_in_benin(score_c: float | None, chaine_verifiee: bool) -> bool:
    """Label « Made in Bénin certifié » : C ≥ 0,8 ET chaîne de traçabilité vérifiée (A19.6)."""
    return score_c is not None and score_c >= SEUIL_LABEL and chaine_verifiee
