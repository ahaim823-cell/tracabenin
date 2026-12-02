"""Détection des fraudes injectées dans le seed (A7.c1-c5) : rappel ≥ 90 %, faux positifs rapportés."""

import pytest
from sqlalchemy import func, select

from app.db import FabriqueSession
from app.ia.anomalies import analyser
from app.ia.evaluation import evaluer
from app.modeles import Alerte, Anomalie, Parametre, Score
from app.scripts.seed import seeder
from tests.integration.conftest import connecter

API = "/api/v1"


@pytest.fixture
def seed_avec_fraudes():
    with FabriqueSession() as s:
        resultat = seeder(s, nb_producteurs=40)
        s.commit()
    return resultat


def test_toutes_les_fraudes_injectees_sont_detectees(seed_avec_fraudes):
    assert seed_avec_fraudes["fraudes_injectees"] == 34
    with FabriqueSession() as s:
        resume = analyser(s)
        rapport = evaluer(s)
        s.commit()
    assert rapport["fraudes_injectees"] == 34
    # Critère A7.c1-c4 : rappel ≥ 90 % globalement et pour chaque type de fraude
    assert rapport["rappel"] >= 0.9, rapport["manquees"]
    for type_, v in rapport["par_type"].items():
        assert v["rappel"] >= 0.9, (type_, v)
    assert set(rapport["par_type"]) == {
        "rendement",
        "bilan_matiere",
        "itineraire",
        "doublon_producteur",
        "doublon_lot",
    }
    # Les faux positifs sont comptés et rapportés (aucun attendu sur ces données)
    assert rapport["faux_positifs"] == len(rapport["detail_faux_positifs"])
    assert rapport["faux_positifs"] == 0, rapport["detail_faux_positifs"]
    assert resume["total"] >= 34


def test_analyse_rejouable_et_statut_conserve(seed_avec_fraudes):
    with FabriqueSession() as s:
        analyser(s)
        s.commit()
        a = s.scalar(select(Anomalie).where(Anomalie.type == "rendement").limit(1))
        a.statut = "rejetee"
        s.commit()
        n = s.scalar(select(func.count()).select_from(Anomalie))
        analyser(s)
        s.commit()
        assert s.scalar(select(func.count()).select_from(Anomalie)) == n
        s.refresh(a)
        assert a.statut == "rejetee"


def test_scores_de_risque_dans_0_1(seed_avec_fraudes):
    with FabriqueSession() as s:
        analyser(s)
        s.commit()
        scores = s.scalars(select(Score).where(Score.type == "risque")).all()
        assert scores
        assert all(0.0 <= x.valeur <= 1.0 for x in scores)
        # Un lot à bilan négatif a un risque d'au moins 0,6 et l'indice Isolation Forest est fourni
        a = s.scalar(select(Anomalie).where(Anomalie.type == "bilan_matiere").limit(1))
        risque_lot = s.scalar(select(Score).where(Score.objet_id == str(a.lot_id), Score.type == "risque"))
        assert risque_lot.valeur >= 0.6
        assert 0.0 <= risque_lot.details["indice_isolation_forest"] <= 1.0


def test_api_anomalies_reservee_et_traitement(client, seed_avec_fraudes):
    producteur = connecter(client, "+22997000001")
    assert client.post(f"{API}/ia/anomalies/analyser", headers=producteur).status_code == 403
    auditeur = connecter(client, "+22997000009")
    r = client.post(f"{API}/ia/anomalies/analyser", headers=auditeur)
    assert r.status_code == 200, r.text
    assert r.json()["evaluation"]["rappel"] >= 0.9, r.json()["evaluation"]["manquees"]
    liste = client.get(f"{API}/ia/anomalies?type=doublon_producteur", headers=auditeur).json()
    assert len(liste["anomalies"]) == 5
    assert all(x["type"] == "doublon_producteur" for x in liste["anomalies"])
    # Confirmation par un auditeur : statut mis à jour et journalisé
    ident = liste["anomalies"][0]["id"]
    r = client.post(f"{API}/ia/anomalies/{ident}/statut", headers=auditeur, json={"statut": "confirmee"})
    assert r.status_code == 200 and r.json()["statut"] == "confirmee"
    # Le score de risque d'un lot est consultable avec ses anomalies
    lot = client.get(f"{API}/ia/anomalies?type=bilan_matiere", headers=auditeur).json()["anomalies"][0][
        "lot_id"
    ]
    risque = client.get(f"{API}/ia/scores/risque/{lot}", headers=auditeur).json()
    assert 0.6 <= risque["valeur"] <= 1 and risque["anomalies"]


def test_seed_sans_fraude_ne_produit_aucune_anomalie_de_fraude(client):
    with FabriqueSession() as s:
        seeder(s, nb_producteurs=40, fraudes=False)
        s.commit()
        resume = analyser(s)
        s.commit()
        assert s.get(Parametre, "verite_terrain") is None
        assert resume["total"] == 0, resume
        assert s.scalar(select(func.count()).select_from(Alerte)) == 0
