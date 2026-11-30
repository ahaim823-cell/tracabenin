"""Environnement Alembic : l'URL vient de la configuration, ou de l'option -x url=... (tests)."""

from alembic import context
from geoalchemy2 import alembic_helpers
from sqlalchemy import create_engine

from app.core.config import parametres
from app.modeles import Base

config = context.config
cible = Base.metadata


def _url() -> str:
    return context.get_x_argument(as_dictionary=True).get("url") or parametres().database_url


def _exclure(objet, nom, type_, reflete, compare_a):
    # Tables internes de PostGIS / tiger : hors du périmètre de nos migrations
    if type_ == "table" and reflete and compare_a is None:
        return False
    # Index spatiaux gérés par GeoAlchemy2
    return alembic_helpers.include_object(objet, nom, type_, reflete, compare_a)


def run_migrations_offline() -> None:
    context.configure(url=_url(), target_metadata=cible, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    moteur = create_engine(_url())
    with moteur.connect() as connexion:
        context.configure(
            connection=connexion,
            target_metadata=cible,
            include_object=_exclure,
            process_revision_directives=alembic_helpers.writer,
            render_item=alembic_helpers.render_item,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
