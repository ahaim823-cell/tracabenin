"""Entraînement du score de crédit alternatif [DÉMO] (A7.f3) : régression logistique (scikit-learn).

DÉMO : aucun historique réel de remboursement n'est disponible. On simule 4 000 producteurs (variables plausibles)
et un remboursement tiré selon une loi logistique « vraie » fixée à la main ; la régression doit la retrouver.
Le modèle appris (β0, β_j, moyennes et écarts-types de standardisation) est écrit dans modeles/credit.json ;
en production, le score est calculé par la formule p = 1 / (1 + exp(−(β0 + Σ β_j·x_j))) (app/formules/credit.py),
sans scikit-learn.

Usage : python -m app.ia.entrainer_credit
"""

import json
import math
import random
from pathlib import Path

VARIABLES = [
    ("superficie_ha", "Superficie cultivée (ha)"),
    ("anciennete_ans", "Ancienneté dans la coopérative (années)"),
    ("conformite", "Score de conformité C"),
    ("campagnes", "Campagnes enregistrées"),
    ("rendement_relatif", "Rendement / moyenne de la filière"),
    ("risque", "Score de risque (anomalies)"),
    ("livraisons", "Livraisons effectives (transferts signés)"),
]
# Effets « vrais » utilisés pour simuler les remboursements (inconnus du modèle)
VRAIS = {"superficie_ha": 0.15, "anciennete_ans": 0.12, "conformite": 3.0, "campagnes": 0.25,
         "rendement_relatif": 0.9, "risque": -3.5, "livraisons": 0.08}  # fmt: skip
VRAI_BETA0 = -2.6
CHEMIN = Path(__file__).resolve().parent / "modeles" / "credit.json"


def simuler(n: int, graine: int = 2026) -> tuple[list[list[float]], list[int]]:
    a = random.Random(graine)
    x, y = [], []
    for _ in range(n):
        v = {
            "superficie_ha": max(0.3, a.lognormvariate(1.0, 0.6)),
            "anciennete_ans": a.randint(0, 15),
            "conformite": min(1, max(0, a.gauss(0.6, 0.15))),
            "campagnes": a.randint(0, 6),
            "rendement_relatif": max(0.2, a.gauss(1.0, 0.25)),
            "risque": min(1, a.expovariate(6)),
            "livraisons": a.randint(0, 20),
        }
        z = VRAI_BETA0 + sum(VRAIS[k] * v[k] for k in VRAIS)
        x.append([v[k] for k, _ in VARIABLES])
        y.append(int(a.random() < 1 / (1 + math.exp(-z))))
    return x, y


def main() -> None:
    import numpy as np
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import accuracy_score, roc_auc_score
    from sklearn.model_selection import train_test_split

    x, y = simuler(4000)
    x = np.array(x)
    x_train, x_test, y_train, y_test = train_test_split(x, y, test_size=0.25, random_state=2026, stratify=y)
    moyennes, ecarts = x_train.mean(0), x_train.std(0)
    modele = LogisticRegression(max_iter=1000).fit((x_train - moyennes) / ecarts, y_train)
    proba = modele.predict_proba((x_test - moyennes) / ecarts)[:, 1]
    fiche = {
        "version": "credit-logistique-demo-1",
        "demo": True,
        "description": "Régression logistique entraînée sur 3 000 producteurs SIMULÉS, testée sur 1 000",
        "variables": [{"nom": k, "libelle": lib} for k, lib in VARIABLES],
        "moyennes": [round(float(m), 6) for m in moyennes],
        "ecarts_types": [round(float(s), 6) for s in ecarts],
        "beta0": round(float(modele.intercept_[0]), 6),
        "betas": [round(float(b), 6) for b in modele.coef_[0]],
        "metriques_test": {
            "auc": round(float(roc_auc_score(y_test, proba)), 4),
            "exactitude": round(float(accuracy_score(y_test, proba >= 0.5)), 4),
            "taux_remboursement_simule": round(float(np.mean(y)), 4),
        },
    }
    CHEMIN.parent.mkdir(exist_ok=True)
    CHEMIN.write_text(json.dumps(fiche, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(fiche["metriques_test"]), "écrit dans", CHEMIN)


if __name__ == "__main__":
    main()
