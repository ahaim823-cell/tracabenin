"""Tests des formules de docs/FORMULES.md avec des valeurs calculées à la main (règle CLAUDE.md n° 11).

Les hash de référence ont été calculés indépendamment du code avec l'outil `sha256sum` :
    printf 'GENESIS' | sha256sum
    printf '{"quantite_kg":100,"type":"recolte"}<H0>' | sha256sum
"""

import math

import pytest

from app.formules import (
    bilan_matiere,
    carbone,
    chainage,
    conformite,
    credit,
    haversine,
    ndvi,
    qualite,
    rendement,
)

H0 = "901131d838b17aac0f7885b81e03cbdc9f5157a00343d30ab22083685ed1416a"
H1 = "c635e9cdba0da7d2838dc84165d39118a3fca27bd468811363c3171d148d6893"
H2 = "50196d2df0b312db780cb743aaca14dde58c6e8ff29cb27376b0cabb476fdb4c"
EVT1 = {"type": "recolte", "quantite_kg": 100}
EVT2 = {"type": "collecte", "lieu": "Savalou"}


# --- 1. Chaînage -----------------------------------------------------------
class TestChainage:
    def test_h0(self):
        assert chainage.H_0 == H0

    def test_json_canonique_trie_les_cles_sans_espace(self):
        assert chainage.json_canonique({"b": 1, "a": "é"}) == '{"a":"é","b":1}'.encode()

    def test_h1_et_h2(self):
        assert chainage.hash_evenement(EVT1, H0) == H1
        assert chainage.chainer([EVT1, EVT2]) == [H1, H2]

    def test_ordre_des_cles_sans_effet(self):
        assert chainage.hash_evenement({"quantite_kg": 100, "type": "recolte"}, H0) == H1

    def test_modification_passee_change_tous_les_hash_suivants(self):
        falsifie = chainage.chainer([{"type": "recolte", "quantite_kg": 101}, EVT2])
        assert falsifie[0] != H1 and falsifie[1] != H2

    def test_premier_ecart(self):
        assert chainage.premier_ecart([EVT1, EVT2], [H1, H2]) is None
        assert chainage.premier_ecart([EVT1, {"type": "collecte", "lieu": "Zè"}], [H1, H2]) == 1
        assert chainage.premier_ecart([EVT1], [H1, H2]) == 1


# --- 2. Haversine ------------------------------------------------------------
class TestHaversine:
    def test_un_degre_de_longitude_a_l_equateur(self):
        # d = 2R·arcsin(sin(0,5°)) = R·(π/180) = 6371 × 0,0174532925 = 111,19493 km
        assert haversine.distance_km(0, 0, 0, 1) == pytest.approx(111.19493, abs=1e-4)

    def test_equateur_au_pole(self):
        # d = R·π/2 = 10 007,5434 km
        assert haversine.distance_km(0, 0, 90, 0) == pytest.approx(10007.5434, abs=1e-3)

    def test_distance_nulle_et_symetrie(self):
        assert haversine.distance_km(7.93, 1.98, 7.93, 1.98) == 0
        assert haversine.distance_km(7.93, 1.98, 6.37, 2.42) == pytest.approx(
            haversine.distance_km(6.37, 2.42, 7.93, 1.98)
        )

    def test_distance_a_itineraire(self):
        # Itinéraire le long de l'équateur de (0,0) à (0,1) ; point à 0,1° de latitude au milieu :
        # distance attendue = R·0,1·π/180 = 11,1195 km
        d = haversine.distance_a_itineraire_km((0.1, 0.5), [(0, 0), (0, 1)])
        assert d == pytest.approx(11.1195, abs=0.01)
        assert haversine.est_deviation((0.1, 0.5), [(0, 0), (0, 1)], d_max_km=5)
        assert not haversine.est_deviation((0.01, 0.5), [(0, 0), (0, 1)], d_max_km=5)


# --- 3. Bilan matière --------------------------------------------------------
class TestBilanMatiere:
    def test_perte_normale_pas_d_anomalie(self):
        # (1000 − 950) / 1000 = 0,05 ; |0,05 − 0,05| = 0 ≤ 0,05
        e = bilan_matiere.ecart_bilan([600, 400], [950])
        assert e == pytest.approx(0.05)
        assert not bilan_matiere.est_anomalie_bilan(e, 0.05, 0.05)

    def test_perte_excessive(self):
        # (1000 − 800) / 1000 = 0,20 ; |0,20 − 0,05| = 0,15 > 0,05
        e = bilan_matiere.ecart_bilan([1000], [500, 300])
        assert e == pytest.approx(0.20)
        assert bilan_matiere.est_anomalie_bilan(e, 0.05, 0.05)

    def test_ajout_frauduleux(self):
        # (1000 − 1050) / 1000 = −0,05 ; |−0,05 − 0,05| = 0,10 > 0,05
        e = bilan_matiere.ecart_bilan([1000], [1050])
        assert e == pytest.approx(-0.05)
        assert bilan_matiere.est_anomalie_bilan(e, 0.05, 0.05)
        assert bilan_matiere.sorties_superieures_aux_entrees(e)

    def test_entrees_nulles(self):
        with pytest.raises(ValueError):
            bilan_matiere.ecart_bilan([], [10])


# --- 4. Rendement -----------------------------------------------------------
class TestRendement:
    def test_rendement(self):
        assert rendement.rendement(2000, 2) == 1000

    def test_z_normal_et_anormal(self):
        # μ = 800, σ = 100 ; y = 1000 → z = 2 ; y = 1200 → z = 4 ; y = 450 → z = −3,5
        assert rendement.score_z(1000, 800, 100) == 2
        assert not rendement.est_anomalie_rendement(2)
        assert rendement.score_z(rendement.rendement(2400, 2), 800, 100) == 4
        assert rendement.est_anomalie_rendement(4)
        assert rendement.est_anomalie_rendement(rendement.score_z(450, 800, 100))
        assert not rendement.est_anomalie_rendement(3.0)  # strictement supérieur à 3

    def test_moyenne_ecart_type(self):
        # [1..5] : μ = 3 ; σ = sqrt((4+1+0+1+4)/4) = sqrt(2,5) = 1,5811388
        mu, sigma = rendement.moyenne_ecart_type([1, 2, 3, 4, 5])
        assert mu == 3
        assert sigma == pytest.approx(1.5811388, abs=1e-6)

    def test_erreurs(self):
        with pytest.raises(ValueError):
            rendement.rendement(10, 0)
        with pytest.raises(ValueError):
            rendement.score_z(1, 1, 0)


# --- 5. NDVI ----------------------------------------------------------------
class TestNdvi:
    def test_valeurs(self):
        assert ndvi.ndvi(0.5, 0.1) == pytest.approx(0.4 / 0.6)  # 0,666667
        assert ndvi.ndvi(0.1, 0.5) == pytest.approx(-0.4 / 0.6)
        assert ndvi.ndvi(0.3, 0.3) == 0
        assert ndvi.ndvi(1.0, 0.0) == 1

    def test_indefini(self):
        with pytest.raises(ValueError):
            ndvi.ndvi(0, 0)


# --- 6. Conformité ----------------------------------------------------------
class TestConformite:
    def test_poids_somme_un(self):
        assert sum(conformite.POIDS.values()) == pytest.approx(1.0)

    def test_exemple_a_la_main(self):
        # 0,25×1 + 0,25×0,5 + 0,20×0,8 + 0,15×0,6 + 0,15×1 = 0,25 + 0,125 + 0,16 + 0,09 + 0,15 = 0,775
        c, detail = conformite.score_conformite(
            {"documents": 1, "tracabilite": 0.5, "qualite": 0.8, "environnement": 0.6, "livraison": 1}
        )
        assert c == pytest.approx(0.775)
        assert detail["tracabilite"] == pytest.approx(0.125)
        assert detail["environnement"] == pytest.approx(0.09)

    def test_bornes(self):
        with pytest.raises(ValueError):
            conformite.score_conformite(
                {"documents": 1.2, "tracabilite": 0, "qualite": 0, "environnement": 0, "livraison": 0}
            )
        with pytest.raises(ValueError):
            conformite.score_conformite({"documents": 1})


# --- 7. Crédit --------------------------------------------------------------
class TestCredit:
    def test_valeurs(self):
        assert credit.score_credit(0, [], []) == 0.5  # 1/(1+e^0)
        # z = −2 + 0,5×2 + 1×1 = 0 → 0,5
        assert credit.score_credit(-2, [0.5, 1], [2, 1]) == pytest.approx(0.5)
        # z = ln 3 → 1/(1 + 1/3) = 0,75
        assert credit.score_credit(math.log(3), [], []) == pytest.approx(0.75)
        # z = −1 + 2×1 = 1 → 1/(1+e^−1) = 0,7310586
        assert credit.score_credit(-1, [2], [1]) == pytest.approx(0.7310586, abs=1e-7)

    def test_stabilite(self):
        assert credit.score_credit(-1000, [], []) == pytest.approx(0.0)
        assert credit.score_credit(1000, [], []) == pytest.approx(1.0)


# --- 8. Grade qualité --------------------------------------------------------
SEUILS_ANACARDE = {
    "A": {"calibre": {"min": 48}, "humidite": {"max": 8}, "defauts": {"max": 5}},
    "B": {"calibre": {"min": 44}, "humidite": {"max": 10}, "defauts": {"max": 10}},
}


class TestGrade:
    def test_grades(self):
        assert qualite.attribuer_grade({"calibre": 50, "humidite": 7, "defauts": 3}, SEUILS_ANACARDE) == "A"
        assert qualite.attribuer_grade({"calibre": 50, "humidite": 9, "defauts": 3}, SEUILS_ANACARDE) == "B"
        assert qualite.attribuer_grade({"calibre": 42, "humidite": 7, "defauts": 3}, SEUILS_ANACARDE) == "C"
        # bornes incluses
        assert qualite.attribuer_grade({"calibre": 48, "humidite": 8, "defauts": 5}, SEUILS_ANACARDE) == "A"

    def test_mesure_manquante(self):
        assert qualite.attribuer_grade({"calibre": 50}, SEUILS_ANACARDE) == "C"


# --- 9. Carbone -------------------------------------------------------------
class TestCarbone:
    def test_transport(self):
        # 180 km × 10 t × 0,1 kg CO2e/t·km = 180 kg CO2e
        assert carbone.e_transport(180, 10, 0.1) == pytest.approx(180)

    def test_lot(self):
        # intrants : 50 kg engrais × 1,5 + 2 kg pesticide × 10 = 75 + 20 = 95
        e_i = carbone.e_somme([(50, 1.5), (2, 10)])
        assert e_i == pytest.approx(95)
        # transformation : 100 kWh × 0,5 = 50 ; total = 95 + 180 + 50 = 325
        e_t = carbone.e_somme([(100, 0.5)])
        assert carbone.e_lot(e_i, carbone.e_transport(180, 10, 0.1), e_t) == pytest.approx(325)

    def test_negatif(self):
        with pytest.raises(ValueError):
            carbone.e_transport(-1, 1, 1)
