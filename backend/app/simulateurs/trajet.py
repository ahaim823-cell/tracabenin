"""SIMULÉ : simulateur de trajet GPS et de capteurs IoT (aucun véhicule ni capteur réel n'est connecté).

Génère des positions le long de l'itinéraire prévu, avec en option une déviation au milieu du trajet
et une hausse de température (rupture de la chaîne du froid).
"""

import math
import random
from datetime import datetime, timedelta

from app.formules.haversine import distance_km

# Itinéraire de démonstration Savalou → Port de Cotonou par la RNIE 2 (points de passage approximatifs)
SAVALOU_COTONOU: list[tuple[float, float]] = [
    (7.9281, 1.9756),  # Savalou
    (7.7560, 2.1830),  # Dassa-Zoumè
    (7.4430, 2.1340),  # Covè (approche)
    (7.1780, 2.0670),  # Bohicon
    (6.6650, 2.1510),  # Allada
    (6.4500, 2.3500),  # Abomey-Calavi
    (6.3480, 2.4330),  # Port autonome de Cotonou
]

ITINERAIRES = {
    "savalou-cotonou": {"nom": "Savalou → Port de Cotonou", "points": SAVALOU_COTONOU},
    "allada-cotonou": {
        "nom": "Allada → Aéroport de Cotonou",
        "points": [(6.6650, 2.1510), (6.4500, 2.3500), (6.3573, 2.3844)],
    },
    "parakou-cotonou": {
        "nom": "Parakou → Port de Cotonou",
        "points": [(9.3370, 2.6300), (8.4590, 2.3050), (7.9740, 2.2400), (7.1780, 2.0670), (6.3480, 2.4330)],
    },
}


def longueur_km(points: list[tuple[float, float]]) -> float:
    return sum(distance_km(*a, *b) for a, b in zip(points, points[1:], strict=False))


def interpoler(points: list[tuple[float, float]], fraction: float) -> tuple[float, float]:
    """Position à une fraction (0..1) de la longueur totale de la polyligne."""
    total = longueur_km(points)
    cible = fraction * total
    parcouru = 0.0
    for a, b in zip(points, points[1:], strict=False):
        seg = distance_km(*a, *b)
        if parcouru + seg >= cible or b == points[-1]:
            t = 0 if seg == 0 else min(1.0, (cible - parcouru) / seg)
            return (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
        parcouru += seg
    return points[-1]


def simuler_trajet(
    itineraire: list[tuple[float, float]],
    depart: datetime,
    *,
    nb_points: int = 30,
    vitesse_kmh: float = 50,
    deviation_km: float = 0,
    graine: int | None = 42,
) -> list[tuple[float, float, datetime]]:
    """Positions (lat, lon, horodatage). Si deviation_km > 0, le tiers central du trajet est décalé vers l'est."""
    aleas = random.Random(graine)
    total = longueur_km(itineraire)
    duree_h = total / vitesse_kmh
    points = []
    for i in range(nb_points):
        f = i / (nb_points - 1)
        lat, lon = interpoler(itineraire, f)
        # Bruit GPS réaliste (± 30 m environ)
        lat += aleas.uniform(-0.0003, 0.0003)
        lon += aleas.uniform(-0.0003, 0.0003)
        if deviation_km > 0 and 0.4 <= f <= 0.6:
            lon += deviation_km / (111.32 * math.cos(math.radians(lat)))
        points.append((lat, lon, depart + timedelta(hours=duree_h * f)))
    return points


def simuler_mesures(
    debut: datetime, fin: datetime, *, rupture_froid: bool = False, pas_min: int = 10, graine: int | None = 7
) -> list[tuple[str, float, datetime, str]]:
    """Température et humidité toutes les `pas_min` minutes ; en option 50 min au-dessus de 12 °C."""
    aleas = random.Random(graine)
    mesures = []
    t = debut
    milieu = debut + (fin - debut) / 2
    while t <= fin:
        temperature = 8 + aleas.uniform(-1, 1.5)
        if rupture_froid and milieu <= t <= milieu + timedelta(minutes=50):
            temperature = 15 + aleas.uniform(0, 2)
        mesures.append(("temperature", round(temperature, 1), t, "camion-frigo-simule"))
        mesures.append(("humidite", round(85 + aleas.uniform(-5, 5), 1), t, "camion-frigo-simule"))
        t += timedelta(minutes=pas_min)
    return mesures
