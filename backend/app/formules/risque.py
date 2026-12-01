"""Scores d'anomalie et de risque (P3, A7.c5). Tous les scores sont dans [0, 1].

Score d'une anomalie : distance relative au seuil de la règle, bornée à 1.
    s = min(1, mesure / (2 × seuil)) : vaut 0,5 au seuil exact et 1 à deux fois le seuil.
Score de risque d'un lot ou d'un acteur, à partir des scores s_k de ses anomalies ouvertes ou confirmées :
    R = 1 − Π (1 − s_k)        (probabilité qu'au moins un signal soit fondé, signaux supposés indépendants)
Sans anomalie, R = 0 ; R augmente avec chaque signal et ne dépasse jamais 1.
"""

from collections.abc import Iterable


def score_seuil(mesure: float, seuil: float) -> float:
    if seuil <= 0:
        raise ValueError("seuil strictement positif requis")
    return max(0.0, min(1.0, abs(mesure) / (2 * seuil)))


def score_risque(scores: Iterable[float]) -> float:
    produit = 1.0
    for s in scores:
        if not 0.0 <= s <= 1.0:
            raise ValueError(f"score {s} hors de [0, 1]")
        produit *= 1.0 - s
    return 1.0 - produit
