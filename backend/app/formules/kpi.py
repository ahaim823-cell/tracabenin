"""Indicateurs clés (A12.6), détaillés dans docs/FORMULES.md, section « Pilotage (P6) ».

Fonctions pures : elles reçoivent des listes déjà extraites de la base, ce qui permet de les tester sur un jeu
calculé à la main. Chaque indicateur vaut None quand il n'y a rien à mesurer (jamais 0 % trompeur).
"""

from datetime import datetime


def taux_conformite(lots_evalues: list[bool]) -> float | None:
    """Taux de conformité = lots conformes / lots évalués.

    Un lot est « évalué » s'il a au moins une analyse de laboratoire ou une non-conformité ; il est « conforme »
    si toutes ses analyses respectent les limites et qu'il n'a aucune non-conformité majeure ou critique."""
    if not lots_evalues:
        return None
    return sum(1 for c in lots_evalues if c) / len(lots_evalues)


def taux_rejet(statuts_transferts: list[str]) -> float | None:
    """Taux de rejet = transferts refusés par le destinataire / transferts conclus (effectifs + refusés).

    Les transferts encore en attente ne comptent pas : ils ne sont ni acceptés ni rejetés."""
    conclus = [s for s in statuts_transferts if s in ("effectif", "refuse")]
    if not conclus:
        return None
    return sum(1 for s in conclus if s == "refuse") / len(conclus)


def temps_moyen_transit_h(trajets: list[tuple[datetime | None, datetime | None]]) -> float | None:
    """Temps moyen de transit (heures) = moyenne de (arrivée − départ) sur les transports livrés.

    Les trajets sans départ ou sans arrivée sont ignorés ; une durée négative est une erreur de saisie."""
    durees = []
    for depart, arrivee in trajets:
        if depart is None or arrivee is None:
            continue
        h = (arrivee - depart).total_seconds() / 3600
        if h < 0:
            raise ValueError("arrivée antérieure au départ")
        durees.append(h)
    if not durees:
        return None
    return sum(durees) / len(durees)


def part_valeur_producteur(ventes: list[tuple[float, float, float]]) -> float | None:
    """Part de valeur captée par le producteur, pondérée par les volumes :

        part = Σ q_i · p_i / Σ q_i · F_i

    q_i : quantité du lot i (kg), p_i : prix payé au producteur (FCFA/kg), F_i : valeur à l'export FOB (FCFA/kg).
    C'est la part de A9.5 (p / F) agrégée sur plusieurs lots sans donner le même poids à un petit lot."""
    denominateur = 0.0
    numerateur = 0.0
    for q, p, f in ventes:
        if q < 0 or p < 0 or f <= 0:
            raise ValueError("quantité ou prix invalide")
        numerateur += q * p
        denominateur += q * f
    if denominateur == 0:
        return None
    return numerateur / denominateur


def variation(actuel: float | None, precedent: float | None) -> float | None:
    """Variation relative entre deux périodes (comparaisons A12.8) : (actuel − précédent) / précédent."""
    if actuel is None or not precedent:
        return None
    return (actuel - precedent) / precedent
