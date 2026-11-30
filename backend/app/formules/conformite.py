"""Formule 6 : score de conformité du producteur. C = Σ w_i · s_i, s_i dans [0, 1]."""

POIDS: dict[str, float] = {
    "documents": 0.25,
    "tracabilite": 0.25,
    "qualite": 0.20,
    "environnement": 0.15,
    "livraison": 0.15,
}


def score_conformite(termes: dict[str, float]) -> tuple[float, dict[str, float]]:
    """Renvoie (C, contributions w_i·s_i) ; les contributions sont affichées à l'utilisateur."""
    if set(termes) != set(POIDS):
        raise ValueError(f"termes attendus : {sorted(POIDS)}")
    contributions: dict[str, float] = {}
    for nom, s in termes.items():
        if not 0.0 <= s <= 1.0:
            raise ValueError(f"s_{nom} = {s} hors de [0, 1]")
        contributions[nom] = POIDS[nom] * s
    return sum(contributions.values()), contributions
