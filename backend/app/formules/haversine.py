"""Formule 2 : distance d'itinéraire (haversine).

d = 2R · arcsin( sqrt( sin²(Δφ/2) + cos(φ1) · cos(φ2) · sin²(Δλ/2) ) ),  R = 6371 km
"""

import math

R_TERRE_KM = 6371.0


def distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = phi2 - phi1
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    # min(1, ...) protège contre un arrondi flottant légèrement supérieur à 1
    return 2 * R_TERRE_KM * math.asin(min(1.0, math.sqrt(a)))


def distance_a_itineraire_km(point: tuple[float, float], itineraire: list[tuple[float, float]]) -> float:
    """Distance (km) d'un point (lat, lon) à l'itinéraire prévu (polyligne de points (lat, lon)).

    Pour chaque segment, on échantillonne le segment finement et on retient la distance haversine
    minimale : simple, suffisamment précis à l'échelle du Bénin (pas de 100 m maximum).
    """
    if not itineraire:
        raise ValueError("itinéraire vide")
    if len(itineraire) == 1:
        return distance_km(*point, *itineraire[0])
    meilleure = math.inf
    for (la1, lo1), (la2, lo2) in zip(itineraire, itineraire[1:], strict=False):
        longueur = distance_km(la1, lo1, la2, lo2)
        pas = max(1, math.ceil(longueur / 0.1))
        for k in range(pas + 1):
            t = k / pas
            meilleure = min(meilleure, distance_km(*point, la1 + t * (la2 - la1), lo1 + t * (lo2 - lo1)))
    return meilleure


def est_deviation(point: tuple[float, float], itineraire: list[tuple[float, float]], d_max_km: float) -> bool:
    """Alerte si le point s'éloigne de plus de D km du trajet prévu (SPEC §5.6)."""
    return distance_a_itineraire_km(point, itineraire) > d_max_km
