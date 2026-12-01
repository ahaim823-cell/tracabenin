"""Tests unitaires P5 : enchères, mise en relation, échéancier, imputation, assurance, valeur captée, séquestre.
Valeurs calculées à la main (détail en commentaire)."""

from datetime import UTC, date, datetime, timedelta

import pytest

from app.economie import paiements
from app.economie.finance import pluie_cumulee
from app.economie.regles import (
    OffreSimple,
    declenchement_assurance,
    echeancier,
    fcfa_en_wei,
    gagnant_enchere,
    imputer,
    mensualite,
    montant_max_sur_contrat,
    offre_acceptable,
    score_correspondance,
    valeur_captee,
)
from app.ia import meteo

T0 = datetime(2026, 12, 1, 10, tzinfo=UTC)


class TestEnchere:
    def test_meilleure_offre_puis_la_plus_ancienne(self):
        offres = [
            OffreSimple("A", 300, T0),
            OffreSimple("B", 320, T0 + timedelta(minutes=5)),
            OffreSimple("C", 320, T0 + timedelta(minutes=1)),
        ]
        assert gagnant_enchere(offres, None).auteur == "C"  # égalité à 320 : la plus ancienne gagne
        assert gagnant_enchere(offres, 320).auteur == "C"  # réserve atteinte (borne incluse)
        assert gagnant_enchere(offres, 330) is None  # réserve non atteinte
        assert gagnant_enchere([], 100) is None

    def test_pas_minimal(self):
        assert offre_acceptable(300, None, 300) and not offre_acceptable(299, None, 300)
        assert offre_acceptable(325, 320, 300, pas=5) and not offre_acceptable(324, 320, 300, pas=5)


def test_score_de_correspondance_a_la_main():
    offre = {
        "filiere": "anacarde",
        "quantite_kg": 2000,
        "prix_fcfa_kg": 420,
        "grade": "A",
        "certifications": ["fairtrade"],
        "departement": "Collines",
    }
    demande = {
        "filiere": "anacarde",
        "quantite_kg": 1000,
        "prix_fcfa_kg": 400,
        "grade_min": "B",
        "certifications": ["fairtrade", "bio"],
        "departement": "Collines",
    }
    # quantité 1 ; prix 1 − (20/400) × 5 = 0,75 ; grade A ≥ B : 1 ; certifications 1/2 ; région 1 → 4,25 / 5 = 0,85
    score, c = score_correspondance(offre, demande)
    assert c == {"quantite": 1.0, "prix": 0.75, "grade": 1.0, "certifications": 0.5, "region": 1.0}
    assert score == pytest.approx(0.85)
    # Grade C insuffisant, prix 30 % trop cher (score prix 0), autre département (0,5), moitié de la quantité
    s2, c2 = score_correspondance(
        {**offre, "grade": "C", "prix_fcfa_kg": 520, "departement": "Borgou", "quantite_kg": 500}, demande
    )
    assert c2 == {"quantite": 0.5, "prix": 0.0, "grade": 0.0, "certifications": 0.5, "region": 0.5}
    assert s2 == pytest.approx(0.3)
    assert score_correspondance({**offre, "filiere": "soja"}, demande)[0] == 0.0


class TestCredit:
    def test_mensualite(self):
        # 1 200 000 FCFA, 12 %/an, 12 mois : r = 0,01 ; M = 12 000 / (1 − 1,01^−12) = 106 618,55
        assert mensualite(1_200_000, 0.12, 12) == pytest.approx(106_618.55, abs=0.01)
        assert mensualite(600_000, 0, 6) == 100_000
        with pytest.raises(ValueError):
            mensualite(0, 0.1, 12)

    def test_echeancier(self):
        lignes = echeancier(1_200_000, 0.12, 12, date(2026, 1, 31))
        assert len(lignes) == 12
        # 1re échéance : intérêts 1 % de 1 200 000 = 12 000 ; capital 106 618,55 − 12 000 → 94 619
        assert (lignes[0]["interets"], lignes[0]["capital"], lignes[0]["montant"]) == (
            12_000,
            94_619,
            106_619,
        )
        assert sum(x["capital"] for x in lignes) == 1_200_000  # la dernière échéance solde le capital
        assert sum(x["interets"] for x in lignes) == pytest.approx(79_423, abs=12)  # 12 × M − P = 79 422,6
        # Dates : fin de mois conservée au mieux (31/01 → 28/02 → 31/03…)
        assert [x["date"] for x in lignes[:3]] == [date(2026, 2, 28), date(2026, 3, 31), date(2026, 4, 30)]
        assert [x["montant"] for x in echeancier(600_000, 0, 6, date(2026, 1, 1))] == [100_000] * 6

    def test_imputation_de_la_plus_ancienne_a_la_plus_recente(self):
        e = [{"numero": n, "montant": 100, "paye": 0} for n in (3, 1, 2)]
        r, reste = imputer(e, 250)
        assert [(x["numero"], x["paye"], x["payee"]) for x in r] == [
            (1, 100, True),
            (2, 100, True),
            (3, 50, False),
        ]
        assert reste == 0
        r, reste = imputer(r, 100)
        assert r[2]["paye"] == 100 and r[2]["payee"] and reste == 50
        with pytest.raises(ValueError):
            imputer(e, 0)

    def test_plafond_sur_contrat(self):
        assert montant_max_sur_contrat(1_000_000) == 700_000


class TestAssurance:
    def test_declenchement(self):
        assert declenchement_assurance(29.9, 30) is True
        assert declenchement_assurance(30, 30) is False  # strictement sous le seuil

    def test_pluie_cumulee_somme_les_jours_simules(self):
        jours = [date(2026, 7, 1) + timedelta(days=k) for k in range(3)]
        attendu = round(sum(meteo.jour("Savalou", d)["pluie_mm"] for d in jours), 1)
        assert pluie_cumulee("Savalou", jours[0], jours[-1]) == attendu


def test_valeur_captee_a_la_main():
    # sans = 1000 × 400 × 0,75 = 300 000 ; prix avec = 400 × 1,13 × 0,90 = 406,8 ; avec = 1000 × (406,8 − 5) = 401 800
    r = valeur_captee(1000, 400, 0.08, 0.05, 0.25, 0.10, 5)
    assert r == {
        "revenu_sans": 300_000,
        "revenu_avec": 401_800,
        "gain": 101_800,
        "gain_pct": 33.9,
        "prix_effectif_sans": 300.0,
        "prix_effectif_avec": 401.8,
    }


def test_sequestre_et_signature_du_webhook():
    assert fcfa_en_wei(1500) == 1_500_000_000_000  # 1 FCFA = 1 gwei sur le réseau de test
    corps = b'{"reference":"PAY-MTN-1","statut":"succes"}'
    s = paiements.signature(corps, "secret")
    # HMAC-SHA256 recalculé indépendamment avec la bibliothèque standard
    import hashlib
    import hmac

    assert s == hmac.new(b"secret", corps, hashlib.sha256).hexdigest()
    assert paiements.signature(corps, "autre") != s
