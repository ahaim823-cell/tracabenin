"""Prépare une COPIE de la base pour l'hébergement en ligne : nouveaux secrets, données personnelles rechiffrées.

Les données de démonstration sont FICTIVES, mais les secrets locaux (.env) ne doivent jamais quitter cette machine :
on tire un nouveau JWT_SECRET et une nouvelle CHIFFREMENT_CLE, puis, dans la copie seulement :
- les valeurs chiffrées (téléphones, e-mails, clés des nœuds et des identités numériques) sont déchiffrées avec la
  clé locale et rechiffrées avec la nouvelle ;
- l'empreinte des téléphones (HMAC, recherche à la connexion) est recalculée avec le nouveau secret ;
- les données éphémères liées aux anciens secrets (codes OTP, sessions, SMS simulés) sont vidées.
Le contenu des événements n'est pas touché : la chaîne d'empreintes et les ancrages restent valides.

Usage : python -m app.scripts.rechiffrer <url_de_la_copie> <fichier_des_nouveaux_secrets>
"""

import hashlib
import hmac
import secrets
import sys
from pathlib import Path

from cryptography.fernet import Fernet
from sqlalchemy import create_engine, text

from app.core.config import Parametres
from app.core.securite import dechiffrer

# Colonnes chiffrées avec la clé de l'application (table, colonne)
COLONNES_CHIFFREES = [
    ("utilisateur", "telephone_chiffre"),
    ("utilisateur", "email_chiffre"),
    ("organisation", "telephone_chiffre"),
    ("noeud", "cle_chiffree"),
    ("did_document", "cle_eth_chiffree"),
    ("did_document", "cle_privee_chiffree"),
]
TABLES_EPHEMERES = ["otp", "session", "sms_simule"]


def rechiffrer(url: str, fichier_secrets: Path) -> dict[str, int]:
    jwt_neuf = secrets.token_urlsafe(48)
    cle_neuve = Fernet.generate_key()
    f_neuf = Fernet(cle_neuve)
    comptes: dict[str, int] = {}
    moteur = create_engine(Parametres(database_url=url).database_url)
    with moteur.begin() as cx:
        for table, colonne in COLONNES_CHIFFREES:
            lignes = cx.execute(text(f"SELECT id, {colonne} FROM {table} WHERE {colonne} IS NOT NULL")).all()
            for id_, chiffre in lignes:
                clair = dechiffrer(chiffre)
                maj = {"id": id_, "v": f_neuf.encrypt(clair.encode()).decode()}
                if (table, colonne) == ("utilisateur", "telephone_chiffre"):
                    maj["h"] = hmac.new(jwt_neuf.encode(), clair.encode(), hashlib.sha256).hexdigest()
                    cx.execute(
                        text(f"UPDATE {table} SET {colonne} = :v, telephone_hash = :h WHERE id = :id"), maj
                    )
                else:
                    cx.execute(text(f"UPDATE {table} SET {colonne} = :v WHERE id = :id"), maj)
            comptes[f"{table}.{colonne}"] = len(lignes)
        for table in TABLES_EPHEMERES:
            comptes[f"{table} (vidée)"] = cx.execute(text(f"DELETE FROM {table}")).rowcount
        # Clé Web Push éventuellement conservée chiffrée : régénérée en ligne au premier usage
        cx.execute(text("DELETE FROM parametre WHERE cle = 'vapid'"))
    moteur.dispose()
    fichier_secrets.write_text(
        "# Secrets de l'hébergement en ligne : à coller dans Render, NE JAMAIS COMMITER\n"
        f"JWT_SECRET={jwt_neuf}\nCHIFFREMENT_CLE={cle_neuve.decode()}\n",
        encoding="utf-8",
    )
    return comptes


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    for nom, n in rechiffrer(sys.argv[1], Path(sys.argv[2])).items():
        print(f"{nom} : {n}")
    print(f"Nouveaux secrets écrits dans {sys.argv[2]}")
