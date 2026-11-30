"""Travailleur d'arrière-plan : vide la file d'ancrage toutes les quelques secondes (reprise sur échec incluse)."""

import logging
import threading

from app.blockchain.client import Client
from app.blockchain.service import traiter_file
from app.db import FabriqueSession

journal = logging.getLogger(__name__)
PERIODE_S = 3


class Travailleur:
    def __init__(self) -> None:
        self.arret = threading.Event()
        self.fil = threading.Thread(target=self._boucle, name="ancrage-blockchain", daemon=True)

    def demarrer(self) -> None:
        self.fil.start()

    def arreter(self) -> None:
        self.arret.set()
        self.fil.join(timeout=10)

    def _boucle(self) -> None:
        client = Client()
        while not self.arret.is_set():
            try:
                if client.disponible():
                    with FabriqueSession() as session:
                        resultat = traiter_file(session, client, limite=50)
                        session.commit()
                    if resultat["traites"]:
                        journal.info("Ancrages traités : %s", resultat)
                        continue  # file non vide : on enchaîne sans attendre
            except Exception:  # noqa: BLE001 — le travailleur ne doit jamais s'arrêter
                journal.exception("Erreur du travailleur d'ancrage")
            self.arret.wait(PERIODE_S)
