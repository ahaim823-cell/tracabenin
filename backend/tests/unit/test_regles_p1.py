"""Tests unitaires des règles P1 : valeurs calculées à la main."""

from datetime import UTC, date, datetime, timedelta

import pytest

from app.formules.bilan_matiere import ecart_bilan, est_anomalie_bilan
from app.services import regles


# --- A4.1 code de lot ---------------------------------------------------------------------------
def test_code_lot_format_et_unicite_sur_10000_generations():
    vus: set[str] = set()
    for _ in range(10_000):
        code = regles.generer_code_lot("ANA", 2026, existe=vus.__contains__)
        assert regles.FORMAT_CODE.match(code), code
        assert code not in vus
        vus.add(code)
    assert len(vus) == 10_000


def test_code_lot_collision_provoque_un_nouveau_tirage():
    tirages = iter(["AAAAAA", "AAAAAA", "BBBBBB"])
    existants = {"TB-SOJ-2026-AAAAAA"}
    code = regles.generer_code_lot("soj", 2026, existe=existants.__contains__, hasard=lambda: next(tirages))
    assert code == "TB-SOJ-2026-BBBBBB"


def test_code_lot_echec_si_toujours_en_collision():
    with pytest.raises(RuntimeError):
        regles.generer_code_lot("KAR", 2026, existe=lambda _c: True, hasard=lambda: "CCCCCC", essais_max=3)


# --- A2.2 marche GPS et superficie ----------------------------------------------------------------
def test_fermeture_polygone_ajoute_le_premier_point_et_retire_les_doublons():
    pts = [(7.0, 2.0), (7.0, 2.0), (7.0, 2.001), (7.001, 2.001), (7.001, 2.0)]
    assert regles.fermer_polygone(pts) == [(7.0, 2.0), (7.0, 2.001), (7.001, 2.001), (7.001, 2.0), (7.0, 2.0)]


def test_fermeture_polygone_refuse_moins_de_3_points():
    with pytest.raises(ValueError):
        regles.fermer_polygone([(7.0, 2.0), (7.0, 2.001), (7.0, 2.0)])


def test_superficie_carre_a_l_equateur():
    # Carré de 0,01° × 0,01° à l'équateur : côté = 6 371 000 × 0,01 × π/180 = 1 111,949 m
    # Aire = 1 111,949² = 1 236 431 m² = 123,643 ha
    pts = [(0.0, 0.0), (0.0, 0.01), (0.01, 0.01), (0.01, 0.0)]
    assert regles.superficie_ha_approx(pts) == pytest.approx(123.643, rel=1e-3)


def test_superficie_carre_a_savalou_a_1_pourcent_de_la_reference():
    # À φ = 7,93° (Savalou), un carré de 0,001° : côté N-S = 111,195 m, côté E-O = 111,195 × cos(7,9305°) = 110,131 m
    # Aire de référence = 111,195 × 110,131 = 12 245,9 m² = 1,22459 ha
    pts = [(7.93, 1.97), (7.93, 1.971), (7.931, 1.971), (7.931, 1.97)]
    assert regles.superficie_ha_approx(pts) == pytest.approx(1.22459, rel=0.01)


# --- A4.4 fusion / division -----------------------------------------------------------------------
def test_fusion_somme_des_parents():
    assert regles.quantite_fusion([400.0, 350.5, 249.5]) == 1000.0


def test_fusion_refuse_un_seul_lot():
    with pytest.raises(ValueError):
        regles.quantite_fusion([100.0])


def test_division_renvoie_le_reste():
    assert regles.verifier_division(1000.0, [600.0, 380.0]) == pytest.approx(20.0)


def test_division_superieure_au_parent_refusee():
    with pytest.raises(ValueError, match="dépasse"):
        regles.verifier_division(1000.0, [600.0, 400.5])


def test_division_exacte_acceptee():
    assert regles.verifier_division(1000.0, [500.0, 500.0]) == 0.0


# --- A4.7 bilan matière sur 3 cas calculés à la main ------------------------------------------------
def test_bilan_cas_1_anacarde_normal():
    # 1000 kg entrés, 960 kg sortis : écart = 40/1000 = 0,04 ; |0,04 − 0,05| = 0,01 ≤ 0,05 → normal
    e = ecart_bilan([1000], [960])
    assert e == pytest.approx(0.04)
    assert not est_anomalie_bilan(e, 0.05, 0.05)


def test_bilan_cas_2_ananas_perte_excessive():
    # 2000 kg entrés, 1500 kg sortis : écart = 0,25 ; |0,25 − 0,10| = 0,15 > 0,07 → anomalie
    e = ecart_bilan([1200, 800], [1500])
    assert e == pytest.approx(0.25)
    assert est_anomalie_bilan(e, 0.10, 0.07)


def test_bilan_cas_3_soja_sorties_superieures():
    # 500 kg entrés, 560 kg sortis : écart = −60/500 = −0,12 ; |−0,12 − 0,03| = 0,15 > 0,04 → anomalie
    e = ecart_bilan([500], [300, 260])
    assert e == pytest.approx(-0.12)
    assert est_anomalie_bilan(e, 0.03, 0.04)


# --- A4.8 péremption ------------------------------------------------------------------------------
def test_date_peremption_ananas_14_jours():
    assert regles.date_peremption(date(2026, 12, 1), 14) == date(2026, 12, 15)


@pytest.mark.parametrize(
    ("aujourd_hui", "attendu"),
    [
        (date(2026, 12, 7), False),  # J-8
        (date(2026, 12, 8), True),  # J-7
        (date(2026, 12, 15), True),  # jour de péremption
        (date(2026, 12, 16), False),  # déjà périmé : autre traitement
    ],
)
def test_alerte_peremption_j_moins_7(aujourd_hui, attendu):
    assert regles.alerte_peremption(date(2026, 12, 15), aujourd_hui) is attendu


# --- A3.9 rappel pesticide ------------------------------------------------------------------------
def test_rappel_pesticide_a_j_moins_1():
    # Traitement le 01/12 avec un délai avant récolte de 21 j : récolte autorisée le 22/12, rappel le 21/12
    assert regles.date_recolte_autorisee(date(2026, 12, 1), 21) == date(2026, 12, 22)
    assert regles.date_rappel_pesticide(date(2026, 12, 1), 21) == date(2026, 12, 21)
    assert regles.rappel_du_jour(date(2026, 12, 1), 21, date(2026, 12, 21))
    assert not regles.rappel_du_jour(date(2026, 12, 1), 21, date(2026, 12, 20))


# --- A5.1 ordre des étapes ------------------------------------------------------------------------
ETAPES = ["recolte", "collecte", "sechage", "stockage", "transport", "export"]


def test_ordre_etapes_avance_et_repetition_acceptees():
    regles.verifier_ordre_etape(ETAPES, None, "recolte")
    regles.verifier_ordre_etape(ETAPES, "collecte", "stockage")
    regles.verifier_ordre_etape(ETAPES, "stockage", "stockage")


def test_ordre_etapes_retour_arriere_refuse():
    with pytest.raises(ValueError, match="ne peut pas suivre"):
        regles.verifier_ordre_etape(ETAPES, "transport", "sechage")


def test_etape_inconnue_de_la_filiere_refusee():
    with pytest.raises(ValueError, match="n'existe pas"):
        regles.verifier_ordre_etape(["recolte", "transport"], "recolte", "sechage")


# --- A5.7 délais ------------------------------------------------------------------------------------
def test_depassement_delai():
    t0 = datetime(2026, 12, 1, 8, tzinfo=UTC)
    assert regles.duree_heures(t0, t0 + timedelta(hours=30)) == 30
    assert regles.depassement_delai(t0, t0 + timedelta(hours=49), 48)
    assert not regles.depassement_delai(t0, t0 + timedelta(hours=48), 48)
    assert not regles.depassement_delai(t0, t0 + timedelta(days=30), None)


# --- SPEC §5.7 chaîne du froid ---------------------------------------------------------------------
def test_rupture_froid_plus_de_30_min_au_dessus_de_12():
    t0 = datetime(2026, 12, 1, 8, tzinfo=UTC)
    mesures = [
        (t0, 8.0),
        (t0 + timedelta(minutes=10), 13.0),  # début du dépassement
        (t0 + timedelta(minutes=25), 14.0),
        (t0 + timedelta(minutes=45), 11.0),  # retour sous le seuil : 35 min > 30 → rupture
        (t0 + timedelta(minutes=60), 13.0),  # nouveau dépassement
        (t0 + timedelta(minutes=80), 10.0),  # 20 min seulement → pas de rupture
    ]
    assert regles.periodes_rupture_froid(mesures, 12, 30) == [
        (t0 + timedelta(minutes=10), t0 + timedelta(minutes=45))
    ]


def test_rupture_froid_en_cours_en_fin_de_serie():
    t0 = datetime(2026, 12, 1, 8, tzinfo=UTC)
    mesures = [(t0 + timedelta(minutes=m), 15.0) for m in (0, 20, 40)]
    assert regles.periodes_rupture_froid(mesures, 12, 30) == [(t0, t0 + timedelta(minutes=40))]


def test_exactement_12_degres_n_est_pas_une_rupture():
    t0 = datetime(2026, 12, 1, 8, tzinfo=UTC)
    mesures = [(t0 + timedelta(minutes=m), 12.0) for m in range(0, 120, 10)]
    assert regles.periodes_rupture_froid(mesures, 12, 30) == []


# --- A3.5 pratiques durables → s_env ----------------------------------------------------------------
def test_s_env_pratiques():
    assert regles.s_env_pratiques([]) == 0.0
    assert regles.s_env_pratiques(["compost"]) == pytest.approx(1 / 3)
    assert regles.s_env_pratiques(["compost", "compost", "inconnue"]) == pytest.approx(1 / 3)
    assert regles.s_env_pratiques(["compost", "rotation", "paillage", "agroforesterie"]) == 1.0
    # 2 pratiques (0,6667) et 2 traitements chimiques (−0,2) = 0,4667
    assert regles.s_env_pratiques(["compost", "rotation"], pesticides_chimiques=2) == pytest.approx(
        0.46667, 1e-4
    )
    assert regles.s_env_pratiques([], pesticides_chimiques=5) == 0.0
