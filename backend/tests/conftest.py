"""Configuration commune des tests.

Les tests d'intégration utilisent une base dédiée (DATABASE_URL_TEST), détruite et recréée à chaque
session pytest. On redirige DATABASE_URL vers elle AVANT tout import de l'application.
"""

import os

from app.core.config import Parametres

_p = Parametres()
os.environ["DATABASE_URL"] = _p.database_url_test
os.environ["SMS_MODE"] = "simulated"
os.environ.setdefault("ADMIN_TELEPHONE", "+22990000000")
