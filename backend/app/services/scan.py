"""Page publique de scan d'un QR : histoire du lot sans données privées, et contrôle anti-contrefaçon (§5.14)."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.conformite.regles import motif_scan_suspect
from app.core.securite import empreinte
from app.modeles import (
    Evenement,
    Lot,
    Organisation,
    Parcelle,
    PointControle,
    PointGps,
    QrScan,
    Transport,
)
from app.services import lots as service_lots
from app.services.alertes import creer_alerte, valeur_parametre
from app.services.geo import lat_lon

# Seules ces informations d'un événement sont publiées (pas de prix, de nom de personne, de numéro…)
DONNEES_PUBLIQUES = {
    "methode",
    "duree_jours",
    "humidite_finale_pct",
    "humidite_pct",
    "kor_lbs",
    "defauts_pct",
    "grainage_noix_kg",
    "centre",
    "entrepot",
    "sacs",
    "emballage",
    "conditionnement",
    "destination",
    "origine",
    "resultat",
    "type",
    "statut",
}


def _arrondi(position: tuple[float, float] | None, decimales: int) -> list[float] | None:
    return [round(position[0], decimales), round(position[1], decimales)] if position else None


def histoire(session: Session, lot: Lot) -> dict:
    origines = service_lots.origine_parcellaire(session, lot)
    ids_parcelles = {o["parcelle_id"] for o in origines}
    producteurs = []
    vus = set()
    parcelles_publiques = []
    for o in origines:
        p = session.get(Parcelle, o["parcelle_id"])
        # Position de la parcelle arrondie à ~1 km : on montre la zone, pas le champ exact d'un particulier
        centre = session.execute(
            select(
                func.ST_Y(func.ST_Centroid(Parcelle.geom)), func.ST_X(func.ST_Centroid(Parcelle.geom))
            ).where(Parcelle.id == p.id)
        ).one()
        parcelles_publiques.append(
            {
                "commune": p.commune,
                "superficie_ha": round(p.superficie_ha, 1),
                "mode": p.mode,
                "position": _arrondi(centre, 2),
            }
        )
        if p.organisation_id not in vus:
            vus.add(p.organisation_id)
            org = session.get(Organisation, p.organisation_id)
            producteurs.append(
                {
                    "id": str(org.id),
                    "nom": org.nom,
                    "commune": org.commune,
                    "verifie": org.kyc_statut == "verifie",
                    "histoire": (org.profil_public or {}).get("histoire"),
                    "pratiques": (org.profil_public or {}).get("pratiques", []),
                }
            )
    evts = session.scalars(
        select(Evenement).where(Evenement.lot_id == lot.id).order_by(Evenement.sequence)
    ).all()
    parcours = []
    acteurs = {}
    for e in evts:
        org = acteurs.get(e.acteur_org_id) or session.get(Organisation, e.acteur_org_id)
        acteurs[e.acteur_org_id] = org
        pc = session.get(PointControle, e.point_controle_id) if e.point_controle_id else None
        parcours.append(
            {
                "sequence": e.sequence,
                "type": e.type,
                "date": e.horodatage.isoformat(),
                "acteur": org.nom,
                "type_acteur": org.type_acteur,
                "commune": org.commune,
                "lieu": _arrondi(lat_lon(session, e.lieu), 3),
                "point_controle": pc.nom if pc else None,
                "quantite_kg": e.quantite_sortie_kg,
                "details": {k: v for k, v in (e.donnees or {}).items() if k in DONNEES_PUBLIQUES},
                "ancre": e.ancre,
            }
        )
    cooperatives = [
        {"nom": o.nom, "commune": o.commune, "histoire": (o.profil_public or {}).get("histoire")}
        for o in acteurs.values()
        if o.type_acteur == "cooperative"
    ]
    # Trajets : traces GPS échantillonnées (50 points au plus par transport)
    trajets = []
    for t in session.scalars(
        select(Transport).where(Transport.lot_id == lot.id).order_by(Transport.cree_le)
    ).all():
        points = session.scalars(
            select(PointGps).where(PointGps.transport_id == t.id).order_by(PointGps.horodatage)
        ).all()
        pas = max(1, len(points) // 50)
        trajets.append(
            {
                "origine": t.origine,
                "destination": t.destination,
                "statut": t.statut,
                "points": [_arrondi(lat_lon(session, p.geom), 4) for p in points[::pas]],
            }
        )
    recolte = next((e for e in evts if e.type in ("recolte", "collecte")), None)
    return {
        "code": lot.code,
        "filiere": lot.filiere,
        "statut": lot.statut,
        "grade": lot.grade,
        "quantite_kg": lot.quantite_kg_courante,
        "date_recolte": recolte.horodatage.date().isoformat() if recolte else None,
        "date_peremption": lot.date_peremption.isoformat() if lot.date_peremption else None,
        "communes": sorted({o["commune"] for o in origines if o["commune"]}),
        "nb_parcelles": len(ids_parcelles),
        "parcelles": parcelles_publiques,
        "producteurs": producteurs,
        "cooperatives": cooperatives,
        "parcours": parcours,
        "trajets": trajets,
        "certifications": [],  # P4
    }


def pays_visiteur(entetes) -> str | None:
    """Pays du visiteur d'après les en-têtes posés par le serveur frontal (pas de base GeoIP embarquée).

    Ordre : X-Pays-Client (frontal maison), X-Vercel-IP-Country (pays réel du visiteur quand l'interface est
    hébergée sur Vercel), puis CF-IPCountry. Derrière le relais de Vercel, CF-IPCountry décrit le SERVEUR de Vercel
    qui relaie la requête (ex. GB), pas le visiteur : on l'ignore alors, et « pays inconnu » vaut mieux qu'un faux
    pays (la règle « pays incohérent » ne conclut pas)."""
    pays = entetes.get("x-pays-client") or entetes.get("x-vercel-ip-country")
    if pays:
        return pays
    relaye_par_vercel = entetes.get("x-vercel-id") or entetes.get("x-vercel-forwarded-for")
    return None if relaye_par_vercel else entetes.get("cf-ipcountry")


def pays_destination(session: Session, lot: Lot) -> str | None:
    """Code pays (ISO 3166-1 alpha-2) de destination déclaré à l'export, s'il est connu."""
    e = session.scalar(
        select(Evenement)
        .where(Evenement.lot_id == lot.id, Evenement.type == "export")
        .order_by(Evenement.sequence)
    )
    return (e.donnees or {}).get("pays_destination") if e else None


def enregistrer_scan(
    session: Session, lot: Lot, ip: str | None, user_agent: str | None, pays: str | None = None
) -> QrScan:
    """Scan suspect si lot rappelé, trop de scans en une heure ou pays incohérent (SPEC §5.14).

    Le pays vient d'un en-tête posé par le serveur frontal (ex. CF-IPCountry) : pas de base GeoIP embarquée."""
    maximum = int(valeur_parametre(session, "qr_scans_max_heure", 50))
    depuis = datetime.now(UTC) - timedelta(hours=1)
    recents = session.scalar(
        select(func.count()).select_from(QrScan).where(QrScan.lot_id == lot.id, QrScan.horodatage >= depuis)
    )
    pays = pays.strip().upper()[:2] if pays and len(pays.strip()) == 2 else None
    motif = motif_scan_suspect(
        statut_lot=lot.statut,
        scans_derniere_heure=recents + 1,
        maximum_heure=maximum,
        pays=pays,
        pays_destination=pays_destination(session, lot),
    )
    scan = QrScan(
        lot_id=lot.id,
        ip_hash=empreinte(ip) if ip else None,
        user_agent_hash=empreinte(user_agent) if user_agent else None,
        pays=pays,
        suspect=motif is not None,
        motif=motif,
    )
    session.add(scan)
    if motif:
        creer_alerte(
            session,
            "contrefacon",
            f"Lot {lot.code} : {motif}",
            organisation_id=lot.proprietaire_org_id,
            lot_id=lot.id,
            objet_type="lot",
            objet_id=lot.id,
            gravite="haute",
            details={"scans_derniere_heure": recents + 1},
            cle=f"contrefacon:{lot.id}",
        )
    session.flush()
    return scan
