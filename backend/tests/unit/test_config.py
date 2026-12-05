"""Configuration : adresses de base données par les hébergeurs (Render, Neon…)."""

from app.core.config import Parametres


def test_adresse_postgres_des_hebergeurs_recoit_le_pilote_psycopg():
    p = Parametres(database_url="postgres://u:m@hote:5432/b", database_url_test="postgresql://u:m@hote/t")
    assert p.database_url == "postgresql+psycopg://u:m@hote:5432/b"
    assert p.database_url_test == "postgresql+psycopg://u:m@hote/t"


def test_adresse_avec_pilote_laissee_telle_quelle():
    url = "postgresql+psycopg://tracabenin:changeme@localhost:5432/tracabenin"
    assert Parametres(database_url=url).database_url == url
