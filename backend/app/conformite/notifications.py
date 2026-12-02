"""Notifications des utilisateurs d'organisations.

P4 : canal « app » (réel) et SMS [SIMULÉ]. P6 : la distribution passe par app.pilotage.canaux (Web Push réel,
SMS, e-mail et WhatsApp SIMULÉS, journal d'envoi) selon les préférences de chaque utilisateur ; l'interface de
cette fonction est inchangée."""

import uuid
from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modeles import Notification, Utilisateur
from app.pilotage.canaux import notifier_utilisateurs


def notifier_organisations(
    session: Session,
    organisations: Iterable[uuid.UUID],
    *,
    type_: str,
    titre: str,
    contenu: str,
    lien: str | None = None,
    objet_id: str | None = None,
    sms: bool = False,
) -> list[Notification]:
    """Une notification par utilisateur actif de chaque organisation (et un SMS simulé si `sms`)."""
    ids = {o for o in organisations if o is not None}
    if not ids:
        return []
    utilisateurs = session.scalars(
        select(Utilisateur).where(Utilisateur.organisation_id.in_(ids), Utilisateur.actif.is_(True))
    ).all()
    return notifier_utilisateurs(
        session,
        list(utilisateurs),
        type_=type_,
        titre=titre,
        contenu=contenu,
        lien=lien,
        objet_id=objet_id,
        sms=sms,
    )
