"""Règles métier pures de la phase P1 (sans base de données) : testées unitairement.

- génération du code de lot (A4.1) ;
- fermeture d'un polygone issu d'une « marche » GPS et superficie approchée (A2.2) ;
- fusion / division (SPEC §5.3, A4.4) ;
- péremption et alerte J-7 (A4.8), rappel pesticide J-1 (A3.9) ;
- délais par étape (A5.7) et rupture de la chaîne du froid (SPEC §5.7) ;
- ordre des étapes selon la filière (A5.1) ;
- s_env à partir des pratiques durables (A3.5).
"""

import math
import re
import secrets
from collections.abc import Callable, Iterable, Sequence
from datetime import date, datetime, timedelta

# Alphabet sans caractères ambigus à la lecture d'une étiquette (pas de 0/O, 1/I/L)
ALPHABET_CODE = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
FORMAT_CODE = re.compile(r"^TB-[A-Z]{3}-\d{4}-[2-9A-HJKMNP-Z]{6}$")


def generer_code_lot(
    code_court: str,
    annee: int,
    existe: Callable[[str], bool],
    hasard: Callable[[], str] | None = None,
    essais_max: int = 20,
) -> str:
    """Code TB-<FIL>-<AAAA>-<6 car.> ; on retire au sort en cas de collision (vérifiée par `existe`)."""
    tirer = hasard or (lambda: "".join(secrets.choice(ALPHABET_CODE) for _ in range(6)))
    for _ in range(essais_max):
        code = f"TB-{code_court.upper()}-{annee:04d}-{tirer()}"
        if not existe(code):
            return code
    raise RuntimeError("impossible de générer un code de lot unique")


# --- Géométrie -----------------------------------------------------------------------------------

Point = tuple[float, float]  # (lat, lon)


def fermer_polygone(points: Sequence[Point]) -> list[Point]:
    """Marche GPS : suite de points → anneau fermé (le premier point est répété à la fin)."""
    distincts = []
    for p in points:
        if not distincts or distincts[-1] != tuple(p):
            distincts.append(tuple(p))
    if len(distincts) > 1 and distincts[0] == distincts[-1]:
        distincts.pop()
    if len(distincts) < 3:
        raise ValueError("il faut au moins 3 points distincts pour former une parcelle")
    return [*distincts, distincts[0]]


def superficie_ha_approx(points: Sequence[Point]) -> float:
    """Superficie (ha) par projection équivalente locale + formule du lacet (shoelace).

    x = R·λ·cos(φ_moyen), y = R·φ (R = 6371 km) : précis à mieux que 1 % pour des parcelles agricoles.
    Sert à l'aperçu hors ligne ; la valeur de référence en base est calculée par PostGIS.
    """
    anneau = fermer_polygone(points)
    r_m = 6_371_000.0
    phi_moy = math.radians(sum(p[0] for p in anneau[:-1]) / (len(anneau) - 1))
    xy = [(r_m * math.radians(lon) * math.cos(phi_moy), r_m * math.radians(lat)) for lat, lon in anneau]
    double_aire = sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(xy, xy[1:], strict=False))
    return abs(double_aire) / 2 / 10_000


# --- Fusion et division (SPEC §5.3) ---------------------------------------------------------------


def quantite_fusion(quantites_parents: Iterable[float]) -> float:
    """La quantité de l'enfant d'une fusion est la somme des quantités des parents."""
    qs = list(quantites_parents)
    if len(qs) < 2:
        raise ValueError("une fusion demande au moins 2 lots")
    if any(q <= 0 for q in qs):
        raise ValueError("les lots fusionnés doivent avoir une quantité positive")
    return sum(qs)


def verifier_division(quantite_parent: float, quantites_enfants: Iterable[float]) -> float:
    """Σ enfants ≤ quantité du parent ; renvoie le reste (perte/déchet constaté lors de la division)."""
    qs = list(quantites_enfants)
    if len(qs) < 2:
        raise ValueError("une division produit au moins 2 lots")
    if any(q <= 0 for q in qs):
        raise ValueError("chaque lot issu de la division doit avoir une quantité positive")
    total = sum(qs)
    # Tolérance d'arrondi d'un gramme
    if total > quantite_parent + 1e-3:
        raise ValueError(
            f"la somme des lots ({total} kg) dépasse la quantité du parent ({quantite_parent} kg)"
        )
    return max(0.0, quantite_parent - total)


# --- Dates ---------------------------------------------------------------------------------------


def date_peremption(date_creation: date, duree_conservation_jours: int) -> date:
    return date_creation + timedelta(days=duree_conservation_jours)


def alerte_peremption(peremption: date, aujourd_hui: date, jours_avant: int = 7) -> bool:
    """Vrai à partir de J-7 (inclus) et tant que le lot n'est pas encore périmé (A4.8)."""
    return peremption - timedelta(days=jours_avant) <= aujourd_hui <= peremption


def date_recolte_autorisee(date_traitement: date, delai_avant_recolte_j: int) -> date:
    return date_traitement + timedelta(days=delai_avant_recolte_j)


def date_rappel_pesticide(date_traitement: date, delai_avant_recolte_j: int) -> date:
    """Rappel envoyé la veille (J-1) de la date à partir de laquelle la récolte est autorisée (A3.9)."""
    return date_recolte_autorisee(date_traitement, delai_avant_recolte_j) - timedelta(days=1)


def rappel_du_jour(date_traitement: date, delai_avant_recolte_j: int, aujourd_hui: date) -> bool:
    return date_rappel_pesticide(date_traitement, delai_avant_recolte_j) == aujourd_hui


# --- Chaîne ---------------------------------------------------------------------------------------


def verifier_ordre_etape(etapes_filiere: Sequence[str], etape_courante: str | None, nouvelle: str) -> None:
    """Les étapes suivent l'ordre configuré pour la filière : pas de retour en arrière (A5.1).

    Une étape peut être répétée (deux stockages successifs, par exemple).
    """
    if nouvelle not in etapes_filiere:
        raise ValueError(f"l'étape « {nouvelle} » n'existe pas pour cette filière")
    if etape_courante is None or etape_courante not in etapes_filiere:
        return
    if etapes_filiere.index(nouvelle) < etapes_filiere.index(etape_courante):
        raise ValueError(f"l'étape « {nouvelle} » ne peut pas suivre « {etape_courante} »")


def duree_heures(debut: datetime, fin: datetime) -> float:
    return (fin - debut).total_seconds() / 3600


def depassement_delai(debut: datetime, fin: datetime, delai_max_h: float | None) -> bool:
    """Alerte si la durée de l'étape dépasse le délai maximal paramétré (A5.7). Pas de délai = pas d'alerte."""
    if delai_max_h is None:
        return False
    return duree_heures(debut, fin) > delai_max_h


def periodes_rupture_froid(
    mesures: Iterable[tuple[datetime, float]], temperature_max_c: float, duree_max_min: float
) -> list[tuple[datetime, datetime]]:
    """Périodes où la température dépasse le seuil pendant plus de `duree_max_min` (SPEC §5.7).

    Une période commence à la première mesure > seuil et se termine à la première mesure ≤ seuil suivante
    (ou à la dernière mesure si elle n'est pas terminée).
    """
    triees = sorted(mesures)
    periodes: list[tuple[datetime, datetime]] = []
    debut: datetime | None = None
    dernier: datetime | None = None
    for t, valeur in triees:
        if valeur > temperature_max_c:
            if debut is None:
                debut = t
            dernier = t
        elif debut is not None:
            if (t - debut).total_seconds() / 60 > duree_max_min:
                periodes.append((debut, t))
            debut = None
    if debut is not None and dernier is not None and (dernier - debut).total_seconds() / 60 > duree_max_min:
        periodes.append((debut, dernier))
    return periodes


# --- Environnement --------------------------------------------------------------------------------

PRATIQUES_DURABLES = (
    "compost",
    "agroforesterie",
    "rotation",
    "paillage",
    "lutte_biologique",
    "zero_brulis",
    "haie_vive",
    "economie_eau",
)
NB_PRATIQUES_POUR_SCORE_MAX = 3


def s_env_pratiques(pratiques: Iterable[str], pesticides_chimiques: int = 0) -> float:
    """Composante s_env du score de conformité (A3.5), dans [0, 1].

    s_env = min(1, nb de pratiques durables distinctes / 3) − 0,1 × nb de traitements chimiques, borné à [0, 1].
    Convention simple et explicable, documentée dans docs/FORMULES.md (à calibrer).
    """
    distinctes = {p for p in pratiques if p in PRATIQUES_DURABLES}
    brut = min(1.0, len(distinctes) / NB_PRATIQUES_POUR_SCORE_MAX) - 0.1 * pesticides_chimiques
    return max(0.0, min(1.0, brut))
