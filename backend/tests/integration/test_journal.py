"""Intégration : journal d'activité append-only (A16.3) et page des modules simulés (A16.8)."""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.db import moteur
from tests.integration.conftest import connecter, inscrire


def test_les_actions_sont_journalisees(client, admin):
    inscrire(client, "+22997000001", "producteur")
    entetes = connecter(client, "+22997000001")
    client.post("/api/v1/auth/logout", headers=entetes)
    actions = [e["action"] for e in client.get("/api/v1/admin/journal", headers=admin).json()]
    for attendu in ("inscription", "connexion", "deconnexion"):
        assert attendu in actions


def test_mon_journal_ne_montre_que_moi(client, admin):
    inscrire(client, "+22997000001", "producteur")
    entetes = connecter(client, "+22997000001")
    moi = client.get("/api/v1/moi", headers=entetes).json()
    mes = client.get("/api/v1/moi/journal", headers=entetes).json()
    assert mes and all(e["utilisateur_id"] == moi["id"] for e in mes)


@pytest.mark.parametrize(
    "requete",
    [
        "UPDATE journal_activite SET action = 'falsifie'",
        "DELETE FROM journal_activite",
        "TRUNCATE journal_activite",
    ],
)
def test_journal_non_modifiable(client, requete):
    inscrire(client, "+22997000001", "producteur")
    with pytest.raises(DBAPIError, match="append-only"), moteur.begin() as c:
        c.execute(text(requete))


def test_page_modules_simules(client, admin):
    modules = client.get("/api/v1/admin/simulations", headers=admin).json()
    assert {m["statut"] for m in modules} <= {"SIMULÉ", "DÉMO"}
    sms = next(m for m in modules if m["module"].startswith("SMS"))
    assert sms["disponible"] is True and sms["statut"] == "SIMULÉ"
