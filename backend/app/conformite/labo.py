"""Analyses de laboratoire (A8.3) et non-conformités (A8.8).

Un résultat au-dessus de la limite UE rend l'analyse non conforme et ouvre automatiquement une non-conformité
(action corrective à définir, échéance) avec alerte et notification des acteurs du lot.
Le simulateur de laboratoire produit des résultats déterministes marqués [SIMULÉ]."""

import hashlib
import uuid
from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.conformite.notifications import notifier_organisations
from app.conformite.referentiel import LIMITES_LABO, est_conforme, limite_labo
from app.core.erreurs import ErreurMetier
from app.modeles import AnalyseLabo, Lot, NonConformite, Organisation, Utilisateur
from app.services.alertes import creer_alerte

ECHEANCE_JOURS = {"mineure": 60, "majeure": 30, "critique": 7}


def gravite_depassement(resultat: float, limite: float) -> str:
    """Majeure jusqu'à 2 × la limite, critique au-delà."""
    return "critique" if resultat > 2 * limite else "majeure"


def ouvrir_non_conformite(
    session: Session,
    *,
    objet_type: str,
    objet_id: str,
    organisation_id: uuid.UUID,
    description: str,
    gravite: str,
    lot_id: uuid.UUID | None = None,
    echeance: date | None = None,
    action_corrective: str | None = None,
    origine: str = "manuelle",
    utilisateur: Utilisateur | None = None,
) -> NonConformite:
    if gravite not in ECHEANCE_JOURS:
        raise ErreurMetier(422, "gravite_invalide", "Gravité : mineure, majeure ou critique")
    nc = NonConformite(
        objet_type=objet_type,
        objet_id=objet_id,
        lot_id=lot_id,
        organisation_id=organisation_id,
        description=description,
        gravite=gravite,
        action_corrective=action_corrective,
        echeance=echeance or date.today() + timedelta(days=ECHEANCE_JOURS[gravite]),
        origine=origine,
        creee_par=utilisateur.id if utilisateur else None,
        statut="ouverte",
    )
    session.add(nc)
    session.flush()
    notifier_organisations(
        session,
        [organisation_id],
        type_="non_conformite",
        titre=f"Non-conformité {gravite}",
        contenu=f"{description} Action corrective attendue avant le {nc.echeance:%d/%m/%Y}.",
        lien="/non-conformites",
        objet_id=str(nc.id),
    )
    return nc


def enregistrer_analyse(
    session: Session,
    lot: Lot,
    laboratoire: Organisation,
    type_: str,
    resultat: float,
    *,
    utilisateur: Utilisateur | None,
    fichier_id: uuid.UUID | None = None,
    simule: bool = False,
    preleve_le: date | None = None,
) -> AnalyseLabo:
    if type_ not in LIMITES_LABO:
        raise ErreurMetier(422, "type_analyse", f"Type d'analyse inconnu : {type_}")
    if resultat < 0:
        raise ErreurMetier(422, "resultat_invalide", "Le résultat doit être positif")
    limite, unite, reference = limite_labo(type_, lot.filiere)
    a = AnalyseLabo(
        lot_id=lot.id,
        laboratoire_org_id=laboratoire.id,
        type=type_,
        resultat=resultat,
        limite=limite,
        unite=unite,
        conforme=est_conforme(resultat, limite),
        reference_limite=reference,
        fichier_id=fichier_id,
        simule=simule,
        preleve_le=preleve_le,
        saisi_par=utilisateur.id if utilisateur else None,
    )
    session.add(a)
    session.flush()
    if not a.conforme:
        gravite = gravite_depassement(resultat, limite)
        texte = f"Lot {lot.code} : {type_.replace('_', ' ')} = {resultat:g} {unite} pour une limite de {limite:g} {unite}."
        ouvrir_non_conformite(
            session,
            objet_type="lot",
            objet_id=str(lot.id),
            lot_id=lot.id,
            organisation_id=lot.proprietaire_org_id,
            description=texte,
            gravite=gravite,
            origine="analyse_labo",
            utilisateur=utilisateur,
        )
        creer_alerte(
            session,
            "analyse_non_conforme",
            texte,
            organisation_id=lot.proprietaire_org_id,
            lot_id=lot.id,
            objet_type="analyse_labo",
            objet_id=a.id,
            gravite="haute",
            cle=f"labo:{a.id}",
        )
        if lot.detenteur_org_id != lot.proprietaire_org_id:
            notifier_organisations(
                session,
                [lot.detenteur_org_id],
                type_="non_conformite",
                titre="Analyse non conforme",
                contenu=texte,
                lien=f"/lots/{lot.code}",
                objet_id=str(lot.id),
            )
    return a


def resultat_simule(code_lot: str, type_: str, filiere: str, depassement: bool) -> float:
    """[SIMULÉ] Résultat déterministe : entre 10 % et 80 % de la limite, ou entre 1,2 et 1,8 × si `depassement`."""
    limite, _, _ = limite_labo(type_, filiere)
    u = int(hashlib.sha256(f"{code_lot}:{type_}".encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
    facteur = 1.2 + 0.6 * u if depassement else 0.1 + 0.7 * u
    return round(limite * facteur, 3)
