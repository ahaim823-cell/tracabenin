"""Connexion à PostgreSQL et fabrique de sessions SQLAlchemy."""

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import parametres

moteur = create_engine(parametres().database_url, pool_pre_ping=True)
FabriqueSession = sessionmaker(bind=moteur, autoflush=False, expire_on_commit=False)


def obtenir_session() -> Iterator[Session]:
    """Dépendance FastAPI : une session par requête, validée si tout s'est bien passé."""
    session = FabriqueSession()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
