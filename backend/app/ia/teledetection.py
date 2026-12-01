"""NDVI, déforestation et stress hydrique par parcelle (A7.b1-b3).

SIMULÉ Sentinel-2 : les réflectances (bandes rouge B4 et proche infrarouge B8) sont générées de façon
déterministe pour chaque parcelle ; la formule NDVI = (NIR − Rouge) / (NIR + Rouge) appliquée ensuite est réelle.
Brancher de vraies tuiles Sentinel-2 (Copernicus) ne demanderait que de remplacer `reflectances()`.

Série par parcelle : 4 dates de référence en saison sèche 2020-2021 (date butoir EUDR : 31/12/2020),
puis une image tous les 10 jours sur les 365 derniers jours.
Scénarios (paramètre « scenarios_ndvi », fixé par le seed) : normal, deforestation, stress.
"""

import hashlib
import math
import random
import uuid
from datetime import date, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.formules import ndvi as f_ndvi
from app.modeles import NdviMesure, Parcelle
from app.services.alertes import creer_alerte, valeur_parametre

DATES_2020 = [date(2020, 12, 5), date(2020, 12, 20), date(2021, 1, 5), date(2021, 1, 20)]
PAS_JOURS = 10
NB_IMAGES = 37  # 365 jours / 10
MOIS_SAISON_SECHE = (12, 1)
# NDVI moyen de saison sèche par filière (verger d'anacardiers, parc à karité : couvert arboré)
NDVI_BASE = {"anacarde": 0.52, "karite": 0.48, "ananas": 0.42, "soja": 0.38}
AMPLITUDE_SAISON = 0.08  # variation saisonnière douce : la baisse naturelle en 30 j reste < 20 %
SOURCE = "sentinel_simule"


def _graine(parcelle_id: uuid.UUID, d: date) -> int:
    return int(hashlib.sha256(f"{parcelle_id}:{d.isoformat()}".encode()).hexdigest()[:12], 16)


def _saison(d: date) -> float:
    """+1 au cœur de la saison des pluies (septembre), −1 au cœur de la saison sèche (mars)."""
    return math.sin(2 * math.pi * (d.timetuple().tm_yday - 172) / 365)


def ndvi_cible(parcelle_id: uuid.UUID, filiere: str, d: date, scenario: str, fin: date) -> float:
    base = NDVI_BASE.get(filiere, 0.45)
    if scenario == "deforestation":
        # Forêt dense en 2020 (≈ 0,78), défrichée progressivement en 2022 puis culture (≈ 0,30)
        base = 0.78 if d < date(2022, 1, 1) else 0.30
    valeur = base + AMPLITUDE_SAISON * _saison(d)
    if scenario == "stress" and (fin - d).days <= 25:
        valeur *= 0.65  # chute de 35 % sur le dernier mois : sécheresse simulée
    bruit = random.Random(_graine(parcelle_id, d)).uniform(-0.01, 0.01)
    return max(0.05, min(0.9, valeur + bruit))


def reflectances(
    parcelle_id: uuid.UUID, filiere: str, d: date, scenario: str, fin: date
) -> tuple[float, float]:
    """(NIR, Rouge) SIMULÉS cohérents avec le NDVI cible : NIR = Rouge × (1 + NDVI) / (1 − NDVI)."""
    rouge = 0.04 + random.Random(_graine(parcelle_id, d) + 1).uniform(0, 0.04)
    cible = ndvi_cible(parcelle_id, filiere, d, scenario, fin)
    return round(rouge * (1 + cible) / (1 - cible), 5), round(rouge, 5)


def dates_serie(fin: date) -> list[date]:
    return DATES_2020 + [fin - timedelta(days=PAS_JOURS * k) for k in range(NB_IMAGES - 1, -1, -1)]


def scenario_de(session: Session, parcelle_id: uuid.UUID) -> str:
    return valeur_parametre(session, "scenarios_ndvi", {}).get(str(parcelle_id), "normal")


def generer_serie(session: Session, parcelle: Parcelle, fin: date | None = None) -> list[NdviMesure]:
    """Crée (ou recrée si elle n'est plus à jour) la série d'images simulées de la parcelle."""
    fin = fin or date.today()
    existantes = session.scalars(
        select(NdviMesure).where(NdviMesure.parcelle_id == parcelle.id).order_by(NdviMesure.date)
    ).all()
    if existantes and existantes[-1].date == fin:
        return list(existantes)
    session.execute(delete(NdviMesure).where(NdviMesure.parcelle_id == parcelle.id))
    scenario = scenario_de(session, parcelle.id)
    serie = []
    for d in dates_serie(fin):
        nir, rouge = reflectances(parcelle.id, parcelle.filiere, d, scenario, fin)
        serie.append(
            NdviMesure(
                parcelle_id=parcelle.id,
                date=d,
                nir=nir,
                rouge=rouge,
                ndvi=round(f_ndvi.ndvi(nir, rouge), 4),  # formule réelle (A7.b1)
                source=SOURCE,
            )
        )
    session.add_all(serie)
    session.flush()
    return serie


def _moyenne(valeurs: list[float]) -> float | None:
    return sum(valeurs) / len(valeurs) if valeurs else None


def analyser_parcelle(
    session: Session, parcelle: Parcelle, fin: date | None = None, alerter: bool = True
) -> dict:
    serie = generer_serie(session, parcelle, fin)
    fin = serie[-1].date
    reference = [m.ndvi for m in serie if m.date <= date(2021, 1, 31)]
    # Même saison sèche, l'année la plus récente : la comparaison n'est pas faussée par les pluies
    recentes = [
        m.ndvi
        for m in serie
        if m.date > date(2021, 1, 31) and m.date.month in MOIS_SAISON_SECHE and (fin - m.date).days < 365
    ]
    ndvi_2020 = _moyenne(reference)
    ndvi_actuel = _moyenne(recentes) or serie[-1].ndvi
    statut = f_ndvi.statut_deforestation(ndvi_2020, ndvi_actuel)
    # Stress hydrique : dernière image comparée à l'image d'il y a 30 jours (3 pas de 10 jours)
    avant, apres = serie[-4], serie[-1]
    baisse = f_ndvi.baisse_relative(avant.ndvi, apres.ndvi)
    stress = f_ndvi.stress_hydrique(avant.ndvi, apres.ndvi)
    if alerter:
        if stress:
            creer_alerte(
                session,
                "stress_hydrique",
                f"Parcelle {parcelle.nom} : le NDVI a baissé de {baisse * 100:.0f} % en 30 jours "
                "(seuil 20 %, imagerie SIMULÉE)",
                organisation_id=parcelle.organisation_id,
                objet_type="parcelle",
                objet_id=parcelle.id,
                details={"ndvi_avant": avant.ndvi, "ndvi_apres": apres.ndvi, "baisse": round(baisse, 4)},
                cle=f"stress:{parcelle.id}:{fin.isoformat()}",
            )
        if statut == "non_conforme":
            creer_alerte(
                session,
                "deforestation",
                f"Parcelle {parcelle.nom} : couvert forestier perdu depuis 2020 (NDVI {ndvi_2020:.2f} → "
                f"{ndvi_actuel:.2f}, imagerie SIMULÉE) : non conforme EUDR",
                organisation_id=parcelle.organisation_id,
                objet_type="parcelle",
                objet_id=parcelle.id,
                gravite="haute",
                details={"ndvi_2020": round(ndvi_2020, 4), "ndvi_actuel": round(ndvi_actuel, 4)},
                cle=f"deforestation:{parcelle.id}",
            )
    return {
        "parcelle_id": str(parcelle.id),
        "source": SOURCE,
        "simule": True,
        "formule": "NDVI = (NIR − Rouge) / (NIR + Rouge)",
        "serie": [
            {"date": m.date.isoformat(), "ndvi": m.ndvi, "nir": m.nir, "rouge": m.rouge} for m in serie
        ],
        "ndvi_2020": round(ndvi_2020, 4),
        "ndvi_actuel": round(ndvi_actuel, 4),
        "statut_eudr": statut,
        "baisse_30j": round(baisse, 4),
        "stress_hydrique": stress,
    }


def analyser_toutes(session: Session, fin: date | None = None) -> dict:
    """Analyse toutes les parcelles (déforestation et stress) : utilisé par la détection d'anomalies."""
    bilan = {"conforme": 0, "a_verifier": 0, "non_conforme": 0, "stress": 0}
    for p in session.scalars(select(Parcelle)):
        r = analyser_parcelle(session, p, fin)
        bilan[r["statut_eudr"]] += 1
        bilan["stress"] += int(r["stress_hydrique"])
    return bilan
