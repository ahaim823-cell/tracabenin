"""Notifications multi-canal, Web Push, alertes métier, messagerie, diffusions, événements et forum (P6, §14, A15.5)."""

import uuid
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import Contexte, contexte_courant, exiger_roles, ip_client
from app.conformite.notifications import notifier_organisations
from app.core.erreurs import ErreurMetier, interdit, introuvable
from app.core.securite import chiffrer, dechiffrer
from app.db import obtenir_session
from app.modeles import (
    AbonnementPush,
    Adhesion,
    Diffusion,
    EnvoiNotification,
    Exploitation,
    Message,
    Organisation,
    Parcelle,
    ReponseForum,
    SujetForum,
    Utilisateur,
)
from app.pilotage import alertes_metier, webpush
from app.pilotage.canaux import CANAUX, CANAUX_SIMULES, canaux_de, masquer_email, notifier_utilisateurs
from app.services.journal import journaliser

routeur = APIRouter(tags=["Communication"])


# --- Préférences et Web Push ------------------------------------------------------------------------------


class Preferences(BaseModel):
    canaux: list[Literal["app", "push", "sms", "email", "whatsapp"]]
    email: str | None = Field(default=None, max_length=200, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _sortie_preferences(u: Utilisateur) -> dict:
    email = dechiffrer(u.email_chiffre) if u.email_chiffre else None
    return {
        "canaux": canaux_de(u),
        "email": masquer_email(email) if email else None,
        "disponibles": [{"canal": c, "simule": c in CANAUX_SIMULES} for c in CANAUX],
    }


@routeur.get("/notifications/preferences", summary="Mes canaux de notification")
def lire_preferences(ctx: Contexte = Depends(contexte_courant)):
    return _sortie_preferences(ctx.utilisateur)


@routeur.put(
    "/notifications/preferences", summary="Choisir mes canaux (push réel ; SMS, e-mail, WhatsApp SIMULÉS)"
)
def ecrire_preferences(
    donnees: Preferences,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    u = ctx.utilisateur
    u.preferences_notification = {"canaux": sorted(set(donnees.canaux) | {"app"})}
    if donnees.email is not None:
        u.email_chiffre = chiffrer(donnees.email)  # donnée personnelle : chiffrée au repos
    if "email" in donnees.canaux and not u.email_chiffre:
        raise ErreurMetier(422, "email_requis", "Indiquez une adresse e-mail pour ce canal")
    journaliser(session, "preferences_notification", u, "utilisateur", u.id, {"canaux": donnees.canaux})
    session.flush()
    return _sortie_preferences(u)


@routeur.get("/notifications/push/cle", summary="Clé publique VAPID du serveur (applicationServerKey)")
def cle_push(_: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)):
    return {"cle_publique": webpush.cle_publique_vapid(session)}


class AbonnementEntree(BaseModel):
    endpoint: str = Field(max_length=1000, pattern=r"^https?://")
    keys: dict[str, str]


@routeur.post("/notifications/push/abonnements", status_code=201, summary="Abonner ce navigateur au Web Push")
def abonner(
    donnees: AbonnementEntree,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    if not {"p256dh", "auth"} <= set(donnees.keys):
        raise ErreurMetier(422, "cles_manquantes", "Clés p256dh et auth requises")
    a = session.scalar(select(AbonnementPush).where(AbonnementPush.endpoint == donnees.endpoint))
    if a is None:
        a = AbonnementPush(endpoint=donnees.endpoint, utilisateur_id=ctx.utilisateur.id)
        session.add(a)
    a.utilisateur_id, a.p256dh, a.auth, a.actif = (
        ctx.utilisateur.id,
        donnees.keys["p256dh"],
        donnees.keys["auth"],
        True,
    )
    prefs = canaux_de(ctx.utilisateur)
    if "push" not in prefs:
        ctx.utilisateur.preferences_notification = {"canaux": [*prefs, "push"]}
    session.flush()
    return {"id": str(a.id), "actif": True}


@routeur.delete("/notifications/push/abonnements", status_code=204, summary="Désabonner ce navigateur")
def desabonner(
    endpoint: str, ctx: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)
):
    a = session.scalar(
        select(AbonnementPush).where(
            AbonnementPush.endpoint == endpoint, AbonnementPush.utilisateur_id == ctx.utilisateur.id
        )
    )
    if a is not None:
        a.actif = False


@routeur.post("/notifications/test", summary="M'envoyer une notification de test sur tous mes canaux")
def notification_test(ctx: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)):
    n = notifier_utilisateurs(
        session,
        [ctx.utilisateur],
        type_="test",
        titre="Notification de test",
        contenu="Si vous lisez ceci, vos canaux de notification fonctionnent.",
        lien="/notifications",
    )[0]
    return {"notification_id": str(n.id), "envois": _envois(session, [n.id])}


def _envois(session: Session, ids: list[uuid.UUID]) -> list[dict]:
    return [
        {
            "canal": e.canal,
            "statut": e.statut,
            "destinataire": e.destinataire,
            "detail": e.detail,
            "le": e.cree_le,
        }
        for e in session.scalars(
            select(EnvoiNotification)
            .where(EnvoiNotification.notification_id.in_(ids))
            .order_by(EnvoiNotification.cree_le)
        ).all()
    ]


@routeur.get("/notifications/envois", summary="Journal d'envoi de mes notifications (tous canaux)")
def mes_envois(
    limite: int = Query(50, le=500),
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    return [
        {
            "canal": e.canal,
            "statut": e.statut,
            "destinataire": e.destinataire,
            "detail": e.detail,
            "le": e.cree_le,
        }
        for e in session.scalars(
            select(EnvoiNotification)
            .where(EnvoiNotification.utilisateur_id == ctx.utilisateur.id)
            .order_by(EnvoiNotification.cree_le.desc())
            .limit(limite)
        ).all()
    ]


@routeur.get("/admin/envois", summary="Journal d'envoi de toutes les notifications (A14.1)")
def tous_envois(
    canal: str | None = None,
    limite: int = Query(100, le=1000),
    _: Contexte = Depends(exiger_roles("admin", "auditeur")),
    session: Session = Depends(obtenir_session),
):
    q = select(EnvoiNotification).order_by(EnvoiNotification.cree_le.desc()).limit(limite)
    if canal:
        q = q.where(EnvoiNotification.canal == canal)
    stats = dict(
        session.execute(
            select(EnvoiNotification.canal + ":" + EnvoiNotification.statut, func.count()).group_by(
                EnvoiNotification.canal, EnvoiNotification.statut
            )
        ).all()
    )
    return {
        "statistiques": stats,
        "envois": [
            {
                "canal": e.canal,
                "statut": e.statut,
                "destinataire": e.destinataire,
                "detail": e.detail,
                "le": e.cree_le,
                "simule": e.statut == "simule",
            }
            for e in session.scalars(q).all()
        ],
    }


@routeur.post(
    "/notifications/verifier-regles",
    summary="Tâche quotidienne : 5 règles d'alerte (météo, prix, non-conformité, retard, certificat) → notifications",
)
def verifier_regles(
    request: Request,
    ctx: Contexte = Depends(exiger_roles("admin", "auditeur")),
    session: Session = Depends(obtenir_session),
):
    resultat = alertes_metier.verifier_regles(session)
    journaliser(session, "regles_alertes_verifiees", ctx.utilisateur, details=resultat, ip=ip_client(request))
    return resultat


# --- Messagerie (A14.3) -----------------------------------------------------------------------------------


class MessageEntree(BaseModel):
    destinataire_id: uuid.UUID
    contenu: str = Field(min_length=1, max_length=2000)


def _personne(session: Session, utilisateur_id) -> dict:
    u = session.get(Utilisateur, utilisateur_id)
    return {
        "id": str(u.id),
        "nom": u.nom,
        "organisation": u.organisation.nom if u.organisation else None,
    }


@routeur.get("/messagerie/contacts", summary="Rechercher un destinataire (nom ou organisation)")
def contacts(
    q: str = Query("", max_length=100),
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    requete = (
        select(Utilisateur)
        .join(Organisation, Organisation.id == Utilisateur.organisation_id, isouter=True)
        .where(Utilisateur.actif.is_(True), Utilisateur.id != ctx.utilisateur.id)
        .order_by(Utilisateur.nom)
        .limit(20)
    )
    if q:
        motif = f"%{q}%"
        requete = requete.where(or_(Utilisateur.nom.ilike(motif), Organisation.nom.ilike(motif)))
    return [
        {"id": str(u.id), "nom": u.nom, "organisation": u.organisation.nom if u.organisation else None}
        for u in session.scalars(requete).all()
    ]


@routeur.post("/messages", status_code=201, summary="Envoyer un message à un autre acteur")
def envoyer_message(
    donnees: MessageEntree,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    dest = session.get(Utilisateur, donnees.destinataire_id)
    if dest is None or not dest.actif:
        raise introuvable("Destinataire")
    if dest.id == ctx.utilisateur.id:
        raise ErreurMetier(422, "destinataire_invalide", "Vous ne pouvez pas vous écrire à vous-même")
    m = Message(expediteur_id=ctx.utilisateur.id, destinataire_id=dest.id, contenu=donnees.contenu.strip())
    session.add(m)
    session.flush()
    notifier_utilisateurs(
        session,
        [dest],
        type_="message",
        titre=f"Message de {ctx.utilisateur.nom}",
        contenu=donnees.contenu[:200],
        lien=f"/messagerie/{ctx.utilisateur.id}",
        objet_id=str(m.id),
    )
    return {"id": str(m.id), "cree_le": m.cree_le}


@routeur.get("/messages", summary="Mes conversations (dernier message, non lus)")
def conversations(ctx: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)):
    moi = ctx.utilisateur.id
    messages = session.scalars(
        select(Message)
        .where(or_(Message.expediteur_id == moi, Message.destinataire_id == moi))
        .order_by(Message.cree_le.desc())
        .limit(500)
    ).all()
    fils: dict[uuid.UUID, dict] = {}
    for m in messages:
        autre = m.destinataire_id if m.expediteur_id == moi else m.expediteur_id
        if autre not in fils:
            fils[autre] = {
                "avec": _personne(session, autre),
                "dernier": m.contenu[:120],
                "le": m.cree_le,
                "non_lus": 0,
            }
        if m.destinataire_id == moi and not m.lu:
            fils[autre]["non_lus"] += 1
    return list(fils.values())


@routeur.get("/messages/{autre_id}", summary="Fil de discussion avec un acteur (marque comme lu)")
def fil(
    autre_id: uuid.UUID,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    if session.get(Utilisateur, autre_id) is None:
        raise introuvable("Utilisateur")
    moi = ctx.utilisateur.id
    messages = session.scalars(
        select(Message)
        .where(
            or_(
                and_(Message.expediteur_id == moi, Message.destinataire_id == autre_id),
                and_(Message.expediteur_id == autre_id, Message.destinataire_id == moi),
            )
        )
        .order_by(Message.cree_le)
    ).all()
    for m in messages:
        if m.destinataire_id == moi:
            m.lu = True
    return {
        "avec": _personne(session, autre_id),
        "messages": [
            {
                "id": str(m.id),
                "de_moi": m.expediteur_id == moi,
                "contenu": m.contenu,
                "le": m.cree_le,
                "lu": m.lu,
            }
            for m in messages
        ],
    }


# --- Diffusions ciblées, campagnes et événements (A14.4, A14.5) ---------------------------------------------


class DiffusionEntree(BaseModel):
    type: Literal["avis", "campagne", "evenement", "formation"]
    titre: str = Field(min_length=3, max_length=200)
    contenu: str = Field(min_length=3, max_length=2000)
    filiere: str | None = None
    commune: str | None = None
    departement: str | None = None
    date_evenement: date | None = None
    lieu: str | None = Field(default=None, max_length=200)
    sms: bool = False


def destinataires(session: Session, emetteur: Organisation, d: DiffusionEntree) -> list[uuid.UUID]:
    """Coopérative : ses producteurs adhérents ; institution : tous les producteurs. Filtres filière/commune/département."""
    if emetteur.type_acteur == "cooperative":
        orgs = set(
            session.scalars(
                select(Adhesion.producteur_org_id).where(
                    Adhesion.cooperative_id == emetteur.id, Adhesion.date_fin.is_(None)
                )
            ).all()
        )
    else:
        orgs = set(
            session.scalars(select(Organisation.id).where(Organisation.type_acteur == "producteur")).all()
        )
    if d.filiere:
        orgs &= set(
            session.scalars(select(Parcelle.organisation_id).where(Parcelle.filiere == d.filiere)).all()
        )
    if d.commune:
        orgs &= set(
            session.scalars(
                select(Exploitation.organisation_id).where(Exploitation.commune == d.commune)
            ).all()
        ) | set(session.scalars(select(Organisation.id).where(Organisation.commune == d.commune)).all())
    if d.departement:
        orgs &= set(
            session.scalars(select(Organisation.id).where(Organisation.departement == d.departement)).all()
        )
    return sorted(orgs)


def _sortie_diffusion(session: Session, x: Diffusion) -> dict:
    return {
        "id": str(x.id),
        "type": x.type,
        "titre": x.titre,
        "contenu": x.contenu,
        "emetteur": session.get(Organisation, x.organisation_id).nom,
        "cible": {k: v for k, v in (x.cible or {}).items() if k != "organisations"},
        "date_evenement": x.date_evenement,
        "lieu": x.lieu,
        "nb_destinataires": x.nb_destinataires,
        "cree_le": x.cree_le,
    }


@routeur.post(
    "/diffusions",
    status_code=201,
    summary="Diffuser un avis, une campagne ou un événement (coopérative, institution)",
)
def diffuser(
    donnees: DiffusionEntree,
    request: Request,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    org = ctx.utilisateur.organisation
    if (
        org is None
        or org.type_acteur not in ("cooperative", "institution")
        or not ctx.a_role("gestionnaire_org", "auditeur", "agent_terrain")
    ):
        raise interdit("Diffusion réservée aux coopératives et aux institutions")
    if donnees.type in ("evenement", "formation") and donnees.date_evenement is None:
        raise ErreurMetier(422, "date_requise", "Indiquez la date de l'événement")
    orgs = destinataires(session, org, donnees)
    x = Diffusion(
        organisation_id=org.id,
        auteur_id=ctx.utilisateur.id,
        type=donnees.type,
        titre=donnees.titre,
        contenu=donnees.contenu,
        cible={
            "filiere": donnees.filiere,
            "commune": donnees.commune,
            "departement": donnees.departement,
            "organisations": [str(o) for o in orgs],
        },
        date_evenement=donnees.date_evenement,
        lieu=donnees.lieu,
    )
    session.add(x)
    session.flush()
    quand = f" — le {donnees.date_evenement:%d/%m/%Y}" if donnees.date_evenement else ""
    notifs = notifier_organisations(
        session,
        orgs,
        type_=f"diffusion_{donnees.type}",
        titre=f"{org.nom} : {donnees.titre}{quand}",
        contenu=donnees.contenu[:500],
        lien=f"/diffusions/{x.id}",
        objet_id=str(x.id),
        sms=donnees.sms,
    )
    x.nb_destinataires = len(notifs)
    journaliser(
        session,
        "diffusion",
        ctx.utilisateur,
        "diffusion",
        x.id,
        {"type": donnees.type, "organisations": len(orgs), "utilisateurs": len(notifs)},
        ip_client(request),
    )
    return _sortie_diffusion(session, x) | {"organisations_ciblees": len(orgs)}


@routeur.get("/diffusions", summary="Avis et campagnes reçus (ou émis par mon organisation)")
def lister_diffusions(ctx: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)):
    org = ctx.utilisateur.organisation_id
    q = select(Diffusion).order_by(Diffusion.cree_le.desc()).limit(100)
    if not ctx.roles.intersection(("admin", "auditeur")):
        if org is None:
            return []
        q = q.where(
            or_(Diffusion.organisation_id == org, Diffusion.cible["organisations"].contains([str(org)]))
        )
    return [
        _sortie_diffusion(session, x) | {"emise": x.organisation_id == org} for x in session.scalars(q).all()
    ]


@routeur.get("/diffusions/{diffusion_id}", summary="Détail d'une diffusion")
def detail_diffusion(
    diffusion_id: uuid.UUID,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    x = session.get(Diffusion, diffusion_id)
    if x is None:
        raise introuvable("Diffusion")
    org = str(ctx.utilisateur.organisation_id)
    publique = x.type in ("evenement", "formation")
    if not (
        publique
        or ctx.roles.intersection(("admin", "auditeur"))
        or str(x.organisation_id) == org
        or org in (x.cible or {}).get("organisations", [])
    ):
        raise interdit("Cette diffusion ne vous est pas destinée")
    return _sortie_diffusion(session, x)


@routeur.get("/evenements", summary="Annonces de formations et d'événements à venir (A14.5)")
def evenements(
    passes: bool = False, _: Contexte = Depends(contexte_courant), session: Session = Depends(obtenir_session)
):
    q = select(Diffusion).where(Diffusion.type.in_(("evenement", "formation")))
    if not passes:
        q = q.where(Diffusion.date_evenement >= date.today())
    return [
        _sortie_diffusion(session, x) for x in session.scalars(q.order_by(Diffusion.date_evenement)).all()
    ]


# --- Forum (A15.5) --------------------------------------------------------------------------------------


class SujetEntree(BaseModel):
    titre: str = Field(min_length=3, max_length=200)
    contenu: str = Field(min_length=3, max_length=3000)
    filiere: str | None = None


class ReponseEntree(BaseModel):
    contenu: str = Field(min_length=1, max_length=3000)


def _auteur(session: Session, uid) -> str:
    u = session.get(Utilisateur, uid)
    return u.nom if u else "?"


@routeur.get("/forum", summary="Sujets du forum d'entraide")
def sujets(
    filiere: str | None = None,
    _: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    q = select(SujetForum).where(SujetForum.masque.is_(False)).order_by(SujetForum.cree_le.desc()).limit(100)
    if filiere:
        q = q.where(SujetForum.filiere == filiere)
    resultat = []
    for s in session.scalars(q).all():
        n = session.scalar(
            select(func.count()).where(ReponseForum.sujet_id == s.id, ReponseForum.masque.is_(False))
        )
        resultat.append(
            {
                "id": str(s.id),
                "titre": s.titre,
                "filiere": s.filiere,
                "auteur": _auteur(session, s.auteur_id),
                "reponses": n,
                "cree_le": s.cree_le,
            }
        )
    return resultat


@routeur.post("/forum", status_code=201, summary="Ouvrir un sujet")
def ouvrir_sujet(
    donnees: SujetEntree,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    s = SujetForum(auteur_id=ctx.utilisateur.id, **donnees.model_dump())
    session.add(s)
    session.flush()
    return {"id": str(s.id)}


@routeur.get("/forum/{sujet_id}", summary="Sujet et réponses")
def lire_sujet(
    sujet_id: uuid.UUID,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    s = session.get(SujetForum, sujet_id)
    if s is None or (s.masque and "admin" not in ctx.roles):
        raise introuvable("Sujet")
    reponses = session.scalars(
        select(ReponseForum).where(ReponseForum.sujet_id == s.id).order_by(ReponseForum.cree_le)
    ).all()
    return {
        "id": str(s.id),
        "titre": s.titre,
        "contenu": s.contenu,
        "filiere": s.filiere,
        "auteur": _auteur(session, s.auteur_id),
        "auteur_id": str(s.auteur_id),
        "cree_le": s.cree_le,
        "reponses": [
            {
                "id": str(r.id),
                "auteur": _auteur(session, r.auteur_id),
                "contenu": r.contenu,
                "cree_le": r.cree_le,
            }
            for r in reponses
            if not r.masque
        ],
    }


@routeur.post(
    "/forum/{sujet_id}/reponses", status_code=201, summary="Répondre à un sujet (l'auteur est notifié)"
)
def repondre(
    sujet_id: uuid.UUID,
    donnees: ReponseEntree,
    ctx: Contexte = Depends(contexte_courant),
    session: Session = Depends(obtenir_session),
):
    s = session.get(SujetForum, sujet_id)
    if s is None or s.masque:
        raise introuvable("Sujet")
    r = ReponseForum(sujet_id=s.id, auteur_id=ctx.utilisateur.id, contenu=donnees.contenu)
    session.add(r)
    session.flush()
    if s.auteur_id != ctx.utilisateur.id:
        notifier_utilisateurs(
            session,
            [session.get(Utilisateur, s.auteur_id)],
            type_="forum",
            titre=f"Nouvelle réponse : {s.titre}",
            contenu=f"{ctx.utilisateur.nom} : {donnees.contenu[:200]}",
            lien=f"/forum/{s.id}",
            objet_id=str(s.id),
        )
    return {"id": str(r.id)}


@routeur.post("/forum/{sujet_id}/masquer", summary="Modération : masquer un sujet (admin)")
def masquer(
    sujet_id: uuid.UUID,
    ctx: Contexte = Depends(exiger_roles("admin")),
    session: Session = Depends(obtenir_session),
):
    s = session.get(SujetForum, sujet_id)
    if s is None:
        raise introuvable("Sujet")
    s.masque = True
    journaliser(session, "forum_modere", ctx.utilisateur, "sujet_forum", s.id)
    return {"masque": True}
