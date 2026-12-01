"""Prévisions de prix et de rendement (A7.d1) et période de vente recommandée (A7.d2).

DÉMO : faute de série publique fiable et téléchargeable de prix bord-champ au Bénin, les séries mensuelles de
prix (2016 → mois dernier) et annuelles de rendement (2010 → 2025) sont SIMULÉES : tendance + saisonnalité +
bruit, avec une graine fixe. Les niveaux sont des ordres de grandeur plausibles, pas des cotations officielles.
Le modèle, lui, est réel : SARIMA (statsmodels) pour les prix, ARIMA pour les rendements. Les métriques MAE et
MAPE sont mesurées sur les 12 derniers mois (prix) ou les 3 dernières campagnes (rendements), jamais vus à
l'entraînement. Prophet n'est pas utilisé (installation lourde sous Windows) : choix noté dans PROGRESS.md.
"""

import math
import random
import warnings
from datetime import date

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modeles import Prevision

# Prix moyen bord-champ (FCFA/kg), amplitude saisonnière et mois du creux (pleine récolte)
PROFILS_PRIX = {
    "anacarde": {"niveau": 380, "tendance": 0.004, "amplitude": 0.18, "mois_creux": 4},
    "ananas": {"niveau": 160, "tendance": 0.003, "amplitude": 0.22, "mois_creux": 6},
    "soja": {"niveau": 270, "tendance": 0.003, "amplitude": 0.15, "mois_creux": 10},
    "karite": {"niveau": 190, "tendance": 0.002, "amplitude": 0.20, "mois_creux": 7},
}
# Rendement moyen national (t/ha) et tendance annuelle
PROFILS_RENDEMENT = {
    "anacarde": (0.42, 0.006),
    "ananas": (42.0, 0.35),
    "soja": (1.05, 0.012),
    "karite": (0.40, 0.003),
}
MOIS_FR = [
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
]  # fmt: skip
DEBUT_PRIX = (2016, 1)
HORIZON_MOIS = 12
HORIZON_ANS = 3


def _mois_suivant(annee: int, mois: int, k: int = 1) -> tuple[int, int]:
    total = annee * 12 + (mois - 1) + k
    return total // 12, total % 12 + 1


def serie_prix(filiere: str, fin: date) -> tuple[list[str], list[float]]:
    """Série mensuelle SIMULÉE de prix (FCFA/kg) de janvier 2016 au mois précédant `fin`."""
    p = PROFILS_PRIX[filiere]
    aleas = random.Random(f"prix:{filiere}")
    mois_labels, valeurs = [], []
    annee, mois = DEBUT_PRIX
    t = 0
    while (annee, mois) < (fin.year, fin.month):
        saison = -math.cos(2 * math.pi * (mois - p["mois_creux"]) / 12)  # −1 au creux, +1 six mois après
        valeur = (
            p["niveau"]
            * (1 + p["tendance"]) ** t
            * (1 + p["amplitude"] * saison)
            * (1 + aleas.gauss(0, 0.03))
        )
        mois_labels.append(f"{annee}-{mois:02d}")
        valeurs.append(round(valeur, 1))
        annee, mois = _mois_suivant(annee, mois)
        t += 1
    return mois_labels, valeurs


def serie_rendement(filiere: str, derniere_annee: int = 2025) -> tuple[list[int], list[float]]:
    niveau, tendance = PROFILS_RENDEMENT[filiere]
    aleas = random.Random(f"rendement:{filiere}")
    annees = list(range(2010, derniere_annee + 1))
    return annees, [
        round((niveau + tendance * i) * (1 + aleas.gauss(0, 0.06)), 4) for i, _ in enumerate(annees)
    ]


def mae_mape(reel: list[float], prevu: list[float]) -> tuple[float, float]:
    """MAE = moyenne |y − ŷ| ; MAPE = moyenne |y − ŷ| / |y| (en %)."""
    if len(reel) != len(prevu) or not reel:
        raise ValueError("séries de même longueur non vide requises")
    ecarts = [abs(a - b) for a, b in zip(reel, prevu, strict=True)]
    mae = sum(ecarts) / len(ecarts)
    mape = 100 * sum(e / abs(a) for e, a in zip(ecarts, reel, strict=True)) / len(ecarts)
    return mae, mape


def mois_vente_recommande(mois: list[str], prix: list[float]) -> dict:
    """Mois de prix prévu maximal (A7.d2). En cas d'égalité, le plus proche (vendre tôt limite le stockage)."""
    if not prix:
        raise ValueError("prévisions vides")
    i = max(range(len(prix)), key=lambda k: (prix[k], -k))
    annee, m = mois[i].split("-")
    return {"mois": mois[i], "libelle": f"{MOIS_FR[int(m) - 1]} {annee}", "prix_prevu": prix[i]}


def _sarima(valeurs: list[float], pas: int):
    from statsmodels.tsa.statespace.sarimax import SARIMAX

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        modele = SARIMAX(
            np.log(valeurs), order=(1, 1, 1), seasonal_order=(0, 1, 1, 12), enforce_stationarity=False
        ).fit(disp=False)
        prevision = modele.get_forecast(pas)
        centre = np.exp(prevision.predicted_mean)
        intervalle = np.exp(prevision.conf_int(alpha=0.2))  # intervalle à 80 %
    return [float(x) for x in centre], [[float(a), float(b)] for a, b in intervalle]


def prevoir_prix(filiere: str, fin: date | None = None) -> dict:
    fin = fin or date.today()
    mois, valeurs = serie_prix(filiere, fin)
    # 1. Évaluation : apprentissage sans les 12 derniers mois, puis comparaison avec la réalité (simulée)
    test_prevu, _ = _sarima(valeurs[:-HORIZON_MOIS], HORIZON_MOIS)
    mae, mape = mae_mape(valeurs[-HORIZON_MOIS:], test_prevu)
    # 2. Prévision : modèle réentraîné sur toute la série
    prevu, intervalle = _sarima(valeurs, HORIZON_MOIS)
    annee, m = (int(x) for x in mois[-1].split("-"))
    mois_futurs = [
        f"{a}-{b:02d}" for a, b in (_mois_suivant(annee, m, k) for k in range(1, HORIZON_MOIS + 1))
    ]
    prevu = [round(x, 1) for x in prevu]
    return {
        "type": "prix",
        "filiere": filiere,
        "unite": "FCFA/kg",
        "modele": "SARIMA(1,1,1)(0,1,1)12 sur log(prix)",
        "demo": True,
        "historique": {"mois": mois[-36:], "valeurs": valeurs[-36:]},
        "test": {
            "mois": mois[-HORIZON_MOIS:],
            "reel": valeurs[-HORIZON_MOIS:],
            "prevu": [round(x, 1) for x in test_prevu],
            "mae": round(mae, 2),
            "mape_pct": round(mape, 2),
        },
        "prevision": {
            "mois": mois_futurs,
            "valeurs": prevu,
            "intervalle_80": [[round(a, 1), round(b, 1)] for a, b in intervalle],
        },
        "recommandation_vente": mois_vente_recommande(mois_futurs, prevu),
    }


def _arima(valeurs: list[float], pas: int) -> list[float]:
    from statsmodels.tsa.arima.model import ARIMA

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        modele = ARIMA(valeurs, order=(1, 0, 0), trend="ct").fit()
        return [float(x) for x in modele.forecast(pas)]


def prevoir_rendement(filiere: str) -> dict:
    annees, valeurs = serie_rendement(filiere)
    test_prevu = _arima(valeurs[:-HORIZON_ANS], HORIZON_ANS)
    mae, mape = mae_mape(valeurs[-HORIZON_ANS:], test_prevu)
    prevu = _arima(valeurs, HORIZON_ANS)
    return {
        "type": "rendement",
        "filiere": filiere,
        "unite": "t/ha",
        "modele": "ARIMA(1,0,0) avec tendance linéaire",
        "demo": True,
        "historique": {"annees": annees, "valeurs": valeurs},
        "test": {
            "annees": annees[-HORIZON_ANS:],
            "reel": valeurs[-HORIZON_ANS:],
            "prevu": [round(x, 4) for x in test_prevu],
            "mae": round(mae, 4),
            "mape_pct": round(mape, 2),
        },
        "prevision": {
            "annees": [annees[-1] + k for k in range(1, HORIZON_ANS + 1)],
            "valeurs": [round(x, 4) for x in prevu],
        },
    }


def prevision(session: Session, type_: str, filiere: str, recalculer: bool = False) -> dict:
    """Prévision mise en cache dans la table `prevision` (recalculée une fois par jour au plus)."""
    existante = session.scalar(
        select(Prevision).where(
            Prevision.type == type_, Prevision.filiere == filiere, Prevision.commune == ""
        )
    )
    if existante is not None and not recalculer and existante.calcule_le.date() == date.today():
        return existante.valeurs
    resultat = prevoir_prix(filiere) if type_ == "prix" else prevoir_rendement(filiere)
    if existante is None:
        existante = Prevision(type=type_, filiere=filiere, commune="")
        session.add(existante)
    existante.horizon = HORIZON_MOIS if type_ == "prix" else HORIZON_ANS
    existante.valeurs = resultat
    existante.modele = resultat["modele"]
    existante.demo = True
    existante.calcule_le = func.now()
    session.flush()
    return resultat
