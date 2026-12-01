"""Tests unitaires P4 : carbone (facteurs et calculs à la main), expiration, machine à états, contrefaçon,
part du producteur, sélection d'un rappel, laboratoire, agroforesterie, référentiel."""

import uuid
from datetime import date

import pytest

from app.conformite import etats, labo, referentiel
from app.conformite.carbone import quantite_kg
from app.conformite.environnement import classe_agroforesterie
from app.conformite.regles import (
    date_expiration,
    motif_scan_suspect,
    part_producteur,
    selection_rappel,
    statut_expiration,
)
from app.formules import carbone


class TestCarbone:
    def test_facteurs_recalcules_a_la_main(self):
        # N2O : 0,01 × 44/28 × 273 = 4,29 kg CO2e/kg N ; urée : 0,20 × 44/12 = 0,7333 kg CO2/kg
        assert carbone.FACTEURS["azote_champ"]["valeur"] == pytest.approx(4.29, abs=1e-9)
        assert carbone.FACTEURS["uree_co2"]["valeur"] == pytest.approx(0.733333, abs=1e-6)
        # Lal (2004) : 6,3 / 5,1 / 3,9 kg C par kg m.a. × 44/12
        assert carbone.FACTEURS["herbicide"]["valeur"] == pytest.approx(23.1, abs=1e-9)
        assert carbone.FACTEURS["insecticide"]["valeur"] == pytest.approx(18.7, abs=1e-9)
        assert carbone.FACTEURS["fongicide"]["valeur"] == pytest.approx(14.3, abs=1e-9)
        # Gazole : 74 100 kg CO2/TJ × 36 MJ/L = 2,6676 kg CO2/L
        assert carbone.FACTEURS["diesel"]["valeur"] == pytest.approx(2.6676, abs=1e-9)
        for f in carbone.FACTEURS.values():
            assert f["source"] and f["unite"]

    def test_engrais(self):
        # Urée 50 kg : 23 kg N × 4,29 = 98,67 + 50 × 0,7333 = 36,667 → 135,337
        e, info = carbone.e_engrais("Urée 46 %", 50)
        assert info["kg_n"] == pytest.approx(23.0)
        assert e == pytest.approx(98.67 + 36.666667, abs=1e-5)
        # NPK 15-15-15, 100 kg : 15 kg N × 4,29 = 64,35 (pas de CO2 d'urée)
        assert carbone.e_engrais("NPK 15-15-15", 100)[0] == pytest.approx(64.35)
        # Engrais non reconnu : teneur par défaut 15 %
        assert carbone.e_engrais("Engrais coton", 10)[0] == pytest.approx(1.5 * 4.29)
        assert carbone.e_engrais("Compost de ferme", 1000)[0] == 0.0

    def test_pesticides(self):
        assert carbone.e_pesticide("Lambda-cyhalothrine", 2)[0] == pytest.approx(37.4)
        assert carbone.e_pesticide("Glyphosate 360", 1) == (pytest.approx(23.1), {"type": "herbicide"})
        assert carbone.e_pesticide("Mancozèbe 80", 1)[1]["type"] == "fongicide"

    def test_transport_et_lot(self):
        # Savalou → Cotonou ≈ 200 km, 2,4 t, camion 0,107 : 200 × 2,4 × 0,107 = 51,36 kg CO2e
        e_t = carbone.e_transport(200, 2.4, carbone.FACTEURS["camion"]["valeur"])
        assert e_t == pytest.approx(51.36)
        # Transformation : 10 L de gazole + 100 kWh → 26,676 + 55 = 81,676
        e_f = carbone.e_somme(
            [(10, carbone.FACTEURS["diesel"]["valeur"]), (100, carbone.FACTEURS["electricite"]["valeur"])]
        )
        assert e_f == pytest.approx(81.676)
        assert carbone.e_lot(135.337, e_t, e_f) == pytest.approx(268.373)

    def test_unites_des_intrants(self):
        assert quantite_kg(0.5, "L/ha", 3) == pytest.approx(1.5)
        assert quantite_kg(150, "kg/ha", 2.5) == pytest.approx(375)
        assert quantite_kg(500, "g", 10) == pytest.approx(0.5)
        assert quantite_kg(2, "kg", 10) == 2
        assert quantite_kg(3, "sachets", 1) is None


class TestExpiration:
    def test_statuts(self):
        auj = date(2026, 12, 1)
        assert statut_expiration(None, auj) == "valide"
        assert statut_expiration(date(2027, 1, 1), auj) == "valide"  # J-31
        assert statut_expiration(date(2026, 12, 31), auj) == "a_renouveler"  # J-30 : rappel
        assert statut_expiration(auj, auj) == "a_renouveler"  # valable jusqu'au soir
        assert statut_expiration(date(2026, 11, 30), auj) == "expiree"

    def test_date_expiration(self):
        assert date_expiration(date(2026, 3, 15), 12) == date(2027, 3, 14)
        assert date_expiration(date(2026, 1, 31), 1) == date(2026, 2, 28)
        assert date_expiration(date(2024, 1, 31), 1) == date(2024, 2, 29)  # année bissextile
        assert date_expiration(date(2026, 12, 31), 2) == date(2027, 2, 28)
        assert date_expiration(date(2025, 6, 1), 36) == date(2028, 5, 31)


class TestMachineAEtats:
    def test_parcours_complet(self):
        s = "demandee"
        for action, attendu in (
            ("inspecter", "inspection"),
            ("valider", "validee"),
            ("emettre", "emise"),
            ("suspendre", "suspendue"),
            ("retablir", "emise"),
            ("expirer", "expiree"),
        ):
            s = etats.transition(s, action)
            assert s == attendu

    @pytest.mark.parametrize(
        ("statut", "action"),
        [
            ("demandee", "emettre"),
            ("demandee", "valider"),
            ("inspection", "emettre"),
            ("validee", "inspecter"),
            ("expiree", "retablir"),
            ("refusee", "inspecter"),
            ("emise", "valider"),
        ],
    )
    def test_transitions_illegales(self, statut, action):
        with pytest.raises(etats.TransitionIllegale):
            etats.transition(statut, action)

    def test_actions_possibles(self):
        assert etats.actions_possibles("demandee") == ["inspecter"]
        assert etats.actions_possibles("inspection") == ["valider", "refuser"]
        assert etats.actions_possibles("emise") == ["suspendre"]  # l'expiration est automatique
        assert etats.actions_possibles("refusee") == []
        assert etats.transition("inspection", "refuser") == "refusee"


class TestContrefacon:
    def regle(self, **k):
        base = {"statut_lot": "exporte", "scans_derniere_heure": 1, "maximum_heure": 50, "pays": None}
        return motif_scan_suspect(**{**base, **k})

    def test_motifs(self):
        assert self.regle() is None
        assert self.regle(statut_lot="rappele") == "lot rappelé scanné"
        assert "plus de 50 scans" in self.regle(scans_derniere_heure=51)
        assert self.regle(scans_derniere_heure=50) is None  # borne incluse
        # Lot non exporté : seul un scan au Bénin est cohérent
        assert self.regle(statut_lot="stocke", pays="BJ") is None
        assert "FR" in self.regle(statut_lot="stocke", pays="fr")
        # Lot exporté vers les Pays-Bas : Bénin et Pays-Bas cohérents, États-Unis suspect
        assert self.regle(pays="NL", pays_destination="NL") is None
        assert self.regle(pays="BJ", pays_destination="NL") is None
        assert "US" in self.regle(pays="US", pays_destination="nl")
        # Destination inconnue : pas de conclusion
        assert self.regle(pays="US") is None


def test_part_producteur():
    assert part_producteur(400, 750) == pytest.approx(0.533333, abs=1e-6)
    assert part_producteur(None, 750) is None
    assert part_producteur(400, None) is None
    assert part_producteur(400, 0) is None
    with pytest.raises(ValueError):
        part_producteur(-1, 750)


def test_selection_rappel_a_la_main():
    """P0 → P1 → A (départ) → C1 → C2 ; P1 → S (frère) ; X partage la parcelle de P0 → Y ; Z sans lien."""
    n = {k: uuid.uuid4() for k in ("P0", "P1", "A", "C1", "C2", "S", "X", "Y", "Z")}
    liens = [
        (n["P0"], n["P1"]),
        (n["P1"], n["A"]),
        (n["A"], n["C1"]),
        (n["C1"], n["C2"]),
        (n["P1"], n["S"]),
        (n["X"], n["Y"]),
    ]
    parcelle_1, parcelle_2 = uuid.uuid4(), uuid.uuid4()
    parcelles = {n["P0"]: {parcelle_1}, n["X"]: {parcelle_1}, n["Z"]: {parcelle_2}}
    candidats = {parcelle_1: {n["P0"], n["X"]}, parcelle_2: {n["Z"]}}
    r = selection_rappel(n["A"], liens, parcelles, candidats)
    attendu = {
        "A": "lot_origine",
        "P1": "ascendant",
        "P0": "ascendant",
        "X": "meme_parcelle",
        "C1": "descendant",
        "C2": "descendant",
        "S": "descendant",
        "Y": "descendant",
    }
    assert {k: r[n[k]] for k in attendu} == attendu
    assert n["Z"] not in r
    # Lot isolé : lui seul
    assert selection_rappel(n["Z"], [], {}, {}) == {n["Z"]: "lot_origine"}


class TestLabo:
    def test_limites_et_conformite(self):
        assert referentiel.limite_labo("aflatoxines", "anacarde")[:2] == (4.0, "µg/kg")
        assert referentiel.limite_labo("residus_pesticides", "soja")[0] == 0.01
        assert referentiel.limite_labo("humidite", "anacarde")[0] == 10.0
        assert referentiel.limite_labo("humidite", "karite")[0] == 8.0
        assert referentiel.est_conforme(4.0, 4.0)  # borne incluse
        assert not referentiel.est_conforme(4.01, 4.0)

    def test_gravite_et_simulation(self):
        assert labo.gravite_depassement(8.0, 4.0) == "majeure"
        assert labo.gravite_depassement(8.1, 4.0) == "critique"
        ok = labo.resultat_simule("TB-ACJ-2026-AAAAAA", "aflatoxines", "anacarde", False)
        ko = labo.resultat_simule("TB-ACJ-2026-AAAAAA", "aflatoxines", "anacarde", True)
        assert 0.4 <= ok <= 3.2 and 4.8 <= ko <= 7.2  # 10-80 % ou 1,2-1,8 × la limite de 4
        assert ok == labo.resultat_simule("TB-ACJ-2026-AAAAAA", "aflatoxines", "anacarde", False)


def test_agroforesterie():
    assert classe_agroforesterie("anacarde", None) == "non_renseigne"
    assert classe_agroforesterie("anacarde", 100) == "verger"
    assert classe_agroforesterie("anacarde", 200) == "verger_trop_dense"
    assert classe_agroforesterie("anacarde", 40) == "verger_clairseme"
    assert classe_agroforesterie("karite", 30) == "parc_agroforestier"
    assert classe_agroforesterie("karite", 3) == "parc_degrade"
    assert classe_agroforesterie("soja", 12) == "association_agroforestiere"
    assert classe_agroforesterie("ananas", 2) == "culture_sans_arbres"


class TestReferentiel:
    def test_sept_normes_et_exigences_connues(self):
        assert set(referentiel.STANDARDS) == {
            "bio",
            "fairtrade",
            "globalgap",
            "haccp",
            "iso22000",
            "eudr",
            "ue_sanitaire",
        }
        for s in referentiel.STANDARDS.values():
            for par_marche in s["exigences"].values():
                for regle in par_marche.values():
                    assert set(regle["exigences"]) <= set(referentiel.EXIGENCES)

    def test_eudr_concerne_le_soja_seulement(self):
        codes = lambda f, m: {c: r["obligatoire"] for c, r in referentiel.standards_applicables(f, m)}  # noqa: E731
        assert codes("soja", "UE")["eudr"] is True
        assert "eudr" not in codes("anacarde", "UE")
        assert codes("anacarde", "UE")["ue_sanitaire"] is True
        assert codes("anacarde", "USA")["haccp"] is True and "ue_sanitaire" not in codes("anacarde", "USA")
        assert "globalgap" in codes("ananas", "UE") and "globalgap" not in codes("soja", "UE")
        # Aflatoxines exigées pour l'anacarde et le soja, chaîne du froid pour l'ananas
        ue = dict(referentiel.standards_applicables("ananas", "UE"))["ue_sanitaire"]["exigences"]
        assert "chaine_du_froid" in ue and "analyse_aflatoxines" not in ue
