"""Formule 9 : empreinte carbone d'un lot (kg CO2e).

E_lot = E_intrants + E_transport + E_transformation
E_transport = distance (km) × masse (t) × facteur d'émission (kg CO2e / t·km)
Les facteurs d'émission et leurs sources sont documentés dans docs/FORMULES.md.
"""

from collections.abc import Iterable


def e_transport(distance_km: float, masse_t: float, facteur_kg_par_tkm: float) -> float:
    if distance_km < 0 or masse_t < 0 or facteur_kg_par_tkm < 0:
        raise ValueError("valeurs négatives interdites")
    return distance_km * masse_t * facteur_kg_par_tkm


def e_somme(postes: Iterable[tuple[float, float]]) -> float:
    """Somme de (quantité × facteur) : intrants (kg × kgCO2e/kg) ou transformation (kWh × kgCO2e/kWh)."""
    total = 0.0
    for quantite, facteur in postes:
        if quantite < 0 or facteur < 0:
            raise ValueError("valeurs négatives interdites")
        total += quantite * facteur
    return total


def e_lot(e_intrants: float, e_transport_total: float, e_transformation: float) -> float:
    return e_intrants + e_transport_total + e_transformation
