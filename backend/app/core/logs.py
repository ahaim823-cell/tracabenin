"""Journalisation structurée en JSON (SPEC A18.7)."""

import json
import logging
import sys
from datetime import UTC, datetime


class FormatJSON(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        donnees = {
            "horodatage": datetime.now(UTC).isoformat(),
            "niveau": record.levelname,
            "module": record.name,
            "message": record.getMessage(),
        }
        # Champs structurés passés par `extra=` (ex. : méthode, route, statut et durée des requêtes HTTP)
        if hasattr(record, "http"):
            donnees["http"] = record.http
        if record.exc_info:
            donnees["exception"] = self.formatException(record.exc_info)
        return json.dumps(donnees, ensure_ascii=False)


def configurer_logs() -> None:
    gestionnaire = logging.StreamHandler(sys.stdout)
    gestionnaire.setFormatter(FormatJSON())
    racine = logging.getLogger()
    racine.handlers = [gestionnaire]
    racine.setLevel(logging.INFO)
