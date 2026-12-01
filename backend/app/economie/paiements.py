"""Paiements [SIMULÉ] : mobile money MTN / Moov / Celtiis et virement (A10.7).

Cycle réaliste : la plateforme crée un paiement `en_attente` ; l'opérateur confirme ou refuse plus tard par une
notification HTTP signée (webhook, HMAC-SHA256 du corps avec un secret partagé). Ici l'opérateur est simulé :
`simuler_operateur` fabrique la notification signée et l'envoie au même traitement que le vrai webhook.
Le traitement est idempotent : une notification rejouée ne change plus rien."""

import hashlib
import hmac
import json
import secrets
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.conformite.notifications import notifier_organisations
from app.core.config import parametres
from app.core.erreurs import ErreurMetier, introuvable
from app.modeles import Paiement
from app.simulateurs.sms import masquer

CANAUX_MOBILE = {"mtn": "MTN MoMo", "moov": "Moov Money", "celtiis": "Celtiis Cash"}
CANAUX = {**CANAUX_MOBILE, "virement": "Virement bancaire", "sequestre": "Séquestre (blockchain locale)"}


def signature(corps: bytes, secret: str | None = None) -> str:
    return hmac.new(
        (secret or parametres().paiement_webhook_secret).encode(), corps, hashlib.sha256
    ).hexdigest()


def creer(
    session: Session,
    *,
    objet_type: str,
    objet_id: uuid.UUID | str,
    canal: str,
    montant_fcfa: float,
    payeur_org_id: uuid.UUID | None,
    beneficiaire_org_id: uuid.UUID | None,
    telephone: str | None = None,
    statut: str = "en_attente",
) -> Paiement:
    if canal not in CANAUX:
        raise ErreurMetier(422, "canal_inconnu", f"Canaux : {', '.join(CANAUX)}")
    if montant_fcfa <= 0:
        raise ErreurMetier(422, "montant_invalide", "Le montant doit être positif")
    if canal in CANAUX_MOBILE and not telephone:
        raise ErreurMetier(422, "telephone_requis", "Numéro de téléphone requis pour le mobile money")
    p = Paiement(
        reference=f"PAY-{canal.upper()}-{secrets.token_hex(5).upper()}",
        objet_type=objet_type,
        objet_id=str(objet_id),
        payeur_org_id=payeur_org_id,
        beneficiaire_org_id=beneficiaire_org_id,
        canal=canal,
        montant_fcfa=round(montant_fcfa),
        telephone_masque=masquer(telephone) if telephone else None,
        statut=statut,
        simule=True,
    )
    session.add(p)
    session.flush()
    return p


def traiter_notification(session: Session, corps: bytes, signature_recue: str | None) -> dict:
    """Webhook de l'opérateur : vérifie la signature, met à jour le paiement, applique ses effets (une fois)."""
    if not signature_recue or not hmac.compare_digest(signature(corps), signature_recue):
        raise ErreurMetier(401, "signature_invalide", "Signature de la notification invalide")
    try:
        donnees = json.loads(corps)
        reference, statut = donnees["reference"], donnees["statut"]
    except (ValueError, KeyError) as e:
        raise ErreurMetier(422, "notification_invalide", "Notification mal formée") from e
    if statut not in ("succes", "echec"):
        raise ErreurMetier(422, "statut_invalide", "Statut : succes ou echec")
    p = session.scalar(select(Paiement).where(Paiement.reference == reference))
    if p is None:
        raise introuvable("Paiement")
    if p.statut != "en_attente":
        return {"reference": reference, "statut": p.statut, "deja_traite": True}
    p.statut = statut
    p.motif_echec = donnees.get("motif") if statut == "echec" else None
    p.maj_le = datetime.now(UTC)
    session.flush()
    appliquer_effets(session, p)
    return {"reference": reference, "statut": p.statut, "deja_traite": False}


def simuler_operateur(session: Session, reference: str, issue: str, motif: str | None = None) -> dict:
    """[SIMULÉ] L'« opérateur » confirme (succes) ou refuse (echec) : notification signée, même traitement."""
    corps = json.dumps(
        {
            "reference": reference,
            "statut": issue,
            "motif": motif or ("Solde insuffisant" if issue == "echec" else None),
        },
        separators=(",", ":"),
    ).encode()
    return traiter_notification(session, corps, signature(corps))


def appliquer_effets(session: Session, p: Paiement) -> None:
    """Conséquences d'un paiement abouti (ou échoué) selon son objet."""
    from app.economie import contrats, finance

    if p.statut == "succes":
        if p.objet_type == "facture":
            contrats.facture_payee(session, uuid.UUID(p.objet_id))
        elif p.objet_type == "remboursement":
            finance.remboursement_recu(session, uuid.UUID(p.objet_id), p.montant_fcfa)
        elif p.objet_type == "subvention":
            finance.subvention_versee(session, uuid.UUID(p.objet_id))
    titre = f"Paiement {CANAUX[p.canal]} {'confirmé' if p.statut == 'succes' else 'refusé'}"
    contenu = f"{p.reference} : {p.montant_fcfa:,.0f} FCFA".replace(",", " ") + (
        f" — {p.motif_echec}" if p.statut == "echec" and p.motif_echec else ""
    )
    notifier_organisations(
        session,
        [o for o in (p.payeur_org_id, p.beneficiaire_org_id) if o],
        type_="paiement",
        titre=titre,
        contenu=contenu,
        lien="/paiements",
        objet_id=str(p.id),
    )
