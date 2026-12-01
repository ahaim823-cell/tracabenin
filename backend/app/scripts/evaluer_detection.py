"""Analyse les anomalies puis mesure la détection des fraudes injectées (rapport pour docs/MODELES.md).

Usage : python -m app.scripts.evaluer_detection [--json chemin.json]
"""

import json
import sys

from app.db import FabriqueSession
from app.ia.anomalies import analyser
from app.ia.evaluation import evaluer


def main() -> None:
    with FabriqueSession() as session:
        resume = analyser(session)
        rapport = evaluer(session)
        session.commit()
    print(f"Anomalies : {resume['total']} ({resume['par_type']})")
    print(
        f"Fraudes injectées : {rapport['fraudes_injectees']}, détectées : {rapport['fraudes_detectees']} "
        f"(rappel {rapport['rappel']:.1%}), faux positifs : {rapport['faux_positifs']}"
    )
    for type_, v in sorted(rapport["par_type"].items()):
        print(f"  {type_:20s} rappel {v['detectees']}/{v['injectees']}  faux positifs {v['faux_positifs']}")
    if "--json" in sys.argv:
        chemin = sys.argv[sys.argv.index("--json") + 1]
        with open(chemin, "w", encoding="utf-8") as f:
            json.dump(rapport, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
