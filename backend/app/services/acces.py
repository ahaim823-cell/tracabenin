"""Contrôle d'accès granulaire par organisation (A17.3) : appliqué côté serveur, pas seulement dans l'UI."""

import uuid

from app.api.deps import Contexte
from app.core.erreurs import interdit

# Rôles qui voient toutes les organisations en lecture
ROLES_LECTURE_GLOBALE = ("admin", "auditeur")


def peut_lire_organisation(ctx: Contexte, organisation_id: uuid.UUID) -> bool:
    if ctx.roles.intersection(ROLES_LECTURE_GLOBALE):
        return True
    return ctx.utilisateur.organisation_id == organisation_id


def exiger_lecture_organisation(ctx: Contexte, organisation_id: uuid.UUID) -> None:
    if not peut_lire_organisation(ctx, organisation_id):
        raise interdit("Vous ne pouvez consulter que votre organisation")


def exiger_gestion_organisation(ctx: Contexte, organisation_id: uuid.UUID) -> None:
    """Seuls l'admin et le gestionnaire de l'organisation elle-même peuvent la modifier."""
    if "admin" in ctx.roles:
        return
    if "gestionnaire_org" in ctx.roles and ctx.utilisateur.organisation_id == organisation_id:
        return
    # Un producteur individuel est l'unique gestionnaire de son exploitation-organisation
    if (
        "producteur" in ctx.roles
        and ctx.utilisateur.organisation_id == organisation_id
        and ctx.utilisateur.organisation is not None
        and ctx.utilisateur.organisation.type_acteur == "producteur"
    ):
        return
    raise interdit("Seul le gestionnaire de l'organisation peut la modifier")
