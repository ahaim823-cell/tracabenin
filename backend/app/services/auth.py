"""Inscription, connexion par OTP, sessions (jetons d'accès + refresh révocables)."""

import hashlib
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import parametres
from app.core.erreurs import ErreurMetier
from app.core.securite import (
    chiffrer,
    creer_jeton_acces,
    empreinte,
    generer_otp,
    generer_refresh,
    normaliser_telephone,
)
from app.modeles import Organisation, Otp, RoleUtilisateur, SessionUtilisateur, Utilisateur
from app.modeles.referentiels import ROLE_PAR_DEFAUT
from app.schemas.identite import Inscription
from app.services.identite_numerique import creer_did
from app.services.journal import journaliser
from app.simulateurs.sms import envoyer_sms


def _sha(valeur: str) -> str:
    return hashlib.sha256(valeur.encode()).hexdigest()


def trouver_par_telephone(session: Session, telephone: str) -> Utilisateur | None:
    tel = normaliser_telephone(telephone)
    return session.scalar(select(Utilisateur).where(Utilisateur.telephone_hash == empreinte(tel)))


def creer_utilisateur(
    session: Session,
    telephone: str,
    nom: str,
    langue: str,
    organisation: Organisation | None,
    roles: list[str],
) -> Utilisateur:
    tel = normaliser_telephone(telephone)
    if trouver_par_telephone(session, tel):
        raise ErreurMetier(409, "telephone_existant", "Ce numéro de téléphone est déjà inscrit")
    utilisateur = Utilisateur(
        telephone_hash=empreinte(tel),
        telephone_chiffre=chiffrer(tel),
        nom=nom,
        langue=langue,
        organisation=organisation,
    )
    for role in sorted(set(roles)):
        utilisateur.roles.append(
            RoleUtilisateur(role=role, organisation_id=organisation.id if organisation else None)
        )
    session.add(utilisateur)
    session.flush()
    return utilisateur


def inscrire(session: Session, donnees: Inscription, ip: str | None = None) -> Utilisateur:
    """Crée l'organisation (le producteur individuel est sa propre organisation) et son premier utilisateur."""
    tel = normaliser_telephone(donnees.telephone)
    if trouver_par_telephone(session, tel):
        raise ErreurMetier(409, "telephone_existant", "Ce numéro de téléphone est déjà inscrit")
    organisation = Organisation(
        type_acteur=donnees.type_acteur,
        nom=donnees.nom_organisation or donnees.nom,
        commune=donnees.commune,
        departement=donnees.departement,
        telephone_chiffre=chiffrer(tel),
        profil_public={},
    )
    session.add(organisation)
    session.flush()
    # Chaque organisation reçoit son identité décentralisée et sa clé de signature (A1.2)
    creer_did(session, organisation)
    utilisateur = creer_utilisateur(
        session, tel, donnees.nom, donnees.langue, organisation, [ROLE_PAR_DEFAUT[donnees.type_acteur]]
    )
    journaliser(
        session,
        "inscription",
        utilisateur,
        "organisation",
        organisation.id,
        {"type_acteur": donnees.type_acteur},
        ip,
    )
    return utilisateur


def demander_otp(session: Session, telephone: str) -> str | None:
    """Génère et « envoie » un OTP. Renvoie le code si l'envoi est SIMULÉ (démo), sinon None.

    Limite : otp_demandes_max demandes par numéro sur otp_fenetre_minutes (A17.2).
    """
    p = parametres()
    tel = normaliser_telephone(telephone)
    h = empreinte(tel)
    utilisateur = trouver_par_telephone(session, tel)
    if utilisateur is None or not utilisateur.actif:
        raise ErreurMetier(404, "inconnu", "Aucun compte actif pour ce numéro. Inscrivez-vous d'abord.")
    depuis = datetime.now(UTC) - timedelta(minutes=p.otp_fenetre_minutes)
    recentes = session.scalar(
        select(func.count()).select_from(Otp).where(Otp.telephone_hash == h, Otp.cree_le >= depuis)
    )
    if recentes >= p.otp_demandes_max:
        raise ErreurMetier(
            429, "trop_de_demandes", "Trop de demandes de code. Réessayez dans quelques minutes."
        )
    # Un nouveau code invalide les précédents
    for ancien in session.scalars(select(Otp).where(Otp.telephone_hash == h, Otp.utilise.is_(False))):
        ancien.utilise = True
    code = generer_otp()
    session.add(
        Otp(
            telephone_hash=h,
            code_hash=_sha(h + code),
            expire_le=datetime.now(UTC) + timedelta(minutes=p.otp_duree_minutes),
        )
    )
    envoyer_sms(
        session,
        tel,
        f"TraçaBénin : votre code de connexion est {code}. Il expire dans {p.otp_duree_minutes} minutes.",
    )
    return code if p.sms_simule else None


def verifier_otp(session: Session, telephone: str, code: str) -> Utilisateur:
    p = parametres()
    tel = normaliser_telephone(telephone)
    h = empreinte(tel)
    otp = session.scalar(
        select(Otp)
        .where(Otp.telephone_hash == h, Otp.utilise.is_(False))
        .order_by(Otp.cree_le.desc())
        .limit(1)
    )
    if otp is None or otp.expire_le < datetime.now(UTC):
        raise ErreurMetier(401, "otp_expire", "Code expiré ou absent. Demandez un nouveau code.")
    if otp.tentatives >= p.otp_essais_max:
        otp.utilise = True
        session.commit()
        raise ErreurMetier(401, "otp_bloque", "Trop d'essais. Demandez un nouveau code.")
    if otp.code_hash != _sha(h + code):
        otp.tentatives += 1
        if otp.tentatives >= p.otp_essais_max:
            otp.utilise = True
        # On valide la session tout de suite pour que le compteur d'essais soit conservé malgré l'erreur
        session.commit()
        raise ErreurMetier(
            401,
            "otp_invalide",
            "Code incorrect",
            {"essais_restants": max(0, p.otp_essais_max - otp.tentatives)},
        )
    otp.utilise = True
    utilisateur = trouver_par_telephone(session, tel)
    if utilisateur is None or not utilisateur.actif:
        raise ErreurMetier(401, "inconnu", "Compte inactif")
    return utilisateur


def ouvrir_session(session: Session, utilisateur: Utilisateur, ip: str | None = None) -> dict:
    p = parametres()
    refresh = generer_refresh()
    s = SessionUtilisateur(
        utilisateur_id=utilisateur.id,
        refresh_hash=_sha(refresh),
        expire_le=datetime.now(UTC) + timedelta(days=p.refresh_expire_jours),
    )
    session.add(s)
    session.flush()
    journaliser(session, "connexion", utilisateur, "session", s.id, ip=ip)
    return {
        "jeton_acces": creer_jeton_acces(utilisateur.id, s.id, utilisateur.noms_roles),
        "jeton_refresh": refresh,
        "expire_dans_s": p.jwt_expire_minutes * 60,
    }


def rafraichir(session: Session, refresh: str) -> dict:
    """Rotation : l'ancien refresh est révoqué, une nouvelle session est ouverte."""
    s = session.scalar(select(SessionUtilisateur).where(SessionUtilisateur.refresh_hash == _sha(refresh)))
    if s is None or s.revoquee or s.expire_le < datetime.now(UTC):
        raise ErreurMetier(401, "refresh_invalide", "Session expirée, reconnectez-vous")
    s.revoquee = True
    utilisateur = session.get(Utilisateur, s.utilisateur_id)
    if utilisateur is None or not utilisateur.actif:
        raise ErreurMetier(401, "inconnu", "Compte inactif")
    return ouvrir_session(session, utilisateur)


def fermer_session(session: Session, session_id, utilisateur: Utilisateur) -> None:
    s = session.get(SessionUtilisateur, session_id)
    if s:
        s.revoquee = True
    journaliser(session, "deconnexion", utilisateur, "session", session_id)
