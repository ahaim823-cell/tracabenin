"""Distribution d'une notification sur les canaux choisis par l'utilisateur (A14.1), avec journal d'envoi.

- app : toujours (la notification elle-même, réelle) ;
- push : Web Push RÉEL vers chaque navigateur abonné (échec journalisé si le service push est injoignable) ;
- sms : SIMULÉ (table sms_simule) ; e-mail et WhatsApp : SIMULÉS (journalisés, jamais envoyés).
"""

import urllib.error

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.securite import dechiffrer
from app.modeles import AbonnementPush, EnvoiNotification, Notification, Utilisateur
from app.pilotage import webpush
from app.simulateurs.sms import envoyer_sms

CANAUX = ("app", "push", "sms", "email", "whatsapp")
CANAUX_SIMULES = ("sms", "email", "whatsapp")


def masquer_telephone(telephone: str) -> str:
    return telephone[:6] + "****" + telephone[-2:] if len(telephone) > 8 else "****"


def masquer_email(email: str) -> str:
    nom, _, domaine = email.partition("@")
    return (nom[:1] + "***@" + domaine) if domaine else "***"


def canaux_de(u: Utilisateur) -> list[str]:
    choisis = (u.preferences_notification or {}).get("canaux") or ["app", "push"]
    return ["app"] + [c for c in CANAUX if c != "app" and c in choisis]


def _journal(
    session: Session, n: Notification, u: Utilisateur, canal: str, statut: str, dest=None, detail=None
):
    session.add(
        EnvoiNotification(
            notification_id=n.id,
            utilisateur_id=u.id,
            canal=canal,
            statut=statut,
            destinataire=dest,
            detail=(detail or "")[:500] or None,
        )
    )


def envoyer_push(session: Session, n: Notification, u: Utilisateur) -> None:
    abonnements = session.scalars(
        select(AbonnementPush).where(AbonnementPush.utilisateur_id == u.id, AbonnementPush.actif.is_(True))
    ).all()
    if not abonnements:
        return  # aucun navigateur abonné : rien à envoyer, rien à journaliser
    charge = {"titre": n.titre, "contenu": n.contenu, "lien": n.lien or "/notifications", "id": str(n.id)}
    for a in abonnements:
        hote = a.endpoint.split("/")[2] if "//" in a.endpoint else a.endpoint[:60]
        try:
            code = webpush.envoyer(session, a.endpoint, a.p256dh, a.auth, charge)
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            _journal(session, n, u, "push", "echec", hote, f"service push injoignable : {e}")
            continue
        if code in (404, 410):
            # Abonnement expiré côté navigateur : on le désactive (RFC 8030 §7.3)
            a.actif = False
        _journal(session, n, u, "push", "envoye" if 200 <= code < 300 else "echec", hote, f"HTTP {code}")


def distribuer(session: Session, n: Notification, u: Utilisateur, *, forcer_sms: bool = False) -> None:
    """Envoie la notification `n` (déjà créée, canal app) sur les autres canaux de l'utilisateur."""
    session.flush()
    canaux = canaux_de(u)
    if forcer_sms and "sms" not in canaux:
        canaux.append("sms")
    _journal(session, n, u, "app", "envoye", None, None)
    telephone = None
    for canal in canaux:
        if canal == "push":
            envoyer_push(session, n, u)
        elif canal in ("sms", "whatsapp"):
            telephone = telephone or dechiffrer(u.telephone_chiffre)
            if not telephone:
                continue
            if canal == "sms":
                envoyer_sms(session, telephone, f"TraçaBénin — {n.titre} : {n.contenu}"[:450])
            _journal(session, n, u, canal, "simule", masquer_telephone(telephone), "SIMULÉ : non envoyé")
        elif canal == "email":
            email = dechiffrer(u.email_chiffre) if u.email_chiffre else None
            if email:
                _journal(session, n, u, "email", "simule", masquer_email(email), "SIMULÉ : non envoyé")
            else:
                _journal(session, n, u, "email", "echec", None, "aucune adresse e-mail")


def notifier_utilisateurs(
    session: Session,
    utilisateurs: list[Utilisateur],
    *,
    type_: str,
    titre: str,
    contenu: str,
    lien: str | None = None,
    objet_id: str | None = None,
    sms: bool = False,
) -> list[Notification]:
    creees = []
    for u in utilisateurs:
        n = Notification(
            utilisateur_id=u.id,
            canal="app",
            type=type_,
            titre=titre,
            contenu=contenu,
            lien=lien,
            objet_id=objet_id,
        )
        session.add(n)
        session.flush()
        distribuer(session, n, u, forcer_sms=sms)
        creees.append(n)
    session.flush()
    return creees
