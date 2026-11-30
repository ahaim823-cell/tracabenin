"""Écriture dans le journal d'activité (append-only, A16.3)."""

import uuid

from sqlalchemy.orm import Session

from app.core.securite import empreinte
from app.modeles import JournalActivite, Utilisateur


def journaliser(
    session: Session,
    action: str,
    utilisateur: Utilisateur | None = None,
    objet_type: str | None = None,
    objet_id: uuid.UUID | str | None = None,
    details: dict | None = None,
    ip: str | None = None,
) -> None:
    session.add(
        JournalActivite(
            utilisateur_id=utilisateur.id if utilisateur else None,
            organisation_id=utilisateur.organisation_id if utilisateur else None,
            action=action,
            objet_type=objet_type,
            objet_id=str(objet_id) if objet_id else None,
            details=details or {},
            # L'adresse IP n'est conservée que sous forme d'empreinte (protection des données)
            ip_hash=empreinte(ip) if ip else None,
        )
    )
