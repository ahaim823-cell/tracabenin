"""Formule 5 : indice de végétation. NDVI = (NIR − Rouge) / (NIR + Rouge), dans [−1, 1]."""


def ndvi(nir: float, rouge: float) -> float:
    if nir < 0 or rouge < 0:
        raise ValueError("les réflectances doivent être positives ou nulles")
    if nir + rouge == 0:
        raise ValueError("NDVI indéfini si NIR + Rouge = 0")
    return (nir - rouge) / (nir + rouge)
