"""Formule 7 : score de crédit alternatif. p = 1 / (1 + exp(−(β0 + Σ β_j · x_j)))."""

import math
from collections.abc import Sequence


def score_credit(beta0: float, betas: Sequence[float], x: Sequence[float]) -> float:
    if len(betas) != len(x):
        raise ValueError("β et x doivent avoir la même longueur")
    z = beta0 + sum(b * xi for b, xi in zip(betas, x, strict=True))
    # Forme numériquement stable de la sigmoïde (évite exp() d'un très grand nombre)
    if z >= 0:
        return 1.0 / (1.0 + math.exp(-z))
    ez = math.exp(z)
    return ez / (1.0 + ez)
