"""SIMULÉ : envoi de SMS. Les messages sont stockés dans la table sms_simule et visibles dans la
console d'administration ; aucun SMS n'est envoyé à un opérateur."""

from sqlalchemy.orm import Session

from app.core.securite import empreinte
from app.modeles import SmsSimule


def masquer(telephone: str) -> str:
    return telephone[:-6] + "****" + telephone[-2:] if len(telephone) > 6 else "****"


def envoyer_sms(session: Session, telephone: str, contenu: str) -> None:
    session.add(
        SmsSimule(telephone_masque=masquer(telephone), telephone_hash=empreinte(telephone), contenu=contenu)
    )
