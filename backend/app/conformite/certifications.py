"""Certifications : demande, workflow d'audit (machine à états), émission, expiration et rappel J-30."""

import secrets
import uuid
from datetime import UTC, date, datetime

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.conformite import etats
from app.conformite.notifications import notifier_organisations
from app.conformite.regles import date_expiration, statut_expiration
from app.core.erreurs import ErreurMetier
from app.modeles import Audit, Certification, Evenement, Lot, Organisation, Standard, Utilisateur
from app.services import lots as service_lots
from app.services.alertes import creer_alerte


def organisations_chaine(session: Session, lot: Lot) -> set[uuid.UUID]:
    """Organisations ayant porté le lot : producteurs d'origine, acteurs des événements, détenteur, propriétaire."""
    ids = {lot.detenteur_org_id, lot.proprietaire_org_id}
    ids |= {uuid.UUID(o["organisation_id"]) for o in service_lots.origine_parcellaire(session, lot)}
    lots_ids = [lot.id] + [a.id for a in service_lots.ascendants(session, lot)]
    ids |= set(session.scalars(select(Evenement.acteur_org_id).where(Evenement.lot_id.in_(lots_ids))).all())
    return ids


def certifications_valides(
    session: Session, lot: Lot, aujourd_hui: date | None = None
) -> list[Certification]:
    """Certificats émis et non expirés du lot (ou de ses ascendants) et des organisations de sa chaîne."""
    aujourd_hui = aujourd_hui or date.today()
    lots_ids = [lot.id] + [a.id for a in service_lots.ascendants(session, lot)]
    orgs = organisations_chaine(session, lot)
    certs = session.scalars(
        select(Certification).where(
            Certification.statut == "emise",
            or_(Certification.lot_id.in_(lots_ids), Certification.organisation_id.in_(orgs)),
        )
    ).all()
    return [c for c in certs if statut_expiration(c.expire_le, aujourd_hui) != "expiree"]


def demander(
    session: Session,
    utilisateur: Utilisateur,
    standard: str,
    certificateur: Organisation,
    *,
    organisation_id: uuid.UUID | None,
    lot: Lot | None,
    fichier_id: uuid.UUID | None,
) -> Certification:
    if session.get(Standard, standard) is None:
        raise ErreurMetier(422, "standard_inconnu", f"Norme inconnue : {standard}")
    if certificateur.type_acteur not in ("certificateur", "laboratoire", "institution"):
        raise ErreurMetier(422, "certificateur_invalide", "L'organisme choisi n'est pas un certificateur")
    c = Certification(
        standard=standard,
        organisation_id=organisation_id,
        lot_id=lot.id if lot else None,
        certificateur_org_id=certificateur.id,
        fichier_id=fichier_id,
        demandee_par=utilisateur.id,
        statut="demandee",
    )
    session.add(c)
    session.flush()
    session.add(Audit(certification_id=c.id, etape="demander", de_statut="", vers_statut="demandee"))
    notifier_organisations(
        session,
        [certificateur.id],
        type_="certification",
        titre="Nouvelle demande de certification",
        contenu=f"Demande {standard.upper()} à instruire.",
        lien="/certifications",
        objet_id=str(c.id),
    )
    return c


def appliquer_action(
    session: Session,
    c: Certification,
    action: str,
    inspecteur: Utilisateur | None,
    rapport: dict | None = None,
    aujourd_hui: date | None = None,
) -> Audit:
    """Transition de la machine à états ; l'émission fixe numéro, dates d'émission et d'expiration."""
    try:
        nouveau = etats.transition(c.statut, action)
    except etats.TransitionIllegale as e:
        raise ErreurMetier(409, "transition_illegale", str(e)) from e
    if action == "valider" and rapport is not None and rapport.get("conforme") is False:
        raise ErreurMetier(422, "rapport_non_conforme", "Rapport non conforme : utiliser « refuser »")
    audit = Audit(
        certification_id=c.id,
        etape=action,
        de_statut=c.statut,
        vers_statut=nouveau,
        inspecteur_id=inspecteur.id if inspecteur else None,
        rapport=rapport or {},
    )
    c.statut = nouveau
    if action == "emettre":
        aujourd_hui = aujourd_hui or date.today()
        std = session.get(Standard, c.standard)
        c.emise_le = aujourd_hui
        c.expire_le = date_expiration(aujourd_hui, std.duree_validite_mois)
        c.numero = f"TB-CERT-{c.standard.upper()}-{aujourd_hui.year}-{secrets.token_hex(3).upper()}"
        c.rappel_j30_le = None
    session.add(audit)
    session.flush()
    titulaire = c.organisation_id or (session.get(Lot, c.lot_id).proprietaire_org_id if c.lot_id else None)
    notifier_organisations(
        session,
        [titulaire],
        type_="certification",
        titre=f"Certification {c.standard.upper()} : {nouveau}",
        contenu=f"Votre demande de certification {c.standard.upper()} est passée au statut « {nouveau} ».",
        lien="/certifications",
        objet_id=str(c.id),
    )
    return audit


def verifier_expirations(session: Session, aujourd_hui: date | None = None) -> dict:
    """Passe en `expiree` les certificats échus ; rappel (alerte + notification + SMS simulé) à J-30, une fois."""
    aujourd_hui = aujourd_hui or date.today()
    expirees, rappels = [], []
    for c in session.scalars(select(Certification).where(Certification.statut == "emise")).all():
        etat = statut_expiration(c.expire_le, aujourd_hui)
        titulaire = c.organisation_id or (
            session.get(Lot, c.lot_id).proprietaire_org_id if c.lot_id else None
        )
        if etat == "expiree":
            session.add(
                Audit(
                    certification_id=c.id,
                    etape="expirer",
                    de_statut=c.statut,
                    vers_statut=etats.transition(c.statut, "expirer"),
                    rapport={"automatique": True, "date": aujourd_hui.isoformat()},
                )
            )
            c.statut = "expiree"
            expirees.append(c)
            notifier_organisations(
                session,
                [titulaire],
                type_="expiration",
                titre=f"Certificat {c.standard.upper()} expiré",
                contenu=f"Le certificat {c.numero} a expiré le {c.expire_le:%d/%m/%Y}.",
                lien="/certifications",
                objet_id=str(c.id),
                sms=True,
            )
        elif etat == "a_renouveler" and c.rappel_j30_le is None:
            jours = (c.expire_le - aujourd_hui).days
            c.rappel_j30_le = datetime.now(UTC)
            rappels.append(c)
            alerte = creer_alerte(
                session,
                "expiration_certificat",
                f"Certificat {c.standard.upper()} {c.numero} : expire dans {jours} jours ({c.expire_le:%d/%m/%Y})",
                organisation_id=titulaire,
                objet_type="certification",
                objet_id=c.id,
                gravite="moyenne",
                cle=f"expiration:{c.id}",
            )
            if alerte is not None:
                alerte.notifiee = True  # notifiée juste en dessous (pas de doublon par la tâche P6)
            notifier_organisations(
                session,
                [titulaire],
                type_="expiration",
                titre=f"Certificat {c.standard.upper()} à renouveler",
                contenu=f"Le certificat {c.numero} expire le {c.expire_le:%d/%m/%Y} (dans {jours} jours).",
                lien="/certifications",
                objet_id=str(c.id),
                sms=True,
            )
    session.flush()
    return {"expirees": [str(c.id) for c in expirees], "rappels_j30": [str(c.id) for c in rappels]}
