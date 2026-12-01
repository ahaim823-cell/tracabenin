"""Mesure de la détection sur les fraudes injectées dans le seed (A7.c1-c4) : rappel et faux positifs.

Rappel (par type) = fraudes injectées détectées / fraudes injectées.
Faux positif = anomalie d'un type de fraude injectée qui ne correspond à aucune fraude de la vérité terrain.
Les types sans fraude injectée (délai, chaîne du froid, QR) sont listés à part : ce sont des alertes réelles
des données de démonstration, pas des erreurs du détecteur.
"""

from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modeles import Anomalie
from app.services.alertes import valeur_parametre


def evaluer(session: Session) -> dict:
    verite = valeur_parametre(session, "verite_terrain", {"fraudes": []})["fraudes"]
    attendues = {(f["type"], f["objet_type"], f["objet_id"]) for f in verite}
    types_injectes = {f["type"] for f in verite}
    detectees = {(a.type, a.objet_type, a.objet_id): a for a in session.scalars(select(Anomalie))}
    par_type: dict[str, dict] = defaultdict(lambda: {"injectees": 0, "detectees": 0, "faux_positifs": 0})
    for cle in attendues:
        par_type[cle[0]]["injectees"] += 1
        if cle in detectees:
            par_type[cle[0]]["detectees"] += 1
    faux_positifs = []
    autres = defaultdict(int)
    for cle, a in detectees.items():
        if cle in attendues:
            continue
        if a.type in types_injectes:
            par_type[a.type]["faux_positifs"] += 1
            faux_positifs.append({"type": a.type, "objet_id": a.objet_id, "message": a.message})
        else:
            autres[a.type] += 1
    for v in par_type.values():
        v["rappel"] = round(v["detectees"] / v["injectees"], 4) if v["injectees"] else None
        total = v["detectees"] + v["faux_positifs"]
        v["precision"] = round(v["detectees"] / total, 4) if total else None
    total_inj = sum(v["injectees"] for v in par_type.values())
    total_det = sum(v["detectees"] for v in par_type.values())
    total_fp = len(faux_positifs)
    return {
        "fraudes_injectees": total_inj,
        "fraudes_detectees": total_det,
        "rappel": round(total_det / total_inj, 4) if total_inj else None,
        "faux_positifs": total_fp,
        "precision": round(total_det / (total_det + total_fp), 4) if total_det + total_fp else None,
        "par_type": dict(par_type),
        "detail_faux_positifs": faux_positifs,
        "autres_anomalies": dict(autres),
        "manquees": sorted(
            [{"type": t, "objet_id": o} for t, _, o in attendues if (t, _, o) not in detectees],
            key=lambda x: x["type"],
        ),
    }
