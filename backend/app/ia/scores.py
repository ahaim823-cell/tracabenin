"""Scores qualité, conformité et crédit (A7.f1-f3), calculés depuis les données et expliqués terme à terme.

Conformité (formule 6, SPEC §5.10) : C = 0,25·s_doc + 0,25·s_trac + 0,20·s_qual + 0,15·s_env + 0,15·s_livr.
Définition des termes (docs/FORMULES.md, « Termes du score de conformité ») :
- s_doc  = 0,6 × [pièce d'identité vérifiée] + 0,4 × part des parcelles au statut foncier renseigné ;
- s_trac = part des récoltes rattachées à au moins un lot (traçabilité parcelle → lot) ;
- s_qual = moyenne des scores qualité des lots (grade A = 1 ; B = 0,6 ; C = 0,2), 0,5 si aucun lot gradé ;
- s_env  = moyenne par parcelle de s_env (pratiques durables, traitements chimiques), 0 si parcelle non conforme EUDR ;
- s_livr = transferts effectifs / transferts proposés par le producteur, 0,5 sans historique.
Les valeurs neutres (0,5) sont signalées « non mesuré » pour ne pas présenter une absence de donnée comme un fait.
"""

import json
import math
import uuid
from datetime import date
from functools import lru_cache
from pathlib import Path

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.formules.conformite import POIDS, score_conformite
from app.formules.credit import score_credit
from app.formules.risque import score_risque
from app.modeles import (
    ActiviteCulturale,
    Adhesion,
    AnalyseQualite,
    Anomalie,
    CultureHistorique,
    Intrant,
    KycDocument,
    Lot,
    LotParcelle,
    NdviMesure,
    Organisation,
    Parcelle,
    Recolte,
    Score,
    Transfert,
)
from app.services import regles

VALEUR_GRADE = {"A": 1.0, "B": 0.6, "C": 0.2}
NEUTRE = 0.5
CHEMIN_CREDIT = Path(__file__).resolve().parent / "modeles" / "credit.json"


def score_qualite_grade(grade: str | None) -> float | None:
    return VALEUR_GRADE.get(grade or "")


def qualite_lot(session: Session, lot: Lot) -> dict:
    analyse = session.scalar(
        select(AnalyseQualite)
        .where(AnalyseQualite.lot_id == lot.id)
        .order_by(AnalyseQualite.cree_le.desc())
        .limit(1)
    )
    grade = analyse.grade if analyse else lot.grade
    valeur = score_qualite_grade(grade)
    return {
        "type": "qualite_lot",
        "lot": lot.code,
        "grade": grade,
        "valeur": valeur,
        "source": "analyse d'image" if analyse else ("grade déclaré" if grade else "non mesuré"),
        "analyse_id": str(analyse.id) if analyse else None,
        "bareme": VALEUR_GRADE,
    }


def _parcelles(session: Session, org_id: uuid.UUID) -> list[Parcelle]:
    return list(session.scalars(select(Parcelle).where(Parcelle.organisation_id == org_id)))


def termes_conformite(session: Session, org: Organisation) -> tuple[dict[str, float], dict[str, str]]:
    parcelles = _parcelles(session, org.id)
    ids = [p.id for p in parcelles]
    notes: dict[str, str] = {}

    piece = session.scalar(
        select(func.count()).where(
            KycDocument.organisation_id == org.id,
            KycDocument.type == "piece_identite",
            KycDocument.statut == "verifie",
        )
    )
    part_foncier = sum(1 for p in parcelles if p.statut_foncier) / len(parcelles) if parcelles else 0.0
    s_doc = 0.6 * (1.0 if piece else 0.0) + 0.4 * part_foncier
    notes["documents"] = (
        f"pièce d'identité {'vérifiée' if piece else 'absente'}, statut foncier {part_foncier:.0%}"
    )

    recoltes = (
        session.scalars(select(Recolte.parcelle_id).where(Recolte.parcelle_id.in_(ids))).all() if ids else []
    )
    if recoltes:
        avec_lot = set(
            session.scalars(select(LotParcelle.parcelle_id).where(LotParcelle.parcelle_id.in_(ids)))
        )
        s_trac = sum(1 for p in recoltes if p in avec_lot) / len(recoltes)
        notes["tracabilite"] = f"{s_trac:.0%} des récoltes rattachées à un lot"
    else:
        s_trac = NEUTRE
        notes["tracabilite"] = "non mesuré (aucune récolte)"

    lots = session.scalars(
        select(Lot).join(LotParcelle, LotParcelle.lot_id == Lot.id).where(LotParcelle.parcelle_id.in_(ids)).distinct()
    ).all() if ids else []  # fmt: skip
    valeurs = [v for v in (qualite_lot(session, lot)["valeur"] for lot in lots) if v is not None]
    s_qual = sum(valeurs) / len(valeurs) if valeurs else NEUTRE
    notes["qualite"] = f"{len(valeurs)} lot(s) gradé(s)" if valeurs else "non mesuré (aucun lot gradé)"

    envs = []
    for p in parcelles:
        pratiques = session.scalars(
            select(ActiviteCulturale.details["pratique"].astext).where(
                ActiviteCulturale.parcelle_id == p.id, ActiviteCulturale.type == "pratique_durable"
            )
        ).all()
        chimiques = session.scalar(
            select(func.count())
            .select_from(Intrant)
            .join(ActiviteCulturale, ActiviteCulturale.id == Intrant.activite_id)
            .where(ActiviteCulturale.parcelle_id == p.id, Intrant.categorie == "pesticide")
        )
        s = regles.s_env_pratiques([x for x in pratiques if x], chimiques)
        if _non_conforme_eudr(session, p):
            s = 0.0
        envs.append(s)
    s_env = sum(envs) / len(envs) if envs else NEUTRE
    notes["environnement"] = (
        f"moyenne sur {len(envs)} parcelle(s)" if envs else "non mesuré (aucune parcelle)"
    )

    proposes = session.scalar(select(func.count()).where(Transfert.de_org_id == org.id))
    effectifs = session.scalar(
        select(func.count()).where(Transfert.de_org_id == org.id, Transfert.statut == "effectif")
    )
    s_livr = effectifs / proposes if proposes else NEUTRE
    notes["livraison"] = (
        f"{effectifs}/{proposes} transferts effectifs" if proposes else "non mesuré (aucun transfert)"
    )

    termes = {
        "documents": s_doc,
        "tracabilite": s_trac,
        "qualite": s_qual,
        "environnement": s_env,
        "livraison": s_livr,
    }
    return {k: round(max(0.0, min(1.0, v)), 4) for k, v in termes.items()}, notes


def _non_conforme_eudr(session: Session, p: Parcelle) -> bool:
    """Vrai si la série NDVI (SIMULÉE) déjà calculée montre une perte de couvert forestier depuis 2020."""
    from app.formules.ndvi import statut_deforestation

    serie = session.execute(
        select(NdviMesure.date, NdviMesure.ndvi).where(NdviMesure.parcelle_id == p.id)
    ).all()
    if not serie:
        return False
    ref = [v for d, v in serie if d <= date(2021, 1, 31)]
    fin = max(d for d, _ in serie)
    recentes = [v for d, v in serie if d.month in (12, 1) and (fin - d).days < 365 and d.year >= 2022]
    if not ref or not recentes:
        return False
    return statut_deforestation(sum(ref) / len(ref), sum(recentes) / len(recentes)) == "non_conforme"


def _enregistrer(
    session: Session, objet_type: str, objet_id, type_: str, valeur: float, details: dict
) -> None:
    s = session.scalar(
        select(Score).where(
            Score.objet_type == objet_type, Score.objet_id == str(objet_id), Score.type == type_
        )
    )
    if s is None:
        s = Score(objet_type=objet_type, objet_id=str(objet_id), type=type_)
        session.add(s)
    s.valeur, s.details, s.calcule_le = round(valeur, 4), details, func.now()
    session.flush()


def conformite(session: Session, org: Organisation) -> dict:
    termes, notes = termes_conformite(session, org)
    c, contributions = score_conformite(termes)
    details = {
        "formule": "C = 0,25·s_doc + 0,25·s_trac + 0,20·s_qual + 0,15·s_env + 0,15·s_livr",
        "termes": [
            {
                "nom": k,
                "s": termes[k],
                "poids": POIDS[k],
                "contribution": round(contributions[k], 4),
                "note": notes[k],
            }
            for k in POIDS
        ],
    }
    _enregistrer(session, "organisation", org.id, "conformite", c, details)
    return {"type": "conformite", "organisation": org.nom, "valeur": round(c, 4), **details}


@lru_cache
def modele_credit() -> dict:
    return json.loads(CHEMIN_CREDIT.read_text(encoding="utf-8"))


def variables_credit(session: Session, org: Organisation, c: float) -> dict[str, float]:
    parcelles = _parcelles(session, org.id)
    ids = [p.id for p in parcelles]
    adhesion = session.scalar(
        select(func.min(Adhesion.date_debut)).where(Adhesion.producteur_org_id == org.id)
    )
    anciennete = (date.today() - adhesion).days / 365.25 if adhesion else 0.0
    campagnes = (
        session.scalar(select(func.count(func.distinct(CultureHistorique.campagne))).where(CultureHistorique.parcelle_id.in_(ids)))
        if ids else 0
    )  # fmt: skip
    rendement_relatif = 1.0
    if ids:
        ligne = session.execute(
            text(
                "SELECT avg(r.quantite_kg / 1000 / NULLIF(p.superficie_ha, 0)), p.filiere FROM recolte r "
                "JOIN parcelle p ON p.id = r.parcelle_id WHERE p.organisation_id = :o GROUP BY p.filiere LIMIT 1"
            ),
            {"o": org.id},
        ).first()
        if ligne and ligne[0]:
            mu = session.scalar(
                select(func.avg(CultureHistorique.rendement_t_ha)).where(
                    CultureHistorique.filiere == ligne[1]
                )
            )
            rendement_relatif = float(ligne[0]) / float(mu) if mu else 1.0
    anomalies = session.scalars(
        select(Anomalie.score).where(Anomalie.organisation_id == org.id, Anomalie.statut != "rejetee")
    ).all()
    livraisons = session.scalar(
        select(func.count()).where(Transfert.de_org_id == org.id, Transfert.statut == "effectif")
    )
    return {
        "superficie_ha": round(sum(p.superficie_ha for p in parcelles), 3),
        "anciennete_ans": round(anciennete, 2),
        "conformite": round(c, 4),
        "campagnes": float(campagnes or 0),
        "rendement_relatif": round(rendement_relatif, 4),
        "risque": round(score_risque(anomalies), 4),
        "livraisons": float(livraisons or 0),
    }


def credit(session: Session, org: Organisation) -> dict:
    """p = σ(β0 + Σ β_j·x_j) avec x_j standardisées ; contributions β_j·x_j triées par influence [DÉMO]."""
    m = modele_credit()
    c = conformite(session, org)["valeur"]
    brutes = variables_credit(session, org, c)
    noms = [v["nom"] for v in m["variables"]]
    x = [(brutes[n] - mu) / sd for n, mu, sd in zip(noms, m["moyennes"], m["ecarts_types"], strict=True)]
    p = score_credit(m["beta0"], m["betas"], x)
    influences = sorted(
        (
            {
                "variable": v["nom"],
                "libelle": v["libelle"],
                "valeur": brutes[v["nom"]],
                "contribution": round(b * xi, 4),
                "effet": "favorable" if b * xi >= 0 else "défavorable",
            }
            for v, b, xi in zip(m["variables"], m["betas"], x, strict=True)
        ),
        key=lambda d: -abs(d["contribution"]),
    )
    details = {
        "formule": "p = 1 / (1 + exp(−(β0 + Σ β_j·x_j))), x_j standardisées",
        "modele": m["version"],
        "demo": True,
        "beta0": m["beta0"],
        "logit": round(math.log(p / (1 - p)), 4) if 0 < p < 1 else None,
        "variables_influentes": influences,
        "metriques_test": m["metriques_test"],
    }
    _enregistrer(session, "organisation", org.id, "credit", p, details)
    return {"type": "credit", "organisation": org.nom, "valeur": round(p, 4), **details}
