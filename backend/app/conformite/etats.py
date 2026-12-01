"""Workflow d'audit d'une certification (A8.6) : machine à états, transitions illégales refusées.

demandee --inspecter--> inspection --valider--> validee --emettre--> emise
inspection --refuser--> refusee
emise --suspendre--> suspendue --retablir--> emise
emise --expirer--> expiree   (automatique, à la date d'expiration)
"""

TRANSITIONS: dict[tuple[str, str], str] = {
    ("demandee", "inspecter"): "inspection",
    ("inspection", "valider"): "validee",
    ("inspection", "refuser"): "refusee",
    ("validee", "emettre"): "emise",
    ("emise", "suspendre"): "suspendue",
    ("suspendue", "retablir"): "emise",
    ("emise", "expirer"): "expiree",
}
STATUTS = ("demandee", "inspection", "validee", "emise", "expiree", "suspendue", "refusee")
ACTIONS_MANUELLES = ("inspecter", "valider", "refuser", "emettre", "suspendre", "retablir")


class TransitionIllegale(ValueError):
    pass


def transition(statut: str, action: str) -> str:
    """Nouveau statut après l'action ; TransitionIllegale si l'action n'est pas permise depuis ce statut."""
    try:
        return TRANSITIONS[(statut, action)]
    except KeyError:
        permises = actions_possibles(statut)
        raise TransitionIllegale(
            f"Action « {action} » impossible depuis le statut « {statut} »"
            + (f" (possibles : {', '.join(permises)})" if permises else " (statut final)")
        ) from None


def actions_possibles(statut: str) -> list[str]:
    """Actions qu'un certificateur peut déclencher depuis ce statut (l'expiration est automatique)."""
    return [a for (s, a) in TRANSITIONS if s == statut and a in ACTIONS_MANUELLES]
