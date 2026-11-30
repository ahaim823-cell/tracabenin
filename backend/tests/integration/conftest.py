"""Fixtures d'intégration : base PostgreSQL + PostGIS réelle, client HTTP, utilisateurs connectés."""

import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from app.core.config import parametres

parametres.cache_clear()
URL_TEST = os.environ["DATABASE_URL"]
BACKEND = Path(__file__).resolve().parents[2]


def _recreer_base() -> None:
    url = make_url(URL_TEST)
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text(f'DROP DATABASE IF EXISTS "{url.database}" WITH (FORCE)'))
        c.execute(text(f'CREATE DATABASE "{url.database}"'))
    admin.dispose()


@pytest.fixture(scope="session", autouse=True)
def base_de_test():
    _recreer_base()
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    cfg.cmd_opts = type("o", (), {"x": [f"url={URL_TEST}"]})()
    command.upgrade(cfg, "head")
    yield


@pytest.fixture(autouse=True)
def base_propre(base_de_test):
    """Vide toutes les tables avant chaque test, puis réinitialise filières et admin."""
    from app.db import FabriqueSession, moteur
    from app.modeles import Base
    from app.scripts.initialiser import initialiser

    with moteur.begin() as c:
        # Les triggers append-only du journal bloquent la suppression : on les neutralise pour le nettoyage.
        # DELETE plutôt que TRUNCATE : sous Windows, TRUNCATE recrée des fichiers et coûte ~1 s par test.
        c.execute(text("SET session_replication_role = replica"))
        for table in reversed(Base.metadata.sorted_tables):
            c.execute(text(f'DELETE FROM "{table.name}"'))
        c.execute(text("SET session_replication_role = DEFAULT"))
    with FabriqueSession() as s:
        initialiser(s)
        s.commit()
    yield


@pytest.fixture
def client():
    from app.main import app

    return TestClient(app)


def connecter(client: TestClient, telephone: str) -> dict:
    r = client.post("/api/v1/auth/otp/demande", json={"telephone": telephone})
    assert r.status_code == 200, r.text
    code = r.json()["code_demo"]
    r = client.post("/api/v1/auth/otp/verifie", json={"telephone": telephone, "code": code})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['jeton_acces']}"}


def inscrire(client: TestClient, telephone: str, type_acteur: str, nom: str = "Test Acteur") -> dict:
    r = client.post(
        "/api/v1/auth/inscription",
        json={"telephone": telephone, "nom": nom, "type_acteur": type_acteur, "commune": "Savalou"},
    )
    assert r.status_code == 201, r.text
    return r.json()


@pytest.fixture
def admin(client):
    return connecter(client, "+22990000000")
