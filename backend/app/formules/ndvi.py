"""Formule 5 : indice de végétation. NDVI = (NIR − Rouge) / (NIR + Rouge), dans [−1, 1]."""


def ndvi(nir: float, rouge: float) -> float:
    if nir < 0 or rouge < 0:
        raise ValueError("les réflectances doivent être positives ou nulles")
    if nir + rouge == 0:
        raise ValueError("NDVI indéfini si NIR + Rouge = 0")
    return (nir - rouge) / (nir + rouge)


# --- Applications (P3) ----------------------------------------------------------------------------------

SEUIL_STRESS = 0.20  # A7.b3 : baisse de plus de 20 % en 30 jours
SEUIL_FORET = 0.60  # NDVI de saison sèche au-dessus duquel le couvert est considéré comme forestier
SEUIL_PERTE_COUVERT = 0.40  # sous ce NDVI, une ancienne forêt est considérée comme défrichée


def baisse_relative(ndvi_avant: float, ndvi_apres: float) -> float:
    """Baisse relative = (NDVI_avant − NDVI_après) / NDVI_avant (positive si la végétation recule)."""
    if ndvi_avant <= 0:
        raise ValueError("NDVI de référence strictement positif requis")
    return (ndvi_avant - ndvi_apres) / ndvi_avant


def stress_hydrique(ndvi_avant: float, ndvi_apres: float, seuil: float = SEUIL_STRESS) -> bool:
    """Alerte de stress hydrique si le NDVI baisse de plus de `seuil` (20 %) sur la période (30 jours)."""
    return baisse_relative(ndvi_avant, ndvi_apres) > seuil


def statut_deforestation(ndvi_2020: float, ndvi_actuel: float) -> str:
    """Statut EUDR (date butoir 31/12/2020) par comparaison du couvert de 2020 et du couvert actuel.

    - « non_conforme » : forêt en 2020 (NDVI ≥ 0,60) et couvert actuel < 0,40 (défrichement après 2020) ;
    - « a_verifier » : forêt en 2020 et baisse relative > 20 % sans passer sous 0,40 ;
    - « conforme » sinon (pas de forêt en 2020, ou couvert maintenu).
    """
    if ndvi_2020 >= SEUIL_FORET:
        if ndvi_actuel < SEUIL_PERTE_COUVERT:
            return "non_conforme"
        if baisse_relative(ndvi_2020, ndvi_actuel) > SEUIL_STRESS:
            return "a_verifier"
    return "conforme"
