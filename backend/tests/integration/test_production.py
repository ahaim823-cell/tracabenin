"""§3 Collecte de production : A3.1 à A3.5, A3.9."""

from datetime import date, timedelta

import pytest

from tests.integration.aides_p1 import API, acteur, parcelle


@pytest.fixture
def prod(client, admin):
    h, org = acteur(client, admin, "+22997000401", "producteur", "Cultivateur")
    return h, parcelle(client, h)


def _activite(client, h, pid, **corps):
    return client.post(f"{API}/parcelles/{pid}/activites", headers=h, json=corps)


def test_calendrier_chronologique_et_activites_planifiees(client, prod):
    h, p = prod
    demain = (date.today() + timedelta(days=10)).isoformat()
    for jour, type_ in (("2026-06-10", "entretien"), ("2026-05-01", "semis"), (demain, "entretien")):
        assert _activite(client, h, p["id"], type=type_, date=jour).status_code == 201
    liste = client.get(f"{API}/parcelles/{p['id']}/activites", headers=h).json()
    assert [a["date"] for a in liste] == ["2026-05-01", "2026-06-10", demain]
    assert [a["a_venir"] for a in liste] == [False, False, True]
    assert len(client.get(f"{API}/parcelles/{p['id']}/activites?type=semis", headers=h).json()) == 1


def test_journal_des_intrants(client, prod):
    h, p = prod
    r = _activite(
        client,
        h,
        p["id"],
        type="traitement",
        date="2026-09-01",
        intrants=[
            {
                "nom": "Cyperméthrine",
                "categorie": "pesticide",
                "dose": 1.5,
                "unite": "L/ha",
                "fournisseur": "AgroPlus",
                "delai_avant_recolte_j": 21,
            },
            {"nom": "NPK 15-15-15", "categorie": "engrais", "dose": 100, "unite": "kg/ha"},
        ],
    )
    assert r.status_code == 201, r.text
    intrants = client.get(f"{API}/parcelles/{p['id']}/intrants", headers=h).json()
    assert {(i["nom"], i["dose"], i["date"], i["fournisseur"]) for i in intrants} == {
        ("Cyperméthrine", 1.5, "2026-09-01", "AgroPlus"),
        ("NPK 15-15-15", 100.0, "2026-09-01", None),
    }
    pesticide = next(i for i in intrants if i["categorie"] == "pesticide")
    assert pesticide["date_recolte_autorisee"] == "2026-09-22"
    # Un traitement sans produit est refusé
    assert (
        _activite(client, h, p["id"], type="traitement", date="2026-09-02").json()["code"] == "intrant_requis"
    )


def test_irrigation_et_volume_d_eau(client, prod):
    h, p = prod
    r = _activite(
        client,
        h,
        p["id"],
        type="irrigation",
        date="2026-03-01",
        details={"volume_m3": 12.5, "methode": "goutte-à-goutte"},
    )
    assert r.status_code == 201 and r.json()["details"]["volume_m3"] == 12.5
    r = _activite(client, h, p["id"], type="irrigation", date="2026-03-02", details={})
    assert r.status_code == 422 and r.json()["code"] == "volume_requis"


def test_recolte_et_rendement_estime(client, prod):
    h, p = prod
    r = client.post(
        f"{API}/parcelles/{p['id']}/recoltes", headers=h, json={"date": "2026-04-15", "quantite_kg": 610}
    )
    assert r.status_code == 201
    # 610 kg / 1000 / superficie (ha)
    assert r.json()["rendement_estime"] == pytest.approx(0.610 / p["superficie_ha"], rel=1e-3)
    assert r.json()["avertissements"] == []
    assert len(client.get(f"{API}/parcelles/{p['id']}/recoltes", headers=h).json()) == 1
    # La récolte apparaît aussi dans le calendrier cultural
    assert [a["type"] for a in client.get(f"{API}/parcelles/{p['id']}/activites", headers=h).json()] == [
        "recolte"
    ]
    assert (
        client.post(
            f"{API}/parcelles/{p['id']}/recoltes", headers=h, json={"date": "2026-04-15", "quantite_kg": 0}
        ).status_code
        == 422
    )


def test_pratiques_durables(client, prod):
    h, p = prod
    for pratique in ("compost", "agroforesterie"):
        r = _activite(
            client, h, p["id"], type="pratique_durable", date="2026-02-01", details={"pratique": pratique}
        )
        assert r.status_code == 201
    r = _activite(
        client, h, p["id"], type="pratique_durable", date="2026-02-01", details={"pratique": "brûlis"}
    )
    assert r.status_code == 422 and "compost" in r.json()["details"]["valeurs"]
    pratiques = [
        a["details"]["pratique"]
        for a in client.get(f"{API}/parcelles/{p['id']}/activites?type=pratique_durable", headers=h).json()
    ]
    from app.services.regles import s_env_pratiques

    assert s_env_pratiques(pratiques) == pytest.approx(2 / 3)


def test_recolte_avant_fin_du_delai_pesticide_signalee(client, prod):
    h, p = prod
    _activite(
        client,
        h,
        p["id"],
        type="traitement",
        date="2026-10-01",
        intrants=[
            {
                "nom": "Lambda-cyhalothrine",
                "categorie": "pesticide",
                "dose": 0.5,
                "unite": "L/ha",
                "delai_avant_recolte_j": 14,
            }
        ],
    )
    r = client.post(
        f"{API}/parcelles/{p['id']}/recoltes", headers=h, json={"date": "2026-10-10", "quantite_kg": 100}
    )
    assert r.status_code == 201
    assert "avant la fin du délai" in r.json()["avertissements"][0]
    alertes = client.get(f"{API}/alertes?type=recolte_avant_delai", headers=h).json()
    assert len(alertes) == 1 and alertes[0]["gravite"] == "haute"


def test_rappel_pesticide_genere_a_j_moins_1(client, prod):
    h, p = prod
    _activite(
        client,
        h,
        p["id"],
        type="traitement",
        date="2026-12-01",
        intrants=[
            {
                "nom": "Deltaméthrine",
                "categorie": "pesticide",
                "dose": 1,
                "unite": "L/ha",
                "delai_avant_recolte_j": 21,
            }
        ],
    )
    assert client.post(f"{API}/rappels/verifier?jour=2026-12-20", headers=h).json()["crees"] == 0
    assert client.post(f"{API}/rappels/verifier?jour=2026-12-21", headers=h).json()["crees"] == 1
    # Pas de doublon si la tâche repasse le même jour
    assert client.post(f"{API}/rappels/verifier?jour=2026-12-21", headers=h).json()["crees"] == 0
    alerte = client.get(f"{API}/alertes?type=rappel_pesticide", headers=h).json()[0]
    assert alerte["details"]["date_recolte_autorisee"] == "2026-12-22"
    cal = client.get(f"{API}/calendrier?depuis=2026-11-01&jusqu_a=2027-01-31", headers=h).json()
    assert [(c["type"], c["date"]) for c in cal] == [
        ("traitement", "2026-12-01"),
        ("recolte_autorisee", "2026-12-22"),
    ]


def test_saisie_interdite_sur_la_parcelle_d_un_autre(client, admin, prod):
    _, p = prod
    autre, _ = acteur(client, admin, "+22997000402", "producteur", "Autre")
    assert _activite(client, autre, p["id"], type="semis", date="2026-05-01").status_code == 403
    assert (
        client.post(
            f"{API}/parcelles/{p['id']}/recoltes",
            headers=autre,
            json={"date": "2026-05-01", "quantite_kg": 5},
        ).status_code
        == 403
    )
    assert client.get(f"{API}/parcelles/{p['id']}/intrants", headers=autre).status_code == 403
