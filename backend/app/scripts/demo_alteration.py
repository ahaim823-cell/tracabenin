"""DÉMONSTRATION : falsifier puis restaurer un lot directement en base, pour montrer que la vérification passe
au rouge (la blockchain détient l'empreinte d'origine).

Usage :
  python -m app.scripts.demo_alteration TB-ACJ-2026-XXXXXX              # gonfle la récolte de 500 kg
  python -m app.scripts.demo_alteration TB-ACJ-2026-XXXXXX --restaurer  # remet la valeur d'origine

Le script contourne volontairement les triggers d'immuabilité (comme le ferait un attaquant ayant accès à la base).
Il n'utilise que du SQL (pas les modèles de l'application) pour démarrer vite. À n'utiliser qu'en démonstration.
"""

import json
import sys

from sqlalchemy import create_engine, text

from app.core.config import parametres

CLE = "demo_alteration"


def _moteur():
    return create_engine(parametres().database_url)


def alterer(code: str) -> str:
    with _moteur().begin() as c:
        if c.execute(text("SELECT 1 FROM parametre WHERE cle = :c"), {"c": CLE}).first():
            return "Une altération est déjà en cours : restaurez d'abord"
        ligne = c.execute(
            text(
                "SELECT e.id, e.quantite_sortie_kg FROM evenement e JOIN lot l ON l.id = e.lot_id "
                "WHERE l.code = :code AND e.sequence = 1"
            ),
            {"code": code.upper()},
        ).first()
        if ligne is None:
            return f"Lot {code} introuvable"
        evt_id, quantite = ligne
        c.execute(
            text("INSERT INTO parametre (cle, valeur, description) VALUES (:c, CAST(:v AS jsonb), 'démo')"),
            {"c": CLE, "v": json.dumps({"evenement": str(evt_id), "quantite": quantite})},
        )
        c.execute(text("SET LOCAL session_replication_role = replica"))
        c.execute(
            text("UPDATE evenement SET quantite_sortie_kg = :q WHERE id = :id"),
            {"q": (quantite or 0) + 500, "id": evt_id},
        )
    return f"Lot {code.upper()} : récolte gonflée de 500 kg directement en base (FRAUDE SIMULÉE)"


def restaurer() -> str:
    with _moteur().begin() as c:
        ligne = c.execute(text("SELECT valeur FROM parametre WHERE cle = :c"), {"c": CLE}).first()
        if ligne is None:
            return "Aucune altération à restaurer"
        valeur = ligne[0]
        c.execute(text("SET LOCAL session_replication_role = replica"))
        c.execute(
            text("UPDATE evenement SET quantite_sortie_kg = :q WHERE id = CAST(:id AS uuid)"),
            {"q": valeur["quantite"], "id": valeur["evenement"]},
        )
        c.execute(text("DELETE FROM parametre WHERE cle = :c"), {"c": CLE})
    return "Valeur d'origine restaurée"


def main() -> None:
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    print(restaurer() if "--restaurer" in sys.argv else alterer(sys.argv[1]))


if __name__ == "__main__":
    main()
