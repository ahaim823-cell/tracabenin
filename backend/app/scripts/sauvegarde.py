"""Sauvegarde et restauration de la base (SPEC A17.6) avec les outils PostgreSQL (pg_dump / pg_restore).

    python -m app.scripts.sauvegarde sauvegarder [fichier.dump]      # format personnalisé compressé (-Fc)
    python -m app.scripts.sauvegarde restaurer fichier.dump [nom_base] # dans une base neuve (créée, jamais écrasée)
    python -m app.scripts.sauvegarde verifier fichier.dump             # restaure dans une base temporaire et compare

Les binaires sont cherchés dans PG_BIN, puis dans le PATH. Le mot de passe passe par la variable PGPASSWORD
(jamais sur la ligne de commande). `restaurer` refuse une base qui existe déjà : on restaure à côté, on vérifie,
puis on bascule DATABASE_URL (aucune donnée de production n'est écrasée par erreur).
Avec docker compose : docker compose exec backend python -m app.scripts.sauvegarde sauvegarder
"""

import os
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, make_url

from app.core.config import parametres

# Tables comparées après restauration (cœur de la traçabilité)
TABLES_CONTROLE = (
    "organisation",
    "utilisateur",
    "parcelle",
    "recolte",
    "lot",
    "evenement",
    "ancrage",
    "journal_activite",
)


def _binaire(nom: str) -> str:
    dossier = os.environ.get("PG_BIN") or parametres().pg_bin
    if dossier:
        for candidat in (Path(dossier) / nom, Path(dossier) / f"{nom}.exe"):
            if candidat.exists():
                return str(candidat)
    trouve = shutil.which(nom)
    if not trouve:
        raise FileNotFoundError(f"{nom} introuvable : installez les outils PostgreSQL ou définissez PG_BIN")
    return trouve


def _connexion(url: URL) -> tuple[list[str], dict]:
    args = ["-h", url.host or "localhost", "-p", str(url.port or 5432), "-U", url.username or "postgres"]
    env = {**os.environ, "PGPASSWORD": url.password or ""}
    return args, env


def _url(url: str | None = None) -> URL:
    return make_url(url or parametres().database_url)


def sauvegarder(fichier: str | Path | None = None, url: str | None = None) -> Path:
    u = _url(url)
    chemin = Path(fichier or f"sauvegarde-{u.database}-{datetime.now(UTC):%Y%m%d-%H%M%S}.dump")
    args, env = _connexion(u)
    subprocess.run(
        [_binaire("pg_dump"), *args, "-Fc", "--no-owner", "-f", str(chemin), u.database],
        env=env,
        check=True,
        capture_output=True,
    )
    return chemin


def _admin(u: URL):
    return create_engine(
        u.set(drivername="postgresql+psycopg", database="postgres"), isolation_level="AUTOCOMMIT"
    )


def restaurer(fichier: str | Path, base: str, url: str | None = None) -> None:
    """Restaure dans une base NEUVE `base` (erreur si elle existe déjà)."""
    u = _url(url)
    moteur = _admin(u)
    with moteur.connect() as c:
        if c.scalar(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": base}):
            raise FileExistsError(f"La base {base} existe déjà : choisissez un autre nom (rien n'est écrasé)")
        c.execute(text(f'CREATE DATABASE "{base}"'))
    moteur.dispose()
    args, env = _connexion(u)
    subprocess.run(
        [_binaire("pg_restore"), *args, "--no-owner", "--exit-on-error", "-d", base, str(fichier)],
        env=env,
        check=True,
        capture_output=True,
    )


def compter(url: URL) -> dict[str, int]:
    moteur = create_engine(url)
    with moteur.connect() as c:
        resultat = {t: c.scalar(text(f'SELECT count(*) FROM "{t}"')) for t in TABLES_CONTROLE}
    moteur.dispose()
    return resultat


def supprimer_base(base: str, url: str | None = None) -> None:
    moteur = _admin(_url(url))
    with moteur.connect() as c:
        c.execute(text(f'DROP DATABASE IF EXISTS "{base}" WITH (FORCE)'))
    moteur.dispose()


def verifier(fichier: str | Path, url: str | None = None) -> dict:
    """Restaure la sauvegarde dans une base temporaire et compare les comptes avec la base source."""
    u = _url(url)
    temporaire = f"{u.database}_verif_{datetime.now(UTC):%H%M%S}"
    restaurer(fichier, temporaire, url)
    try:
        source, copie = compter(u), compter(u.set(database=temporaire))
    finally:
        supprimer_base(temporaire, url)
    return {"identique": source == copie, "source": source, "restauree": copie}


def main() -> None:
    if len(sys.argv) < 2 or sys.argv[1] not in ("sauvegarder", "restaurer", "verifier"):
        print(__doc__)
        sys.exit(2)
    action = sys.argv[1]
    if action == "sauvegarder":
        print(f"Sauvegarde écrite : {sauvegarder(sys.argv[2] if len(sys.argv) > 2 else None)}")
    elif action == "restaurer":
        base = sys.argv[3] if len(sys.argv) > 3 else f"{_url().database}_restauree"
        restaurer(sys.argv[2], base)
        print(f"Restaurée dans la base {base} : vérifiez-la, puis pointez DATABASE_URL dessus.")
    else:
        r = verifier(sys.argv[2])
        print(("OK : " if r["identique"] else "DIFFÉRENCES : ") + str(r))
        sys.exit(0 if r["identique"] else 1)


if __name__ == "__main__":
    main()
