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


# --- Facteurs d'émission (P4) ----------------------------------------------------------------------------
# Chaque facteur : valeur, unité et source. Les valeurs marquées « hypothèse » sont des ordres de grandeur à
# remplacer par des valeurs officielles ; elles sont signalées comme telles dans docs/FORMULES.md et à l'écran.
PRG_N2O = 273  # potentiel de réchauffement global à 100 ans du N2O (GIEC, AR6, 2021)
EF1_N2O = 0.01  # kg N2O-N émis par kg d'azote apporté (GIEC 2019, vol. 4, chap. 11, tableau 11.1)

FACTEURS = {
    "azote_champ": {
        "valeur": EF1_N2O * 44 / 28 * PRG_N2O,  # = 4,29 kg CO2e / kg N
        "unite": "kg CO2e / kg N apporté",
        "source": "Émissions directes de N2O au champ : EF1 = 0,01 kg N2O-N/kg N (GIEC 2019, vol. 4, chap. 11) "
        "× 44/28 × PRG 273 (GIEC AR6)",
    },
    "uree_co2": {
        "valeur": 0.20 * 44 / 12,  # = 0,733 kg CO2 / kg urée
        "unite": "kg CO2 / kg urée",
        "source": "Hydrolyse de l'urée : 0,20 t C / t urée (GIEC 2006, vol. 4, chap. 11, éq. 11.13) × 44/12",
    },
    "herbicide": {
        "valeur": 6.3 * 44 / 12,
        "unite": "kg CO2e / kg de matière active",
        "source": "Fabrication : 6,3 kg C / kg m.a. (Lal R., 2004, Environment International 30, 981-990) × 44/12",
    },
    "insecticide": {
        "valeur": 5.1 * 44 / 12,
        "unite": "kg CO2e / kg de matière active",
        "source": "Fabrication : 5,1 kg C / kg m.a. (Lal, 2004) × 44/12 ; valeur aussi retenue pour un pesticide "
        "de type non précisé",
    },
    "fongicide": {
        "valeur": 3.9 * 44 / 12,
        "unite": "kg CO2e / kg de matière active",
        "source": "Fabrication : 3,9 kg C / kg m.a. (Lal, 2004) × 44/12",
    },
    "camion": {
        "valeur": 0.107,
        "unite": "kg CO2e / t·km",
        "source": "Poids lourd diesel, chargement moyen : ≈ 0,107 kg CO2e/t·km (facteurs de conversion GES du "
        "gouvernement britannique DESNZ/DEFRA 2023, valeur arrondie)",
    },
    "diesel": {
        "valeur": 74_100 * 36e-6,  # = 2,67 kg CO2 / L
        "unite": "kg CO2 / L",
        "source": "Combustion du gazole : 74 100 kg CO2/TJ (GIEC 2006, vol. 2, tableau 2.2) × 36 MJ/L",
    },
    "electricite": {
        "valeur": 0.55,
        "unite": "kg CO2e / kWh",
        "source": "HYPOTHÈSE : ordre de grandeur d'un réseau électrique majoritairement thermique (gaz, fioul) ; "
        "à remplacer par le facteur officiel du réseau béninois",
    },
    "bois": {
        "valeur": 0.0,
        "unite": "kg CO2e / kg",
        "source": "CO2 biogénique non compté (convention GIEC) ; CH4 et N2O de combustion négligés (simplification)",
    },
}

# Teneur en azote des engrais minéraux (fraction massique) ; engrais non reconnu → NPK 15-15-15
TENEUR_AZOTE = {"uree": 0.46, "npk": 0.15, "sulfate d'ammonium": 0.21, "can": 0.27}
TENEUR_AZOTE_DEFAUT = 0.15
ENGRAIS_ORGANIQUES = ("compost", "fumier", "fiente", "organique", "bokashi")
MOTS_HERBICIDE = ("glyphosate", "herbicide", "atrazine", "paraquat", "2,4-d")
MOTS_FONGICIDE = ("fongicide", "mancozebe", "mancozèbe", "cuivre", "soufre", "azoxystrobine")


def e_engrais(nom: str, quantite_kg: float) -> tuple[float, dict]:
    """Émissions d'un engrais apporté : N2O au champ (+ CO2 de l'urée). Engrais organique → 0 (simplification)."""
    n = nom.lower()
    if any(m in n for m in ENGRAIS_ORGANIQUES):
        return 0.0, {"type": "engrais organique", "kg_n": 0.0}
    teneur = next((t for cle, t in TENEUR_AZOTE.items() if cle in n.replace("é", "e")), TENEUR_AZOTE_DEFAUT)
    kg_n = quantite_kg * teneur
    e = kg_n * FACTEURS["azote_champ"]["valeur"]
    if "uree" in n.replace("é", "e"):
        e += quantite_kg * FACTEURS["uree_co2"]["valeur"]
    return e, {"type": "engrais minéral", "teneur_azote": teneur, "kg_n": kg_n}


def type_pesticide(nom: str) -> str:
    n = nom.lower()
    if any(m in n for m in MOTS_HERBICIDE):
        return "herbicide"
    if any(m in n for m in MOTS_FONGICIDE):
        return "fongicide"
    return "insecticide"


def e_pesticide(nom: str, quantite_kg_ma: float) -> tuple[float, dict]:
    """Émissions de fabrication d'un pesticide (kg de matière active)."""
    t = type_pesticide(nom)
    return quantite_kg_ma * FACTEURS[t]["valeur"], {"type": t}
