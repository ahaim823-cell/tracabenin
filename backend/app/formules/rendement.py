"""Formule 4 : anomalie de rendement.

y = quantité récoltée / superficie
z = (y − μ_(f,r)) / σ_(f,r)
Anomalie si |z| > 3. (Complément Isolation Forest : module IA, phase P3.)
"""

import math
from collections.abc import Sequence

SEUIL_Z = 3.0


def rendement(quantite_kg: float, superficie_ha: float) -> float:
    if superficie_ha <= 0:
        raise ValueError("superficie strictement positive requise")
    return quantite_kg / superficie_ha


def moyenne_ecart_type(valeurs: Sequence[float]) -> tuple[float, float]:
    """μ et σ (écart-type d'échantillon, ddof = 1) d'une série de rendements."""
    n = len(valeurs)
    if n < 2:
        raise ValueError("au moins 2 valeurs nécessaires")
    mu = sum(valeurs) / n
    sigma = math.sqrt(sum((v - mu) ** 2 for v in valeurs) / (n - 1))
    return mu, sigma


def score_z(y: float, mu: float, sigma: float) -> float:
    if sigma <= 0:
        raise ValueError("σ doit être strictement positif")
    return (y - mu) / sigma


def est_anomalie_rendement(z: float, seuil: float = SEUIL_Z) -> bool:
    return abs(z) > seuil
