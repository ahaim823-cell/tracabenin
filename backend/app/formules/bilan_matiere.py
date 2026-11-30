"""Formule 3 : bilan matière d'un lot.

écart = (Σ entrées − Σ sorties) / Σ entrées
Anomalie si |écart − p_f| > τ
"""

from collections.abc import Iterable


def ecart_bilan(entrees: Iterable[float], sorties: Iterable[float]) -> float:
    total_entrees = sum(entrees)
    if total_entrees <= 0:
        raise ValueError("Σ entrées doit être strictement positive")
    return (total_entrees - sum(sorties)) / total_entrees


def est_anomalie_bilan(ecart: float, perte_normale_pf: float, seuil_tau: float) -> bool:
    return abs(ecart - perte_normale_pf) > seuil_tau


def sorties_superieures_aux_entrees(ecart: float) -> bool:
    """Règle complémentaire (SPEC §5.4) : plus de sorties que d'entrées est toujours suspect."""
    return ecart < 0
