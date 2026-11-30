"""Création et vérification des alertes (déviation, froid, délais, péremption, rappels pesticides, bilan)."""

import uuid
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modeles import ActiviteCulturale, Alerte, Intrant, Lot, Parametre, Parcelle
from app.services import regles

STATUTS_CLOS = ("fusionne", "divise", "exporte", "rappele")


def valeur_parametre(session: Session, cle: str, defaut):
    p = session.get(Parametre, cle)
    return p.valeur if p is not None else defaut


def creer_alerte(
    session: Session,
    type_: str,
    message: str,
    *,
    organisation_id: uuid.UUID | None = None,
    lot_id: uuid.UUID | None = None,
    objet_type: str | None = None,
    objet_id: uuid.UUID | str | None = None,
    gravite: str = "moyenne",
    details: dict | None = None,
    cle: str | None = None,
) -> Alerte | None:
    """Crée une alerte, sauf si une alerte ouverte porte déjà la même clé (pas de doublon)."""
    if cle is not None:
        existante = session.scalar(select(Alerte).where(Alerte.cle == cle, Alerte.statut == "ouverte"))
        if existante is not None:
            # On garde la dernière information connue (ex. distance maximale atteinte)
            if details:
                existante.details = {**existante.details, **details}
            return None
    alerte = Alerte(
        type=type_,
        message=message,
        organisation_id=organisation_id,
        lot_id=lot_id,
        objet_type=objet_type,
        objet_id=str(objet_id) if objet_id else None,
        gravite=gravite,
        details=details or {},
        cle=cle,
    )
    session.add(alerte)
    session.flush()
    return alerte


def verifier_peremptions(session: Session, aujourd_hui: date) -> list[Alerte]:
    """Alerte J-7 pour les lots actifs proches de leur date de péremption (A4.8)."""
    jours = int(valeur_parametre(session, "alerte_peremption_jours", 7))
    creees = []
    lots = session.scalars(
        select(Lot).where(Lot.date_peremption.is_not(None), Lot.statut.not_in(STATUTS_CLOS))
    ).all()
    for lot in lots:
        if regles.alerte_peremption(lot.date_peremption, aujourd_hui, jours):
            restant = (lot.date_peremption - aujourd_hui).days
            a = creer_alerte(
                session,
                "peremption",
                f"Le lot {lot.code} arrive à péremption le {lot.date_peremption:%d/%m/%Y} (J-{restant})",
                organisation_id=lot.detenteur_org_id,
                lot_id=lot.id,
                objet_type="lot",
                objet_id=lot.id,
                gravite="haute" if restant <= 2 else "moyenne",
                details={"date_peremption": lot.date_peremption.isoformat(), "jours_restants": restant},
                cle=f"peremption:{lot.id}",
            )
            if a:
                creees.append(a)
    return creees


def verifier_rappels_pesticides(session: Session, aujourd_hui: date) -> list[Alerte]:
    """Rappel à J-1 de la fin du délai avant récolte d'un pesticide (A3.9)."""
    creees = []
    lignes = session.execute(
        select(Intrant, ActiviteCulturale, Parcelle)
        .join(ActiviteCulturale, Intrant.activite_id == ActiviteCulturale.id)
        .join(Parcelle, ActiviteCulturale.parcelle_id == Parcelle.id)
        .where(Intrant.categorie == "pesticide", Intrant.delai_avant_recolte_j.is_not(None))
    ).all()
    for intrant, activite, parcelle in lignes:
        if regles.rappel_du_jour(activite.date, intrant.delai_avant_recolte_j, aujourd_hui):
            autorisee = regles.date_recolte_autorisee(activite.date, intrant.delai_avant_recolte_j)
            a = creer_alerte(
                session,
                "rappel_pesticide",
                f"Parcelle {parcelle.nom} : récolte autorisée à partir de demain ({autorisee:%d/%m/%Y}) "
                f"après le traitement {intrant.nom}",
                organisation_id=parcelle.organisation_id,
                objet_type="parcelle",
                objet_id=parcelle.id,
                gravite="faible",
                details={"intrant": intrant.nom, "date_recolte_autorisee": autorisee.isoformat()},
                cle=f"rappel_pesticide:{intrant.id}",
            )
            if a:
                creees.append(a)
    return creees
