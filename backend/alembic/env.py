"""Environnement Alembic : l'URL vient de la configuration, ou de l'option -x url=... (tests)."""

from alembic import context
from sqlalchemy import create_engine

from app.core.config import parametres
from app.modeles import Base

config = context.config
cible = Base.metadata


def _url() -> str:
    return context.get_x_argument(as_dictionary=True).get("url") or parametres().database_url


def _exclure(objet, nom, type_, reflete, compare_a):
    # Tables internes de PostGIS / tiger : hors du périmètre de nos migrations
    return not (type_ == "table" and reflete and compare_a is None)


def run_migrations_offline() -> None:
    context.configure(url=_url(), target_metadata=cible, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    moteur = create_engine(_url())
    with moteur.connect() as connexion:
        context.configure(connection=connexion, target_metadata=cible, include_object=_exclure)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
