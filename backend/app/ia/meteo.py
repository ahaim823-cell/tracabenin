"""Météo par commune et alertes climatiques (A7.d5). SIMULÉ.

Les relevés et prévisions sont générés de façon déterministe à partir de la latitude et de la saison :
- sud du Bénin (latitude < 8,5°) : deux saisons des pluies (avril-juillet, septembre-novembre) ;
- nord : une saison des pluies (mai-octobre).
Open-Meteo pourrait remplacer `jour()` (accès réseau), mais l'option n'est pas branchée : rien ne sort du serveur.
"""

import hashlib
import math
import random
from datetime import date, timedelta

# Centre approximatif des communes utilisées par la démonstration (latitude, longitude)
COMMUNES = {
    "Savalou": (7.928, 1.976),
    "Parakou": (9.337, 2.630),
    "Djougou": (9.708, 1.666),
    "Bassila": (9.008, 1.665),
    "Allada": (6.665, 2.151),
    "Zè": (6.783, 2.300),
    "Tori-Bossito": (6.503, 2.145),
    "Banikoara": (11.298, 2.438),
    "Kandi": (11.134, 2.938),
    "Natitingou": (10.304, 1.380),
    "Tanguiéta": (10.621, 1.264),
    "Kouandé": (10.332, 1.691),
    "Cotonou": (6.365, 2.418),
    "Bohicon": (7.178, 2.067),
}

SEUIL_FORTE_PLUIE_MM = 50.0
SEUIL_CHALEUR_C = 38.0
SEUIL_SECHERESSE_MM_30J = 20.0  # cumul sur 30 jours pendant un mois normalement pluvieux


def _aleas(commune: str, d: date) -> random.Random:
    return random.Random(int(hashlib.sha256(f"{commune}:{d.isoformat()}".encode()).hexdigest()[:12], 16))


def pluie_moyenne_mm(latitude: float, mois: int) -> float:
    """Pluie quotidienne moyenne attendue (mm/j) selon la zone climatique."""
    if latitude < 8.5:
        profil = {1: 0.3, 2: 1, 3: 3, 4: 4, 5: 6, 6: 9, 7: 4, 8: 1.5, 9: 3.5, 10: 5, 11: 1.5, 12: 0.3}
    else:
        profil = {1: 0, 2: 0.2, 3: 0.8, 4: 2.5, 5: 4, 6: 5.5, 7: 7, 8: 8.5, 9: 7, 10: 2.5, 11: 0.3, 12: 0}
    return profil[mois]


def jour(commune: str, d: date) -> dict:
    lat, _ = COMMUNES.get(commune, (8.0, 2.3))
    a = _aleas(commune, d)
    moyenne = pluie_moyenne_mm(lat, d.month)
    # Pluie intermittente : un jour sur trois environ en saison humide, cumul exponentiel
    pluie = a.expovariate(1 / (moyenne * 3)) if moyenne > 0 and a.random() < 0.33 else 0.0
    t_max = 31 + 3 * (lat - 6.5) / 5 + 3 * math.cos(2 * math.pi * (d.month - 3) / 12) + a.uniform(-1.5, 1.5)
    return {
        "date": d.isoformat(),
        "pluie_mm": round(pluie, 1),
        "t_max_c": round(t_max, 1),
        "t_min_c": round(t_max - 9 + a.uniform(-1, 1), 1),
        "humidite_pct": round(min(98, 45 + moyenne * 6 + a.uniform(-5, 5)), 0),
    }


def alertes_climatiques(
    historique: list[dict], previsions: list[dict], latitude: float, mois: int
) -> list[dict]:
    """Règles d'alerte (A7.d5) : fortes pluies prévues, chaleur extrême, sécheresse anormale."""
    alertes = []
    for j in previsions:
        if j["pluie_mm"] > SEUIL_FORTE_PLUIE_MM:
            alertes.append(
                {
                    "type": "forte_pluie",
                    "date": j["date"],
                    "message": f"Fortes pluies prévues ({j['pluie_mm']} mm)",
                }
            )
        if j["t_max_c"] > SEUIL_CHALEUR_C:
            alertes.append(
                {
                    "type": "chaleur",
                    "date": j["date"],
                    "message": f"Chaleur extrême prévue ({j['t_max_c']} °C)",
                }
            )
    cumul = sum(j["pluie_mm"] for j in historique)
    if pluie_moyenne_mm(latitude, mois) >= 3 and cumul < SEUIL_SECHERESSE_MM_30J:
        alertes.append(
            {
                "type": "secheresse",
                "date": historique[-1]["date"],
                "message": f"Sécheresse : {cumul:.0f} mm en 30 jours",
            }
        )
    return alertes


def meteo_commune(commune: str, aujourd_hui: date | None = None) -> dict:
    aujourd_hui = aujourd_hui or date.today()
    lat, lon = COMMUNES.get(commune, (8.0, 2.3))
    historique = [jour(commune, aujourd_hui - timedelta(days=k)) for k in range(30, 0, -1)]
    previsions = [jour(commune, aujourd_hui + timedelta(days=k)) for k in range(0, 7)]
    return {
        "commune": commune,
        "position": [lat, lon],
        "simule": True,
        "source": "SIMULÉ (générateur saisonnier déterministe)",
        "cumul_pluie_30j_mm": round(sum(j["pluie_mm"] for j in historique), 1),
        "historique_30j": historique,
        "previsions_7j": previsions,
        "alertes": alertes_climatiques(historique, previsions, lat, aujourd_hui.month),
    }
