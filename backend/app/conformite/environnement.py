"""Indicateurs environnementaux d'une parcelle (A13.2, A13.5) et preuve « zéro déforestation » (A13.3).

Agroforesterie (densité d'arbres) : classes simples et explicables, détaillées dans docs/FORMULES.md :
- anacarde : verger planté 100 arbres/ha environ (10 m × 10 m) ; > 156 /ha (8 m × 8 m) = verger trop dense ;
- karité : parc agroforestier = arbres conservés dans les champs, 20 à 50 /ha en général ;
- ananas, soja : culture annuelle ; ≥ 10 arbres/ha = association agroforestière.
"""

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.conformite.carbone import quantite_kg
from app.ia import teledetection
from app.modeles import ActiviteCulturale, Intrant, Parcelle

PRATIQUES_BIODIVERSITE = ("agroforesterie", "haie_vive", "zero_brulis", "lutte_biologique")


def classe_agroforesterie(filiere: str, arbres_par_ha: float | None) -> str:
    if arbres_par_ha is None:
        return "non_renseigne"
    if filiere == "anacarde":
        if arbres_par_ha > 156:
            return "verger_trop_dense"
        return "verger" if arbres_par_ha >= 60 else "verger_clairseme"
    if filiere == "karite":
        if arbres_par_ha < 5:
            return "parc_degrade"
        return "parc_agroforestier" if arbres_par_ha <= 60 else "parc_dense"
    return "association_agroforestiere" if arbres_par_ha >= 10 else "culture_sans_arbres"


def indicateurs(session: Session, parcelle: Parcelle, aujourd_hui: date | None = None) -> dict:
    aujourd_hui = aujourd_hui or date.today()
    debut = aujourd_hui - timedelta(days=365)
    activites = session.scalars(
        select(ActiviteCulturale).where(
            ActiviteCulturale.parcelle_id == parcelle.id, ActiviteCulturale.date >= debut
        )
    ).all()
    eau_m3 = sum(float((a.details or {}).get("volume_m3") or 0) for a in activites if a.type == "irrigation")
    intrants = session.execute(
        select(Intrant, ActiviteCulturale)
        .join(ActiviteCulturale, Intrant.activite_id == ActiviteCulturale.id)
        .where(ActiviteCulturale.parcelle_id == parcelle.id, ActiviteCulturale.date >= debut)
    ).all()
    pesticides = [
        (i, quantite_kg(i.dose, i.unite, parcelle.superficie_ha))
        for i, _ in intrants
        if i.categorie == "pesticide"
    ]
    engrais = [
        (i, quantite_kg(i.dose, i.unite, parcelle.superficie_ha))
        for i, _ in intrants
        if i.categorie == "engrais"
    ]
    pratiques = sorted(
        {(a.details or {}).get("pratique") for a in activites if a.type == "pratique_durable"} - {None}
    )
    ha = parcelle.superficie_ha or 1.0
    return {
        "parcelle_id": str(parcelle.id),
        "periode": {"debut": debut.isoformat(), "fin": aujourd_hui.isoformat()},
        "superficie_ha": round(parcelle.superficie_ha, 3),
        "eau": {
            "irrigation_m3": round(eau_m3, 1),
            "irrigation_m3_par_ha": round(eau_m3 / ha, 1),
            "source": "activités d'irrigation saisies",
        },
        "intrants_chimiques": {
            "traitements_pesticides": len(pesticides),
            "pesticides_kg_par_ha": round(sum(q or 0 for _, q in pesticides) / ha, 3),
            "engrais_kg_par_ha": round(sum(q or 0 for _, q in engrais) / ha, 3),
            "produits": sorted({i.nom for i, _ in pesticides + engrais}),
        },
        "biodiversite": {
            "arbres_par_ha": parcelle.arbres_par_ha,
            "especes_arbres": parcelle.especes_arbres or [],
            "pratiques_favorables": [p for p in pratiques if p in PRATIQUES_BIODIVERSITE],
        },
        "agroforesterie": {
            "densite_arbres_ha": parcelle.arbres_par_ha,
            "classe": classe_agroforesterie(parcelle.filiere, parcelle.arbres_par_ha),
        },
        "pratiques_durables": pratiques,
        "mode": parcelle.mode,
    }


def preuve_deforestation(session: Session, parcelle: Parcelle) -> dict:
    """Preuve « zéro déforestation » (EUDR) : NDVI de référence 2020 comparé au NDVI actuel [imagerie SIMULÉE]."""
    r = teledetection.analyser_parcelle(session, parcelle, alerter=False)
    return {
        "parcelle_id": str(parcelle.id),
        "reference_reglementaire": "Règlement (UE) 2023/1115 (EUDR) : pas de déforestation après le 31/12/2020",
        "methode": "Moyenne du NDVI fin 2020 comparée au NDVI de la même saison l'année écoulée ; forêt en 2020 "
        "si NDVI ≥ 0,60, perte de couvert si NDVI actuel < 0,40 (docs/FORMULES.md)",
        "imagerie": r["source"],
        "simule": True,
        "ndvi_2020": r["ndvi_2020"],
        "ndvi_actuel": r["ndvi_actuel"],
        "statut": r["statut_eudr"],
        "zero_deforestation": r["statut_eudr"] == "conforme",
        "date_analyse": r["serie"][-1]["date"],
    }
