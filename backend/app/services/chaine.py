"""Transferts à double signature, transports (GPS, déviation, livraison) et mesures IoT."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.erreurs import ErreurMetier, interdit, introuvable
from app.formules.haversine import distance_a_itineraire_km
from app.modeles import (
    DidDocument,
    Filiere,
    Lot,
    MesureIot,
    Organisation,
    PointGps,
    Transfert,
    Transport,
    Utilisateur,
)
from app.services import regles
from app.services.alertes import creer_alerte, valeur_parametre
from app.services.geo import points_ligne, wkt_ligne, wkt_point
from app.services.identite_numerique import did_de, signer, verifier_signature
from app.services.lots import STATUTS_CLOS, ajouter_evenement

# --- Transferts (SPEC §5.8) ----------------------------------------------------------------------------


def creer_transfert(
    session: Session, lot: Lot, cedant: Organisation, cessionnaire: Organisation, type_: str
) -> Transfert:
    if type_ == "garde" and lot.detenteur_org_id != cedant.id:
        raise interdit("Seul le détenteur peut céder la garde du lot")
    if type_ == "propriete" and lot.proprietaire_org_id != cedant.id:
        raise interdit("Seul le propriétaire peut céder la propriété du lot")
    if cedant.id == cessionnaire.id:
        raise ErreurMetier(422, "transfert_invalide", "Le cédant et le cessionnaire sont identiques")
    if lot.statut in STATUTS_CLOS:
        raise ErreurMetier(409, "lot_clos", f"Le lot {lot.code} est {lot.statut}")
    en_cours = session.scalar(
        select(Transfert).where(Transfert.lot_id == lot.id, Transfert.statut == "en_attente")
    )
    if en_cours is not None:
        raise ErreurMetier(409, "transfert_en_cours", "Un transfert de ce lot attend déjà une signature")
    t = Transfert(
        lot_id=lot.id, de_org_id=cedant.id, vers_org_id=cessionnaire.id, type=type_, message_signe={}
    )
    session.add(t)
    session.flush()
    # Le message signé lie le transfert à l'état exact du lot (H_n) au moment de la proposition
    t.message_signe = {
        "transfert": str(t.id),
        "lot": lot.code,
        "hash_lot": lot.hash_courant,
        "de": did_de(session, cedant).did,
        "vers": did_de(session, cessionnaire).did,
        "type": type_,
    }
    t.signature_cedant = signer(session, cedant, t.message_signe)
    session.flush()
    return t


def signer_transfert(
    session: Session,
    t: Transfert,
    cessionnaire: Organisation,
    utilisateur: Utilisateur | None,
    horodatage: datetime | None = None,
) -> Transfert:
    """Signature du cessionnaire ; le transfert devient effectif si les deux signatures sont valides."""
    if t.statut != "en_attente":
        raise ErreurMetier(409, "transfert_clos", f"Transfert déjà {t.statut}")
    if t.vers_org_id != cessionnaire.id:
        raise interdit("Seul le cessionnaire peut signer ce transfert")
    lot = session.get(Lot, t.lot_id)
    if lot.hash_courant != t.message_signe["hash_lot"]:
        raise ErreurMetier(
            409,
            "lot_modifie",
            "Le lot a changé depuis la proposition : le cédant doit proposer un nouveau transfert",
        )
    t.signature_cessionnaire = signer(session, cessionnaire, t.message_signe)
    cedant = session.get(Organisation, t.de_org_id)
    if not transfert_valide(session, t):
        raise ErreurMetier(409, "signature_invalide", "Signature invalide : transfert sans effet")
    if t.type == "garde":
        lot.detenteur_org_id = cessionnaire.id
    else:
        lot.proprietaire_org_id = cessionnaire.id
    t.statut = "effectif"
    t.effectif_le = horodatage or datetime.now(UTC)
    ajouter_evenement(
        session,
        lot,
        "transfert",
        cessionnaire,
        utilisateur,
        horodatage=t.effectif_le,
        donnees={"type": t.type, "de": cedant.nom, "vers": cessionnaire.nom, "transfert": str(t.id)},
        signatures={
            "message": t.message_signe,
            "cedant": t.signature_cedant,
            "cessionnaire": t.signature_cessionnaire,
            "algorithme": "ECDSA P-256 / SHA-256 sur JSON canonique RFC 8785",
        },
    )
    return t


def transfert_valide(session: Session, t: Transfert) -> bool:
    """Les deux signatures doivent être présentes et vérifiées avec les clés publiques des DID."""
    if not t.signature_cedant or not t.signature_cessionnaire:
        return False
    cle_de = session.scalar(
        select(DidDocument.cle_publique).where(DidDocument.organisation_id == t.de_org_id)
    )
    cle_vers = session.scalar(
        select(DidDocument.cle_publique).where(DidDocument.organisation_id == t.vers_org_id)
    )
    return bool(
        cle_de
        and cle_vers
        and verifier_signature(cle_de, t.message_signe, t.signature_cedant)
        and verifier_signature(cle_vers, t.message_signe, t.signature_cessionnaire)
    )


# --- Transports -------------------------------------------------------------------------------------------


def creer_transport(
    session: Session,
    lot: Lot,
    org: Organisation,
    utilisateur: Utilisateur | None,
    *,
    transporteur: Organisation,
    vehicule: str,
    chauffeur: str,
    itineraire: list[tuple[float, float]],
    origine: str | None,
    destination: str | None,
    depart_le: datetime | None,
) -> Transport:
    if lot.detenteur_org_id != org.id:
        raise interdit("Seul le détenteur du lot organise son transport")
    if session.scalar(select(Transport).where(Transport.lot_id == lot.id, Transport.statut != "livre")):
        raise ErreurMetier(409, "transport_en_cours", "Ce lot a déjà un transport en cours")
    depart = depart_le or datetime.now(UTC)
    t = Transport(
        lot_id=lot.id,
        transporteur_org_id=transporteur.id,
        vehicule=vehicule,
        chauffeur=chauffeur,
        origine=origine,
        destination=destination,
        itineraire_prevu=wkt_ligne(itineraire),
        statut="en_cours",
        depart_le=depart,
    )
    session.add(t)
    session.flush()
    ajouter_evenement(
        session,
        lot,
        "transport",
        org,
        utilisateur,
        horodatage=depart,
        lieu=itineraire[0],
        donnees={
            "transport": str(t.id),
            "vehicule": vehicule,
            "chauffeur": chauffeur,
            "transporteur": transporteur.nom,
            "origine": origine,
            "destination": destination,
        },
    )
    return t


def exiger_acteur_transport(session: Session, t: Transport, org_id: uuid.UUID | None, admin: bool) -> Lot:
    lot = session.get(Lot, t.lot_id)
    if not admin and org_id not in (t.transporteur_org_id, lot.detenteur_org_id):
        raise interdit("Réservé au transporteur et au détenteur du lot")
    return lot


def enregistrer_points_gps(
    session: Session, t: Transport, points: list[tuple[float, float, datetime]], simule: bool = False
) -> dict:
    """Enregistre les positions et alerte si l'une est à plus de D km de l'itinéraire prévu (SPEC §5.6)."""
    if t.statut == "livre":
        raise ErreurMetier(409, "transport_livre", "Transport déjà livré")
    itineraire = points_ligne(session, t.itineraire_prevu)
    d_max = float(valeur_parametre(session, "deviation_itineraire_km", 5))
    lot = session.get(Lot, t.lot_id)
    max_distance = 0.0
    deviations = 0
    for lat, lon, h in points:
        d = distance_a_itineraire_km((lat, lon), itineraire)
        max_distance = max(max_distance, d)
        session.add(
            PointGps(
                transport_id=t.id,
                horodatage=h if h.tzinfo else h.replace(tzinfo=UTC),
                geom=wkt_point(lat, lon),
                distance_itineraire_km=round(d, 3),
                simule=simule,
            )
        )
        if d > d_max:
            deviations += 1
            creer_alerte(
                session,
                "deviation",
                f"Lot {lot.code} : le véhicule {t.vehicule} s'écarte de {d:.1f} km de l'itinéraire prévu "
                f"(maximum {d_max:g} km)",
                organisation_id=lot.detenteur_org_id,
                lot_id=lot.id,
                objet_type="transport",
                objet_id=t.id,
                gravite="haute",
                details={"distance_km": round(d, 2), "lat": lat, "lon": lon, "d_max_km": d_max},
                cle=f"deviation:{t.id}",
            )
    session.flush()
    return {
        "points": len(points),
        "distance_max_km": round(max_distance, 3),
        "points_en_deviation": deviations,
    }


def enregistrer_mesures(
    session: Session,
    *,
    transport: Transport | None,
    entrepot_id: uuid.UUID | None,
    mesures: list[tuple[str, float, datetime, str]],
) -> dict:
    """SIMULÉ : mesures de capteurs. Contrôle de la chaîne du froid (ananas), des chocs et des ouvertures."""
    lot = session.get(Lot, transport.lot_id) if transport else None
    for type_, valeur, h, capteur in mesures:
        session.add(
            MesureIot(
                transport_id=transport.id if transport else None,
                entrepot_id=entrepot_id,
                capteur=capteur,
                type=type_,
                valeur=valeur,
                horodatage=h if h.tzinfo else h.replace(tzinfo=UTC),
                simule=True,
            )
        )
    session.flush()
    alertes = []
    if transport is None or lot is None:
        return {"mesures": len(mesures), "alertes": alertes}
    froid = valeur_parametre(
        session, "chaine_froid", {"temperature_max_c": 12, "duree_max_min": 30, "filieres": ["ananas"]}
    )
    if lot.filiere in froid.get("filieres", ["ananas"]):
        temperatures = session.execute(
            select(MesureIot.horodatage, MesureIot.valeur).where(
                MesureIot.transport_id == transport.id, MesureIot.type == "temperature"
            )
        ).all()
        periodes = regles.periodes_rupture_froid(
            [(h, v) for h, v in temperatures], froid["temperature_max_c"], froid["duree_max_min"]
        )
        for debut, fin in periodes:
            a = creer_alerte(
                session,
                "froid",
                f"Lot {lot.code} : rupture de la chaîne du froid (> {froid['temperature_max_c']} °C pendant "
                f"{(fin - debut).total_seconds() / 60:.0f} min)",
                organisation_id=lot.detenteur_org_id,
                lot_id=lot.id,
                objet_type="transport",
                objet_id=transport.id,
                gravite="haute",
                details={"debut": debut.isoformat(), "fin": fin.isoformat()},
                cle=f"froid:{transport.id}:{debut.isoformat()}",
            )
            if a:
                alertes.append(a.type)
    choc_max = float(valeur_parametre(session, "choc_max_g", 4))
    for type_, valeur, h, _ in mesures:
        if (type_ == "choc" and valeur > choc_max) or (type_ == "ouverture" and valeur >= 1):
            a = creer_alerte(
                session,
                type_,
                f"Lot {lot.code} : {'choc de ' + format(valeur, 'g') + ' g' if type_ == 'choc' else 'ouverture du contenant'} "
                f"pendant le transport",
                organisation_id=lot.detenteur_org_id,
                lot_id=lot.id,
                objet_type="transport",
                objet_id=transport.id,
                gravite="moyenne",
                details={"valeur": valeur, "horodatage": h.isoformat()},
                cle=f"{type_}:{transport.id}:{h.isoformat()}",
            )
            if a:
                alertes.append(a.type)
    return {"mesures": len(mesures), "alertes": alertes}


def livrer(
    session: Session,
    t: Transport,
    org: Organisation,
    utilisateur: Utilisateur | None,
    *,
    code_scanne: str,
    signature_nom: str,
    signature_image: str | None,
    photo_fichier_id: uuid.UUID | None,
    position: tuple[float, float] | None,
    horodatage: datetime | None,
) -> Transport:
    """Preuve de livraison : photo + signature + scan du QR du lot (A5.6)."""
    lot = session.get(Lot, t.lot_id)
    if t.statut == "livre":
        raise ErreurMetier(409, "transport_livre", "Transport déjà livré")
    if code_scanne.strip().upper() != lot.code:
        raise ErreurMetier(422, "code_incorrect", "Le QR scanné ne correspond pas au lot transporté")
    if not photo_fichier_id:
        raise ErreurMetier(422, "photo_requise", "La photo de livraison est obligatoire")
    arrivee = horodatage or datetime.now(UTC)
    arrivee = arrivee if arrivee.tzinfo else arrivee.replace(tzinfo=UTC)
    t.statut = "livre"
    t.arrivee_le = arrivee
    t.preuve_livraison = {
        "code_scanne": code_scanne.strip().upper(),
        "signature_nom": signature_nom,
        "signature_image": signature_image,
        "photo_fichier_id": str(photo_fichier_id),
        "position": list(position) if position else None,
        "recu_par": org.nom,
        "horodatage": arrivee.isoformat(),
    }
    filiere = session.get(Filiere, lot.filiere)
    delai = (filiere.delais_etapes_h or {}).get("transport")
    if t.depart_le and regles.depassement_delai(t.depart_le, arrivee, delai):
        duree = regles.duree_heures(t.depart_le, arrivee)
        creer_alerte(
            session,
            "delai",
            f"Lot {lot.code} : transport de {duree:.0f} h (maximum {delai} h)",
            organisation_id=lot.detenteur_org_id,
            lot_id=lot.id,
            objet_type="transport",
            objet_id=t.id,
            details={"etape": "transport", "duree_h": round(duree, 1), "delai_max_h": delai},
            cle=f"delai_transport:{t.id}",
        )
    ajouter_evenement(
        session,
        lot,
        "livraison",
        org,
        utilisateur,
        horodatage=arrivee,
        lieu=position,
        donnees={
            "transport": str(t.id),
            "destination": t.destination,
            "signature_nom": signature_nom,
            "photo_fichier_id": str(photo_fichier_id),
            "code_scanne": code_scanne.strip().upper(),
        },
    )
    return t


def transport_de(session: Session, transport_id: uuid.UUID) -> Transport:
    t = session.get(Transport, transport_id)
    if t is None:
        raise introuvable("Transport")
    return t
