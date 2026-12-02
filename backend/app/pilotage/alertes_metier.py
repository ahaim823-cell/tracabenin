"""Les 5 types d'alertes déclenchées par les règles métier (A14.2) et leur envoi en notification.

Tâche quotidienne (déclenchée par POST /notifications/verifier-regles, ou par le bouton de l'administration :
pas de planificateur en démonstration) :
1. météo : fortes pluies, chaleur extrême ou sécheresse prévues dans la commune d'une exploitation [météo SIMULÉE] ;
2. prix : baisse du prix de référence bord-champ d'une filière de plus de 10 % sur un mois ;
3. non-conformité : action corrective non close à l'échéance ;
4. retard de transport : transport en cours au-delà du délai maximal de la filière ;
5. certificat expirant : J-30 et expiration (règle de P4, réutilisée).
Puis toutes les alertes non encore notifiées sont envoyées aux utilisateurs de leur organisation.
"""

from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.conformite.certifications import verifier_expirations
from app.conformite.notifications import notifier_organisations
from app.ia import meteo
from app.modeles import Alerte, Exploitation, Filiere, Lot, NonConformite, Parcelle, PrixReference, Transport
from app.services.alertes import creer_alerte

SEUIL_BAISSE_PRIX = 0.10

LIENS = {
    "meteo": "/ia/previsions",
    "prix": "/prix",
    "non_conformite": "/non-conformites",
    "retard_transport": "/transports",
    "delai": "/transports",
    "expiration_certificat": "/certifications",
}


def baisse_prix(actuel: float, precedent: float, seuil: float = SEUIL_BAISSE_PRIX) -> bool:
    """Alerte si (précédent − actuel) / précédent > seuil (baisse strictement supérieure à 10 %)."""
    if precedent <= 0:
        return False
    return (precedent - actuel) / precedent > seuil


def transport_en_retard(depart: datetime, maintenant: datetime, delai_h: float | None) -> bool:
    """Transport non livré dont la durée écoulée dépasse le délai maximal de l'étape « transport »."""
    if delai_h is None:
        return False
    return (maintenant - depart).total_seconds() / 3600 > delai_h


def _meteo(session: Session, aujourd_hui: date) -> int:
    n = 0
    lignes = session.execute(
        select(Exploitation.organisation_id, Exploitation.commune)
        .where(Exploitation.commune.is_not(None))
        .distinct()
    ).all()
    par_commune: dict[str, set] = {}
    for org_id, commune in lignes:
        par_commune.setdefault(commune, set()).add(org_id)
    for commune, orgs in par_commune.items():
        m = meteo.meteo_commune(commune, aujourd_hui)
        # Une alerte par type (la plus proche) : pas une notification par jour de prévision
        premieres: dict[str, dict] = {}
        for a in m.get("alertes", []):
            premieres.setdefault(a["type"], a)
        for a in premieres.values():
            for org_id in orgs:
                if creer_alerte(
                    session,
                    "meteo",
                    f"{commune} : {a['message']} (météo SIMULÉE)",
                    organisation_id=org_id,
                    gravite="moyenne",
                    details={"commune": commune, "type": a["type"], "date": a["date"], "simule": True},
                    cle=f"meteo:{org_id}:{a['type']}:{a['date']}",
                ):
                    n += 1
    return n


def _prix(session: Session) -> int:
    n = 0
    for f in session.scalars(select(Filiere.code)).all():
        serie = session.scalars(
            select(PrixReference)
            .where(PrixReference.filiere == f, PrixReference.marche == "bord_champ")
            .order_by(PrixReference.date.desc())
            .limit(2)
        ).all()
        if len(serie) < 2 or not baisse_prix(serie[0].prix_fcfa_kg, serie[1].prix_fcfa_kg):
            continue
        actuel, precedent = serie[0], serie[1]
        baisse = (precedent.prix_fcfa_kg - actuel.prix_fcfa_kg) / precedent.prix_fcfa_kg
        producteurs = session.scalars(
            select(Parcelle.organisation_id).where(Parcelle.filiere == f).distinct()
        ).all()
        for org_id in producteurs:
            if creer_alerte(
                session,
                "prix",
                f"Prix bord-champ {f} en baisse de {baisse:.0%} : {actuel.prix_fcfa_kg:.0f} FCFA/kg "
                f"({actuel.date:%m/%Y}) contre {precedent.prix_fcfa_kg:.0f} FCFA/kg",
                organisation_id=org_id,
                gravite="faible",
                details={"filiere": f, "baisse": round(baisse, 4)},
                cle=f"prix:{org_id}:{f}:{actuel.date.isoformat()}",
            ):
                n += 1
    return n


def _non_conformites(session: Session, aujourd_hui: date) -> int:
    n = 0
    for nc in session.scalars(
        select(NonConformite).where(NonConformite.statut != "cloturee", NonConformite.echeance < aujourd_hui)
    ).all():
        if creer_alerte(
            session,
            "non_conformite",
            f"Non-conformité {nc.gravite} non close à l'échéance du {nc.echeance:%d/%m/%Y} : {nc.description[:200]}",
            organisation_id=nc.organisation_id,
            lot_id=nc.lot_id,
            objet_type="non_conformite",
            objet_id=nc.id,
            gravite="haute" if nc.gravite == "critique" else "moyenne",
            cle=f"nc_echeance:{nc.id}",
        ):
            n += 1
    return n


def _retards(session: Session, maintenant: datetime) -> int:
    n = 0
    delais = {
        f.code: (f.delais_etapes_h or {}).get("transport") for f in session.scalars(select(Filiere)).all()
    }
    for t, lot in session.execute(
        select(Transport, Lot)
        .join(Lot, Lot.id == Transport.lot_id)
        .where(Transport.statut == "en_cours", Transport.depart_le.is_not(None))
    ).all():
        delai = delais.get(lot.filiere)
        if not transport_en_retard(t.depart_le, maintenant, delai):
            continue
        heures = (maintenant - t.depart_le).total_seconds() / 3600
        for org_id in {t.transporteur_org_id, lot.proprietaire_org_id}:
            if creer_alerte(
                session,
                "retard_transport",
                f"Lot {lot.code} : en transit depuis {heures:.0f} h (maximum {delai} h)",
                organisation_id=org_id,
                lot_id=lot.id,
                objet_type="transport",
                objet_id=t.id,
                gravite="haute",
                details={"duree_h": round(heures, 1), "delai_max_h": delai},
                cle=f"retard:{t.id}:{org_id}",
            ):
                n += 1
    return n


def notifier_alertes(session: Session) -> int:
    """Envoie en notification chaque alerte pas encore notifiée (une notification par utilisateur)."""
    alertes = session.scalars(
        select(Alerte).where(Alerte.notifiee.is_(False), Alerte.organisation_id.is_not(None)).limit(2000)
    ).all()
    for a in alertes:
        notifier_organisations(
            session,
            [a.organisation_id],
            type_=f"alerte_{a.type}"[:30],
            titre=f"Alerte : {a.type.replace('_', ' ')}",
            contenu=a.message,
            lien=LIENS.get(a.type, "/alertes"),
            objet_id=str(a.id),
            sms=a.gravite == "haute",
        )
        a.notifiee = True
    session.flush()
    return len(alertes)


def verifier_regles(
    session: Session, aujourd_hui: date | None = None, maintenant: datetime | None = None
) -> dict:
    aujourd_hui = aujourd_hui or date.today()
    maintenant = maintenant or datetime.now(UTC)
    resultat = {
        "meteo": _meteo(session, aujourd_hui),
        "prix": _prix(session),
        "non_conformite": _non_conformites(session, aujourd_hui),
        "retard_transport": _retards(session, maintenant),
        "certificat_expirant": len(verifier_expirations(session, aujourd_hui)["rappels_j30"]),
    }
    resultat["notifiees"] = notifier_alertes(session)
    return resultat
