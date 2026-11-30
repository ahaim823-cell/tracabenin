"""Formule 8 : grade A / B / C d'un lot selon des seuils paramétrables par filière.

Format des seuils (stockés dans filiere.seuils_grade) :
    {"A": {"calibre": {"min": 48}, "humidite": {"max": 8}, "defauts": {"max": 5}},
     "B": {"calibre": {"min": 44}, "humidite": {"max": 10}, "defauts": {"max": 10}}}
Un lot obtient le premier grade (A puis B) dont toutes les conditions sont respectées, sinon C.
"""


def respecte(mesures: dict[str, float], conditions: dict[str, dict[str, float]]) -> bool:
    for critere, borne in conditions.items():
        if critere not in mesures:
            return False
        valeur = mesures[critere]
        if "min" in borne and valeur < borne["min"]:
            return False
        if "max" in borne and valeur > borne["max"]:
            return False
    return True


def attribuer_grade(mesures: dict[str, float], seuils: dict[str, dict[str, dict[str, float]]]) -> str:
    for grade in ("A", "B"):
        if grade in seuils and respecte(mesures, seuils[grade]):
            return grade
    return "C"
