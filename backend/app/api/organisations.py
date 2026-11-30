"""Routes des organisations et de leurs membres (multi-utilisateurs, A1.8)."""

import uuid

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.auth import utilisateur_sortie
from app.api.deps import Contexte, contexte_courant, exiger_roles, ip_client
from app.core.erreurs import ErreurMetier, introuvable
from app.core.securite import chiffrer
from app.db import obtenir_session
from app.modeles import Organisation, Utilisateur
from app.schemas.identite import (
    MembreCreation,
    OrganisationCreation,
    OrganisationModification,
    OrganisationSortie,
    ProfilPublic,
    UtilisateurSortie,
)
from app.services.acces import ROLES_LECTURE_GLOBALE, exiger_gestion_organisation, exiger_lecture_organisation
from app.services.auth import creer_utilisateur
from app.services.identite_numerique import creer_did
from app.services.journal import journaliser

routeur = APIRouter(tags=["Organisations"])

# Rôles qu'un gestionnaire d'organisation peut attribuer à ses membres (pas admin ni auditeur)
ROLES_ATTRIBUABLES_PAR_GESTIONNAIRE = {
    "producteur",
    "agent_terrain",
    "gestionnaire_org",
    "validateur",
    "acheteur",
    "financeur",
}


def _organisation(session: Session, organisation_id: uuid.UUID) -> Organisation:
    org = session.get(Organisation, organisation_id)
    if org is None:
        raise introuvable("Organisation")
    return org


@routeur.get(
    "/organisations",
    response_model=list[OrganisationSortie],
    summary="Lister les organisations visibles (la sienne, ou toutes pour admin/auditeur)",
)
def lister(
    type_acteur: str | None = None,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    requete = select(Organisation).order_by(Organisation.nom)
    if not ctx.roles.intersection(ROLES_LECTURE_GLOBALE):
        requete = requete.where(Organisation.id == ctx.utilisateur.organisation_id)
    if type_acteur:
        requete = requete.where(Organisation.type_acteur == type_acteur)
    return session.scalars(requete).all()


@routeur.post(
    "/organisations",
    response_model=OrganisationSortie,
    status_code=201,
    summary="Créer une organisation (admin)",
)
def creer(
    donnees: OrganisationCreation,
    request: Request,
    ctx: Contexte = Depends(exiger_roles("admin")),
    session: Session = Depends(obtenir_session),
):
    org = Organisation(
        type_acteur=donnees.type_acteur,
        nom=donnees.nom,
        commune=donnees.commune,
        departement=donnees.departement,
        telephone_chiffre=chiffrer(donnees.telephone),
        parent_id=donnees.parent_id,
        profil_public={},
    )
    session.add(org)
    session.flush()
    creer_did(session, org)
    journaliser(session, "organisation_creee", ctx.utilisateur, "organisation", org.id, ip=ip_client(request))
    return org


@routeur.get(
    "/organisations/{organisation_id}",
    response_model=OrganisationSortie,
    summary="Détail d'une organisation (accès restreint)",
)
def detail(
    organisation_id: uuid.UUID,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    exiger_lecture_organisation(ctx, organisation_id)
    return _organisation(session, organisation_id)


@routeur.patch(
    "/organisations/{organisation_id}",
    response_model=OrganisationSortie,
    summary="Modifier une organisation (gestionnaire de l'organisation ou admin)",
)
def modifier(
    organisation_id: uuid.UUID,
    donnees: OrganisationModification,
    request: Request,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    exiger_gestion_organisation(ctx, organisation_id)
    org = _organisation(session, organisation_id)
    changements = donnees.model_dump(exclude_unset=True)
    for champ, valeur in changements.items():
        setattr(org, champ, valeur)
    journaliser(
        session,
        "organisation_modifiee",
        ctx.utilisateur,
        "organisation",
        org.id,
        {"champs": sorted(changements)},
        ip_client(request),
    )
    return org


@routeur.get(
    "/organisations/{organisation_id}/profil-public",
    response_model=ProfilPublic,
    summary="Profil public (sans authentification, sans données privées)",
)
def profil_public(organisation_id: uuid.UUID, session: Session = Depends(obtenir_session)):
    org = _organisation(session, organisation_id)
    return ProfilPublic(
        id=org.id,
        type_acteur=org.type_acteur,
        nom=org.nom,
        commune=org.commune,
        departement=org.departement,
        kyc_statut=org.kyc_statut,
        profil_public=org.profil_public,
    )


@routeur.get(
    "/organisations/{organisation_id}/membres",
    response_model=list[UtilisateurSortie],
    summary="Membres d'une organisation",
)
def membres(
    organisation_id: uuid.UUID,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    if "auditeur" not in ctx.roles:
        exiger_gestion_organisation(ctx, organisation_id)
    liste = session.scalars(
        select(Utilisateur).where(Utilisateur.organisation_id == organisation_id).order_by(Utilisateur.nom)
    ).all()
    return [utilisateur_sortie(u) for u in liste]


@routeur.post(
    "/organisations/{organisation_id}/membres",
    response_model=UtilisateurSortie,
    status_code=201,
    summary="Ajouter un utilisateur à l'organisation",
)
def ajouter_membre(
    organisation_id: uuid.UUID,
    donnees: MembreCreation,
    request: Request,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    exiger_gestion_organisation(ctx, organisation_id)
    if "admin" not in ctx.roles and not set(donnees.roles) <= ROLES_ATTRIBUABLES_PAR_GESTIONNAIRE:
        raise ErreurMetier(403, "interdit", "Rôle non attribuable par un gestionnaire")
    org = _organisation(session, organisation_id)
    u = creer_utilisateur(session, donnees.telephone, donnees.nom, donnees.langue, org, list(donnees.roles))
    journaliser(
        session,
        "membre_ajoute",
        ctx.utilisateur,
        "utilisateur",
        u.id,
        {"roles": donnees.roles},
        ip_client(request),
    )
    return utilisateur_sortie(u)
