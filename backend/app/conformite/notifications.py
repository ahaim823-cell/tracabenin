"""Notifications des utilisateurs : dans l'application (réel) et par SMS [SIMULÉ, table sms_simule].

P6 ajoutera Web Push, e-mail et WhatsApp ; l'interface ici reste la même."""

import uuid
from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.securite import dechiffrer
from app.modeles import Notification, Utilisateur
from app.simulateurs.sms import envoyer_sms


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
        creees.append(n)
        if sms:
            telephone = dechiffrer(u.telephone_chiffre)
            if telephone:
                envoyer_sms(session, telephone, f"TraçaBénin — {titre} : {contenu}"[:450])
    session.flush()
    return creees
