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


# --- P1 : périmètre d'une coopérative --------------------------------------------------------------

ROLES_SAISIE = ("producteur", "agent_terrain", "gestionnaire_org")


def organisations_rattachees(session, organisation_id: uuid.UUID) -> set[uuid.UUID]:
    """Organisation + producteurs adhérents en cours + organisations filles (groupements → coopérative)."""
    from sqlalchemy import select

    from app.modeles import Adhesion, Organisation

    ids = {organisation_id}
    ids.update(
        session.scalars(
            select(Adhesion.producteur_org_id).where(
                Adhesion.cooperative_id == organisation_id, Adhesion.date_fin.is_(None)
            )
        ).all()
    )
    ids.update(
        session.scalars(select(Organisation.id).where(Organisation.parent_id == organisation_id)).all()
    )
    return ids


def organisations_visibles(session, ctx: Contexte) -> set[uuid.UUID] | None:
    """None = tout est visible (admin, auditeur) ; sinon l'ensemble des organisations lisibles."""
    if ctx.roles.intersection(ROLES_LECTURE_GLOBALE):
        return None
    if ctx.utilisateur.organisation_id is None:
        return set()
    return organisations_rattachees(session, ctx.utilisateur.organisation_id)


def exiger_visible(session, ctx: Contexte, organisation_id: uuid.UUID, objet: str = "cet objet") -> None:
    visibles = organisations_visibles(session, ctx)
    if visibles is not None and organisation_id not in visibles:
        raise interdit(f"Vous n'avez pas accès à {objet}")


def exiger_saisie_pour(
    session, ctx: Contexte, organisation_id: uuid.UUID, operation: str | None = None
) -> None:
    """Saisie pour une organisation : la sienne, ou celle d'un adhérent (agent de terrain de la coopérative)."""
    if "admin" in ctx.roles:
        return
    if not ctx.roles.intersection(ROLES_SAISIE):
        raise interdit("Rôle requis : producteur, agent de terrain ou gestionnaire")
    org = ctx.utilisateur.organisation_id
    if org is not None and organisation_id in organisations_rattachees(session, org):
        if organisation_id != org:
            _tracer_saisie_agent(session, ctx, organisation_id, operation)
        return
    raise interdit("Vous ne pouvez saisir que pour votre organisation ou ses adhérents")


def _tracer_saisie_agent(session, ctx: Contexte, organisation_id: uuid.UUID, operation: str | None) -> None:
    """Mode agent de terrain (A15.6) : toute saisie au nom d'un adhérent est tracée dans le journal append-only.

    L'opération est donnée par l'appelant, sinon c'est le nom de la fonction de l'API appelante (ex.
    « creer_parcelle ») : simple et suffisant pour l'audit, sans modifier chaque route."""
    import sys

    from app.services.journal import journaliser

    operation = operation or sys._getframe(2).f_code.co_name
    journaliser(
        session,
        "saisie_agent",
        ctx.utilisateur,
        "organisation",
        organisation_id,
        {"operation": operation},
    )
