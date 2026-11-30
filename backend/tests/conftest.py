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
# Blockchain : nœud Hardhat dédié aux tests (port 8546), lancé par la fixture `noeud_hardhat` ; le travailleur
# d'arrière-plan est coupé, les tests déclenchent eux-mêmes la file d'ancrage.
os.environ["BLOCKCHAIN_RPC_URL"] = "http://127.0.0.1:8546"
os.environ["BLOCKCHAIN_PRIVATE_KEY"] = ""
os.environ["BLOCKCHAIN_ACTIF"] = "false"
os.environ["BLOCKCHAIN_NETWORK"] = "local"
