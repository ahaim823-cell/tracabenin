"""Tests unitaires P3 (IA) : valeurs calculées à la main pour chaque règle et formule ajoutée."""

import math
import uuid
from datetime import date

import pytest

from app.formules import ndvi as f_ndvi
from app.formules.credit import score_credit
from app.formules.risque import score_risque, score_seuil
from app.ia import chatbot, conseils, meteo, previsions, scores, teledetection, vision
from app.ia.anomalies import normaliser_nom, similarite_nom


# --- NDVI : stress hydrique et déforestation (A7.b1-b3) ------------------------------------------------------
class TestNdviApplications:
    def test_baisse_relative_a_la_main(self):
        # (0,50 − 0,35) / 0,50 = 0,30
        assert f_ndvi.baisse_relative(0.50, 0.35) == pytest.approx(0.30)
        assert f_ndvi.baisse_relative(0.40, 0.44) == pytest.approx(-0.10)
        with pytest.raises(ValueError):
            f_ndvi.baisse_relative(0, 0.3)

    def test_stress_si_baisse_superieure_a_20_pourcent_en_30_jours(self):
        assert f_ndvi.stress_hydrique(0.50, 0.35) is True  # 30 %
        assert f_ndvi.stress_hydrique(0.50, 0.42) is False  # 16 %
        assert f_ndvi.stress_hydrique(0.50, 0.40) is False  # exactement 20 % : pas « plus de 20 % »

    def test_statut_eudr(self):
        assert f_ndvi.statut_deforestation(0.78, 0.30) == "non_conforme"  # forêt 2020 → défrichée
        assert f_ndvi.statut_deforestation(0.70, 0.50) == "a_verifier"  # baisse 28,6 % sans passer sous 0,40
        assert f_ndvi.statut_deforestation(0.65, 0.60) == "conforme"  # baisse 7,7 %
        assert f_ndvi.statut_deforestation(0.50, 0.20) == "conforme"  # pas de forêt en 2020

    def test_reflectances_simulees_redonnent_le_ndvi_cible_par_la_formule(self):
        pid = uuid.UUID(int=42)
        fin = date(2026, 11, 30)
        for d in (date(2020, 12, 5), date(2026, 6, 1), fin):
            nir, rouge = teledetection.reflectances(pid, "anacarde", d, "normal", fin)
            cible = teledetection.ndvi_cible(pid, "anacarde", d, "normal", fin)
            assert f_ndvi.ndvi(nir, rouge) == pytest.approx(cible, abs=2e-3)

    def test_scenarios_simules(self):
        pid, fin = uuid.UUID(int=7), date(2026, 11, 30)
        dates = teledetection.dates_serie(fin)
        assert len(dates) == 4 + 37 and dates[-1] == fin

        def ndvi(scenario, d):
            return f_ndvi.ndvi(*teledetection.reflectances(pid, "karite", d, scenario, fin))

        # Déforestation : forêt dense en 2020, couvert perdu ensuite
        assert ndvi("deforestation", date(2020, 12, 5)) > 0.6
        assert ndvi("deforestation", date(2025, 12, 15)) < 0.4
        # Stress : chute > 20 % sur les 30 derniers jours ; scénario normal : pas d'alerte
        assert f_ndvi.stress_hydrique(ndvi("stress", dates[-4]), ndvi("stress", fin))
        assert not f_ndvi.stress_hydrique(ndvi("normal", dates[-4]), ndvi("normal", fin))


# --- Scores de risque (A7.c5) -------------------------------------------------------------------------------
class TestRisque:
    def test_score_seuil(self):
        assert score_seuil(3, 3) == 0.5  # au seuil exact
        assert score_seuil(4.5, 3) == 0.75
        assert score_seuil(-4.5, 3) == 0.75  # |z|
        assert score_seuil(9, 3) == 1.0  # borné
        with pytest.raises(ValueError):
            score_seuil(1, 0)

    def test_risque_a_la_main(self):
        assert score_risque([]) == 0.0
        assert score_risque([0.5, 0.5]) == pytest.approx(0.75)  # 1 − 0,5 × 0,5
        assert score_risque([0.6, 0.5, 0.2]) == pytest.approx(0.84)  # 1 − 0,4 × 0,5 × 0,8
        assert score_risque([1.0, 0.3]) == 1.0
        with pytest.raises(ValueError):
            score_risque([1.2])

    def test_risque_toujours_dans_0_1(self):
        import random

        a = random.Random(1)
        for _ in range(200):
            r = score_risque([a.random() for _ in range(a.randint(0, 8))])
            assert 0.0 <= r <= 1.0


# --- Doublons -------------------------------------------------------------------------------------------------
def test_normalisation_des_noms():
    assert normaliser_nom("Exploitation Koffi Agbo") == normaliser_nom("AGBO Koffi") == "agbo koffi"
    assert normaliser_nom("Sènan Gbaguidi") == "gbaguidi senan"
    assert similarite_nom("Koffi Agbo", "Koffi Agbbo") > 0.85
    assert similarite_nom("Koffi Agbo", "Mariam Sanni") < 0.5


# --- Prévisions (A7.d1-d2) ------------------------------------------------------------------------------------
class TestPrevisions:
    def test_mae_mape_a_la_main(self):
        # écarts 10 et 20 → MAE 15 ; 10/100 et 20/200 → MAPE 10 %
        mae, mape = previsions.mae_mape([100, 200], [110, 180])
        assert mae == 15 and mape == pytest.approx(10.0)

    def test_mois_de_vente_prix_maximal(self):
        r = previsions.mois_vente_recommande(["2027-01", "2027-02", "2027-03"], [300, 340, 320])
        assert r == {"mois": "2027-02", "libelle": "février 2027", "prix_prevu": 340}
        # Égalité : le mois le plus proche (stockage plus court)
        r = previsions.mois_vente_recommande(["2027-01", "2027-02", "2027-03"], [300, 320, 320])
        assert r["mois"] == "2027-02"
        with pytest.raises(ValueError):
            previsions.mois_vente_recommande([], [])

    def test_series_simulees_deterministes(self):
        mois, prix = previsions.serie_prix("anacarde", date(2026, 11, 30))
        assert mois[0] == "2016-01" and mois[-1] == "2026-10" and len(mois) == 130
        assert previsions.serie_prix("anacarde", date(2026, 11, 30))[1] == prix
        # Creux saisonnier en avril (pleine récolte) : avril est moins cher que octobre la même année
        assert prix[mois.index("2025-04")] < prix[mois.index("2025-10")]


# --- Météo et conseils (A7.d3, A7.d5) ------------------------------------------------------------------------
class TestMeteoConseils:
    def test_alertes_climatiques(self):
        historique = [{"date": f"2026-07-{i:02d}", "pluie_mm": 0.5} for i in range(1, 31)]  # 15 mm en 30 j
        prevues = [
            {"date": "2026-08-01", "pluie_mm": 62.0, "t_max_c": 30.0},
            {"date": "2026-08-02", "pluie_mm": 0.0, "t_max_c": 39.5},
        ]
        types = [a["type"] for a in meteo.alertes_climatiques(historique, prevues, 10.3, 7)]
        assert types == ["forte_pluie", "chaleur", "secheresse"]
        # Saison sèche (janvier au nord) : peu de pluie n'est pas une sécheresse anormale
        assert meteo.alertes_climatiques(historique, [], 10.3, 1) == []

    def test_meteo_deterministe(self):
        assert meteo.jour("Savalou", date(2026, 7, 1)) == meteo.jour("Savalou", date(2026, 7, 1))
        m = meteo.meteo_commune("Kandi", date(2026, 11, 30))
        assert m["simule"] is True and len(m["historique_30j"]) == 30 and len(m["previsions_7j"]) == 7

    def test_regles_par_filiere_mois_et_condition(self):
        codes = [c["regle"] for c in conseils.conseils("anacarde", 3, {"alertes": ["forte_pluie"]})]
        assert codes[0] == "ACJ-STOCK-PLUIE"  # conseil déclenché par une alerte en premier
        assert "ACJ-RAMASSAGE" in codes and "ACJ-PAREFEU" not in codes
        assert conseils.conseils("soja", 12, {}) == []
        codes = [
            c["regle"] for c in conseils.conseils("karite", 12, {"stress_hydrique": True, "mode": "bio"})
        ]
        assert set(codes) == {"KAR-PAREFEU", "TOUS-STRESS", "TOUS-BIO"}
        assert "TOUS-EUDR" in [
            c["regle"] for c in conseils.conseils("soja", 1, {"statut_eudr": "non_conforme"})
        ]


# --- Chatbot (A7.e1) ------------------------------------------------------------------------------------------
class TestChatbot:
    def test_base_20_questions_en_fon_et_yoruba(self):
        entrees = chatbot.base()["entrees"]
        assert len(entrees) >= 30
        assert sum(1 for e in entrees if "fon" in e["reponses"]) >= 20
        assert sum(1 for e in entrees if "yo" in e["reponses"]) >= 20

    def test_tfidf_cosinus(self):
        index = chatbot.Index([("a", "prix de l'anacarde"), ("b", "comment créer un lot")])
        resultat = dict(index.chercher("prix de l'anacarde"))
        assert resultat["a"] == pytest.approx(1.0)
        assert resultat["b"] < 0.3

    @pytest.mark.parametrize(
        ("question", "langue", "attendu"),
        [
            ("Comment m'inscrire ?", "fr", "inscription"),
            ("how do I get paid", "en", "paiement"),
            ("Báwo ni mo ṣe lè forúkọ sílẹ̀?", "yo", "inscription"),
            ("Nɛ̌ un na blo lɔ̀tu gbɔn ?", "fon", "creer_lot"),
            ("quelle humidite pour vendre les noix", "fr", "humidite"),
            ("mes feuilles ont des taches brunes", "fr", "maladies"),
        ],
    )
    def test_questions_reconnues(self, question, langue, attendu):
        r = chatbot.repondre_faq(question, langue)
        assert r["type"] == "faq" and r["id"] == attendu
        assert r["langue"] == langue

    def test_hors_sujet_et_langue_sans_traduction(self):
        assert chatbot.repondre_faq("recette du gâteau au chocolat", "fr")["type"] == "inconnu"
        r = chatbot.repondre_faq("Normes de qualité du soja", "fon")
        assert r["type"] == "faq" and r["langue"] == "fr" and r["traduction_indisponible"] is True

    def test_code_de_lot_detecte(self):
        assert (
            chatbot.MOTIF_LOT.search("d'où vient tb-acj-2026-23wu8d ?").group(0).upper()
            == "TB-ACJ-2026-23WU8D"
        )
        assert chatbot.MOTIF_LOT.search("lot TB-ACJ-26-X") is None


# --- Vision : du classifieur au grade (A7.a2-a4) ------------------------------------------------------------
SEUILS_ANACARDE = {
    "A": {"calibre": {"min": 48}, "humidite": {"max": 8}, "defauts": {"max": 5}},
    "B": {"calibre": {"min": 44}, "humidite": {"max": 10}, "defauts": {"max": 10}},
}


@pytest.fixture
def classeur(monkeypatch):
    """Remplace le réseau de neurones par des probabilités fixées : on teste la logique de grade seule."""

    def fixer(probas: dict[str, float]):
        monkeypatch.setattr(vision, "classer", lambda nom, contenu: probas)
        monkeypatch.setattr(vision, "fiche", lambda nom: {"version": "test", "titre": "test", "demo": False})

    return fixer


class TestGradeVision:
    def test_grade_A_amande_entiere_gros_calibre(self, classeur):
        classeur({"240": 1.0, "White": 0.0, "SW": 0.0, "Split": 0.0, "Blackcashew": 0.0, "Rawcashew": 0.0})
        r = vision.analyser_produit("anacarde", b"x", SEUILS_ANACARDE, {"humidite": 7})
        assert r["grade"] == "A" and r["mesures"]["calibre"] == 52 and r["taux_defauts_pct"] == 0

    def test_defauts_et_calibre_estimes_a_la_main(self, classeur):
        # défauts = 100 × (0,03 × 1) = 3 % ; KOR = (0,97 × 48 + 0,03 × 40) / 1 = 47,76 → < 48 : grade B
        classeur({"White": 0.97, "Blackcashew": 0.03, "240": 0, "SW": 0, "Split": 0, "Rawcashew": 0})
        r = vision.analyser_produit("anacarde", b"x", SEUILS_ANACARDE, {"humidite": 7})
        assert r["taux_defauts_pct"] == pytest.approx(3.0)
        assert r["defauts"] == {"moisissure_parasites": 3.0}
        assert r["mesures"]["calibre"] == pytest.approx(47.8)
        assert r["grade"] == "B"

    def test_roussie_compte_pour_moitie_et_mesure_saisie_prioritaire(self, classeur):
        # défauts = 100 × 0,4 × 0,5 = 20 % → grade C ; mais un taux mesuré de 4 % remplace l'estimation
        classeur({"SW": 0.4, "240": 0.6, "White": 0, "Split": 0, "Blackcashew": 0, "Rawcashew": 0})
        assert vision.analyser_produit("anacarde", b"x", SEUILS_ANACARDE, {"humidite": 7})["grade"] == "C"
        r = vision.analyser_produit(
            "anacarde", b"x", SEUILS_ANACARDE, {"humidite": 7, "defauts": 4, "calibre": 50}
        )
        assert r["grade"] == "A" and "defauts" not in r["estimations"] and "calibre" not in r["estimations"]

    def test_noix_brute_sans_kor_mesure_pas_de_grade_A_B(self, classeur):
        classeur({"Rawcashew": 0.9, "240": 0.1, "White": 0, "SW": 0, "Split": 0, "Blackcashew": 0})
        r = vision.analyser_produit("anacarde", b"x", SEUILS_ANACARDE, {"humidite": 7})
        assert r["grade"] == "C" and r["criteres_manquants"] == ["calibre"]

    def test_modele_demo_filtre_les_classes_de_la_filiere(self, classeur):
        classeur({"soja_sain": 0.3, "soja_casse": 0.1, "soja_impuretes": 0.0, "karite_sain": 0.6})
        seuils = {
            "A": {"humidite": {"max": 13}, "defauts": {"max": 2}},
            "B": {"humidite": {"max": 14}, "defauts": {"max": 5}},
        }
        r = vision.analyser_produit("soja", b"x", seuils, {"humidite": 12})
        # Renormalisation sur le soja : 0,3/0,4 et 0,1/0,4 → 25 % de grains cassés → grade C
        assert r["probabilites"] == {"soja_sain": 0.75, "soja_casse": 0.25, "soja_impuretes": 0.0}
        assert r["taux_defauts_pct"] == pytest.approx(25.0) and r["grade"] == "C"

    def test_humidite_estimee_par_regression_demo(self, classeur):
        # Étalonnage simulé : lecture = 300 + 38 × humidité → une lecture de 604 correspond à ≈ 8 %
        assert vision.humidite_depuis_capteur(604) == pytest.approx(8.0, abs=0.3)
        classeur({"240": 1.0, "White": 0, "SW": 0, "Split": 0, "Blackcashew": 0, "Rawcashew": 0})
        r = vision.analyser_produit("anacarde", b"photo", SEUILS_ANACARDE)
        assert r["humidite_estimee"] is not None and r["demo"] is True
        assert "humidite" in r["estimations"]
        # Même photo → même lecture simulée (déterministe)
        assert (
            vision.analyser_produit("anacarde", b"photo", SEUILS_ANACARDE)["humidite_estimee"]
            == r["humidite_estimee"]
        )


# --- Scores qualité et crédit (A7.f1, A7.f3) -----------------------------------------------------------------
def test_bareme_qualite():
    assert scores.score_qualite_grade("A") == 1.0
    assert scores.score_qualite_grade("B") == 0.6
    assert scores.score_qualite_grade("C") == 0.2
    assert scores.score_qualite_grade(None) is None


def test_modele_de_credit_et_formule():
    m = scores.modele_credit()
    assert m["demo"] is True and len(m["betas"]) == len(m["variables"]) == 7
    # Variables à leur moyenne (x standardisées = 0) : p = σ(β0)
    p = score_credit(m["beta0"], m["betas"], [0.0] * 7)
    assert p == pytest.approx(1 / (1 + math.exp(-m["beta0"])))
    # La régression retrouve le sens des effets simulés : conformité favorable, risque défavorable
    noms = [v["nom"] for v in m["variables"]]
    assert m["betas"][noms.index("conformite")] > 0 > m["betas"][noms.index("risque")]
    assert m["metriques_test"]["auc"] > 0.7
