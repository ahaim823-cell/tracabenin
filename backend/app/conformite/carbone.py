"""Empreinte carbone d'un lot (formule 9, A13.1) : E = E_intrants + E_transport + E_transformation.

Périmètre : du champ au port de Cotonou (« du berceau au port », FOB) ; le fret maritime n'est pas compté.
- Intrants : engrais et pesticides apportés sur les parcelles d'origine pendant les 12 mois précédant la
  création du lot, au prorata de la part de la récolte de chaque parcelle entrée dans le lot.
- Transport : transports du lot et de ses lots parents directs (part transportée), distance = trace GPS si elle
  existe, sinon itinéraire prévu ; E = d × m × facteur.
- Transformation : énergie déclarée dans les événements (électricité, gazole, bois).
"""

import uuid
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.formules import carbone as f
from app.formules.haversine import distance_km
from app.modeles import (
    ActiviteCulturale,
    EmpreinteCarbone,
    Evenement,
    Intrant,
    Lot,
    LotLien,
    Parcelle,
    PointGps,
    Recolte,
    Transport,
)
from app.services import lots as service_lots

CLES_ENERGIE = {"electricite_kwh": "electricite", "diesel_l": "diesel", "bois_kg": "bois"}


def quantite_kg(dose: float, unite: str, superficie_ha: float) -> float | None:
    """Quantité appliquée en kg (1 L de produit compté comme 1 kg) ; None si l'unité n'est pas reconnue."""
    u = unite.strip().lower().replace(" ", "")
    par_ha = u.endswith("/ha")
    base = u.removesuffix("/ha")
    facteurs = {"kg": 1.0, "l": 1.0, "g": 0.001, "ml": 0.001, "t": 1000.0}
    if base not in facteurs:
        return None
    q = dose * facteurs[base]
    return q * superficie_ha if par_ha else q


def _poste(etape: str, poste: str, quantite: float, unite: str, facteur_cle: str | None, kg: float, **extra):
    d = {
        "etape": etape,
        "poste": poste,
        "quantite": round(quantite, 4),
        "unite": unite,
        "kg_co2e": round(kg, 4),
        **extra,
    }
    if facteur_cle:
        d["facteur"] = round(f.FACTEURS[facteur_cle]["valeur"], 4)
        d["facteur_unite"] = f.FACTEURS[facteur_cle]["unite"]
        d["source"] = f.FACTEURS[facteur_cle]["source"]
    return d


def _intrants(session: Session, lot: Lot) -> tuple[float, list[dict], list[str]]:
    postes, notes, total = [], [], 0.0
    for o in service_lots.origine_parcellaire(session, lot):
        parcelle = session.get(Parcelle, uuid.UUID(o["parcelle_id"]))
        lot_src = session.scalar(select(Lot).where(Lot.code == o["via_lot"]))
        fin = lot_src.cree_le.date()
        debut = fin - timedelta(days=365)
        recolte_totale = session.scalar(
            select(func.coalesce(func.sum(Recolte.quantite_kg), 0.0)).where(
                Recolte.parcelle_id == parcelle.id, Recolte.date >= debut, Recolte.date <= fin
            )
        )
        part = min(1.0, o["quantite_kg"] / max(recolte_totale, o["quantite_kg"]))
        lignes = session.execute(
            select(Intrant, ActiviteCulturale)
            .join(ActiviteCulturale, Intrant.activite_id == ActiviteCulturale.id)
            .where(
                ActiviteCulturale.parcelle_id == parcelle.id,
                ActiviteCulturale.date >= debut,
                ActiviteCulturale.date <= fin,
            )
        ).all()
        for intrant, activite in lignes:
            q = quantite_kg(intrant.dose, intrant.unite, parcelle.superficie_ha)
            if q is None:
                notes.append(f"{intrant.nom} : unité « {intrant.unite} » non reconnue, non compté")
                continue
            q_lot = q * part
            if intrant.categorie == "engrais":
                kg, info = f.e_engrais(intrant.nom, q_lot)
                cle = None if info["type"] == "engrais organique" else "azote_champ"
            elif intrant.categorie == "pesticide":
                kg, info = f.e_pesticide(intrant.nom, q_lot)
                cle = info["type"]
            else:
                notes.append(f"{intrant.nom} ({intrant.categorie}) : non compté")
                continue
            total += kg
            postes.append(
                _poste(
                    "production",
                    f"{intrant.nom} ({info['type']})",
                    q_lot,
                    "kg",
                    cle,
                    kg,
                    parcelle=parcelle.nom,
                    date=activite.date.isoformat(),
                    part_recolte=round(part, 4),
                )
            )
    if any(p.get("facteur_unite", "").endswith("matière active") for p in postes):
        notes.append("Pesticides : 1 L de produit commercial compté comme 1 kg de matière active (majorant)")
    return total, postes, notes


def _distance_transport(session: Session, t: Transport) -> tuple[float, str]:
    # Coordonnées de toute la trace en une seule requête
    coords = session.execute(
        select(func.ST_Y(PointGps.geom), func.ST_X(PointGps.geom))
        .where(PointGps.transport_id == t.id)
        .order_by(PointGps.horodatage)
    ).all()
    if len(coords) >= 2:
        d = sum(distance_km(*a, *b) for a, b in zip(coords, coords[1:], strict=False))
        return d, "trace GPS"
    longueur = session.scalar(
        select(func.ST_Length(func.Geography(Transport.itineraire_prevu))).where(Transport.id == t.id)
    )
    return (longueur or 0.0) / 1000, "itinéraire prévu"


def _transports(session: Session, lot: Lot) -> tuple[float, list[dict]]:
    sources: list[tuple[uuid.UUID, float]] = [(lot.id, lot.quantite_kg_initiale)]
    for lien in session.scalars(select(LotLien).where(LotLien.enfant_id == lot.id)).all():
        sources.append((lien.parent_id, lien.quantite_kg))
    postes, total = [], 0.0
    for lot_id, kg in sources:
        for t in session.scalars(select(Transport).where(Transport.lot_id == lot_id)).all():
            d, methode = _distance_transport(session, t)
            masse_t = kg / 1000
            e = f.e_transport(d, masse_t, f.FACTEURS["camion"]["valeur"])
            total += e
            postes.append(
                _poste(
                    "transport",
                    f"{t.origine or '?'} → {t.destination or '?'}",
                    d * masse_t,
                    "t·km",
                    "camion",
                    e,
                    distance_km=round(d, 2),
                    masse_t=round(masse_t, 4),
                    methode_distance=methode,
                )
            )
    return total, postes


def _transformation(session: Session, lot: Lot) -> tuple[float, list[dict]]:
    postes, total = [], 0.0
    for e in session.scalars(
        select(Evenement).where(Evenement.lot_id == lot.id).order_by(Evenement.sequence)
    ):
        energie = {**(e.donnees or {}), **((e.donnees or {}).get("energie") or {})}
        for cle, facteur in CLES_ENERGIE.items():
            q = energie.get(cle)
            if q is None:
                continue
            q = float(q)
            kg = f.e_somme([(q, f.FACTEURS[facteur]["valeur"])])
            total += kg
            postes.append(_poste(e.type, facteur, q, cle.rsplit("_", 1)[1], facteur, kg))
    return total, postes


def calculer(session: Session, lot: Lot) -> dict:
    e_intrants, postes_i, notes = _intrants(session, lot)
    e_transport, postes_t = _transports(session, lot)
    e_transfo, postes_f = _transformation(session, lot)
    if not postes_f:
        notes.append("Aucune énergie de transformation déclarée (ex. séchage solaire) : E_transformation = 0")
    total = f.e_lot(e_intrants, e_transport, e_transfo)
    par_etape: dict[str, float] = {}
    for p in postes_i + postes_t + postes_f:
        par_etape[p["etape"]] = par_etape.get(p["etape"], 0.0) + p["kg_co2e"]
    resultat = {
        "lot": lot.code,
        "formule": "E = E_intrants + E_transport + E_transformation ; E_transport = d × m × facteur",
        "perimetre": "Du champ au port de Cotonou (FOB) ; fret maritime non compté",
        "e_intrants": round(e_intrants, 3),
        "e_transport": round(e_transport, 3),
        "e_transformation": round(e_transfo, 3),
        "e_total": round(total, 3),
        "kg_co2e_par_kg": round(total / lot.quantite_kg_courante, 5) if lot.quantite_kg_courante else None,
        "par_etape": {k: round(v, 3) for k, v in par_etape.items()},
        "postes": postes_i + postes_t + postes_f,
        "notes": notes,
    }
    existante = session.scalar(select(EmpreinteCarbone).where(EmpreinteCarbone.lot_id == lot.id))
    if existante is None:
        existante = EmpreinteCarbone(lot_id=lot.id)
        session.add(existante)
    existante.e_intrants = resultat["e_intrants"]
    existante.e_transport = resultat["e_transport"]
    existante.e_transformation = resultat["e_transformation"]
    existante.e_total = resultat["e_total"]
    existante.details = {k: resultat[k] for k in ("par_etape", "postes", "notes")}
    existante.calcule_le = func.now()
    session.flush()
    return resultat
