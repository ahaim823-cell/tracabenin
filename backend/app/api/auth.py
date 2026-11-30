"""Routes d'authentification : inscription, OTP, refresh, déconnexion, profil courant."""

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.deps import Contexte, contexte_courant, ip_client
from app.core.config import parametres
from app.core.securite import dechiffrer
from app.db import obtenir_session
from app.schemas.identite import (
    DemandeOtpReponse,
    Inscription,
    Jetons,
    OrganisationSortie,
    Refresh,
    Telephone,
    UtilisateurSortie,
    VerificationOtp,
)
from app.services import auth as service

routeur = APIRouter(tags=["Authentification"])


def utilisateur_sortie(u) -> UtilisateurSortie:
    return UtilisateurSortie(
        id=u.id,
        nom=u.nom,
        telephone=dechiffrer(u.telephone_chiffre),
        langue=u.langue,
        roles=u.noms_roles,
        organisation=OrganisationSortie.model_validate(u.organisation) if u.organisation else None,
        actif=u.actif,
    )


@routeur.post(
    "/auth/inscription",
    response_model=UtilisateurSortie,
    status_code=201,
    summary="Inscrire un acteur (crée son organisation et son compte)",
)
def inscription(donnees: Inscription, request: Request, session: Session = Depends(obtenir_session)):
    return utilisateur_sortie(service.inscrire(session, donnees, ip_client(request)))


@routeur.post(
    "/auth/otp/demande",
    response_model=DemandeOtpReponse,
    summary="Demander un code OTP par SMS (SIMULÉ en démo)",
)
def demande_otp(donnees: Telephone, session: Session = Depends(obtenir_session)):
    code = service.demander_otp(session, donnees.telephone)
    p = parametres()
    return DemandeOtpReponse(
        message="Un code à 6 chiffres a été envoyé par SMS",
        expire_dans_s=p.otp_duree_minutes * 60,
        code_demo=code,
        simule=p.sms_simule,
    )


@routeur.post(
    "/auth/otp/verifie", response_model=Jetons, summary="Vérifier le code OTP et ouvrir une session"
)
def verifie_otp(donnees: VerificationOtp, request: Request, session: Session = Depends(obtenir_session)):
    utilisateur = service.verifier_otp(session, donnees.telephone, donnees.code)
    return service.ouvrir_session(session, utilisateur, ip_client(request))


@routeur.post("/auth/refresh", response_model=Jetons, summary="Renouveler les jetons (rotation du refresh)")
def refresh(donnees: Refresh, session: Session = Depends(obtenir_session)):
    return service.rafraichir(session, donnees.jeton_refresh)


@routeur.post("/auth/logout", status_code=204, summary="Fermer la session courante")
def logout(ctx: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)):
    service.fermer_session(session, ctx.session_id, ctx.utilisateur)


@routeur.get("/moi", response_model=UtilisateurSortie, summary="Profil de l'utilisateur connecté")
def moi(ctx: Contexte = Depends(contexte_courant)):
    return utilisateur_sortie(ctx.utilisateur)
