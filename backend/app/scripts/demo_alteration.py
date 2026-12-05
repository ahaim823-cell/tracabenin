"""DÉMONSTRATION : falsifier puis restaurer un lot directement en base, pour montrer que la vérification passe
au rouge (la blockchain détient l'empreinte d'origine).

Usage en ligne de commande :
  python -m app.scripts.demo_alteration TB-ACJ-2026-XXXXXX              # gonfle la récolte de 500 kg
  python -m app.scripts.demo_alteration TB-ACJ-2026-XXXXXX --restaurer  # remet la valeur d'origine
Aussi disponible pour l'administrateur dans l'interface (API /admin/demo/falsification), pour la version en ligne.

Le trigger d'immuabilité des événements est suspendu le temps de la modification, DANS la transaction (comme le
ferait un attaquant ayant les droits du propriétaire de la base). `ALTER TABLE … DISABLE TRIGGER` suffit au
propriétaire des tables : pas besoin d'être super-utilisateur (ce que n'est pas le compte d'un hébergeur comme
Render). Uniquement du SQL (pas les modèles) pour démarrer vite. À n'utiliser qu'en démonstration.
"""

import json
import sys

from sqlalchemy import Connection, create_engine, text

from app.core.config import parametres

CLE = "demo_alteration"
SUSPENDRE = "ALTER TABLE evenement DISABLE TRIGGER evenement_immuable"
RETABLIR = "ALTER TABLE evenement ENABLE TRIGGER evenement_immuable"


def _moteur():
    return create_engine(parametres().database_url)


def etat(c: Connection) -> dict | None:
    """Altération en cours (code du lot, événement, valeur d'origine), ou None."""
    ligne = c.execute(text("SELECT valeur FROM parametre WHERE cle = :c"), {"c": CLE}).first()
    return ligne[0] if ligne else None


def alterer_dans(c: Connection, code: str) -> tuple[bool, str]:
    """Gonfle de 500 kg la récolte (1er événement) du lot ; (fait, message). La transaction est celle de `c`."""
    if etat(c):
        return False, "Une altération est déjà en cours : restaurez d'abord"
    ligne = c.execute(
        text(
            "SELECT e.id, e.quantite_sortie_kg FROM evenement e JOIN lot l ON l.id = e.lot_id "
            "WHERE l.code = :code AND e.sequence = 1"
        ),
        {"code": code.upper()},
    ).first()
    if ligne is None:
        return False, f"Lot {code} introuvable"
    evt_id, quantite = ligne
    c.execute(
        text("INSERT INTO parametre (cle, valeur, description) VALUES (:c, CAST(:v AS jsonb), 'démo')"),
        {"c": CLE, "v": json.dumps({"code": code.upper(), "evenement": str(evt_id), "quantite": quantite})},
    )
    c.execute(text(SUSPENDRE))
    c.execute(
        text("UPDATE evenement SET quantite_sortie_kg = :q WHERE id = :id"),
        {"q": (quantite or 0) + 500, "id": evt_id},
    )
    c.execute(text(RETABLIR))
    return True, f"Lot {code.upper()} : récolte gonflée de 500 kg directement en base (FRAUDE SIMULÉE)"


def restaurer_dans(c: Connection) -> tuple[bool, str]:
    valeur = etat(c)
    if valeur is None:
        return False, "Aucune altération à restaurer"
    c.execute(text(SUSPENDRE))
    c.execute(
        text("UPDATE evenement SET quantite_sortie_kg = :q WHERE id = CAST(:id AS uuid)"),
        {"q": valeur["quantite"], "id": valeur["evenement"]},
    )
    c.execute(text(RETABLIR))
    c.execute(text("DELETE FROM parametre WHERE cle = :c"), {"c": CLE})
    return True, "Valeur d'origine restaurée"


def alterer(code: str) -> str:
    with _moteur().begin() as c:
        return alterer_dans(c, code)[1]


def restaurer() -> str:
    with _moteur().begin() as c:
        return restaurer_dans(c)[1]


def main() -> None:
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    print(restaurer() if "--restaurer" in sys.argv else alterer(sys.argv[1]))


if __name__ == "__main__":
    main()
