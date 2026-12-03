"""Lecture et écriture de tableaux CSV et Excel (.xlsx) sans dépendance externe (SPEC A18.5).

L'écriture Excel réutilise `pilotage.rapports.xlsx`. La lecture d'un .xlsx ouvre l'archive ZIP et lit la
première feuille (Office Open XML) : chaînes partagées, nombres et texte en ligne ; les dates Excel
(nombre de jours depuis le 30/12/1899) sont converties quand la colonne s'appelle « date ».
"""

import csv
import io
import zipfile
from datetime import date, timedelta
from xml.etree import ElementTree

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
NS_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
TAILLE_MAX = 2 * 1024 * 1024  # 2 Mo : largement assez pour quelques milliers de lignes


class FichierIllisible(ValueError):
    pass


def ecrire_csv(entetes: list[str], lignes: list[list]) -> bytes:
    """CSV séparé par « ; » (Excel en français) avec BOM UTF-8 pour que les accents s'affichent."""
    tampon = io.StringIO()
    w = csv.writer(tampon, delimiter=";", lineterminator="\r\n")
    w.writerow(entetes)
    for ligne in lignes:
        w.writerow(["" if v is None else v for v in ligne])
    return ("﻿" + tampon.getvalue()).encode("utf-8")


def lire_csv(contenu: bytes) -> list[dict[str, str]]:
    texte = contenu.decode("utf-8-sig", errors="strict") if contenu else ""
    if not texte.strip():
        return []
    separateur = ";" if texte.splitlines()[0].count(";") >= texte.splitlines()[0].count(",") else ","
    lecteur = csv.DictReader(io.StringIO(texte), delimiter=separateur)
    return [{(k or "").strip().lower(): (v or "").strip() for k, v in ligne.items()} for ligne in lecteur]


def _colonne(ref: str) -> int:
    """« C12 » → 2 (indice de colonne à partir de 0)."""
    n = 0
    for c in ref:
        if not c.isalpha():
            break
        n = n * 26 + (ord(c.upper()) - 64)
    return n - 1


def lire_xlsx(contenu: bytes) -> list[dict[str, str]]:
    try:
        archive = zipfile.ZipFile(io.BytesIO(contenu))
    except zipfile.BadZipFile as e:
        raise FichierIllisible("fichier .xlsx illisible") from e
    noms = set(archive.namelist())
    # Taille décompressée bornée : protège contre une « bombe » ZIP
    if sum(i.file_size for i in archive.infolist()) > 20 * TAILLE_MAX:
        raise FichierIllisible("fichier .xlsx trop volumineux une fois décompressé")
    partagees: list[str] = []
    if "xl/sharedStrings.xml" in noms:
        racine = ElementTree.fromstring(archive.read("xl/sharedStrings.xml"))
        for si in racine.findall("m:si", NS):
            partagees.append("".join(t.text or "" for t in si.iter(f"{{{NS['m']}}}t")))
    # Première feuille du classeur (par défaut xl/worksheets/sheet1.xml)
    chemin = "xl/worksheets/sheet1.xml"
    if chemin not in noms:
        feuilles = sorted(n for n in noms if n.startswith("xl/worksheets/sheet"))
        if not feuilles:
            raise FichierIllisible("aucune feuille dans le classeur")
        chemin = feuilles[0]
    feuille = ElementTree.fromstring(archive.read(chemin))
    tableau: list[list[str]] = []
    for ligne in feuille.iter(f"{{{NS['m']}}}row"):
        valeurs: dict[int, str] = {}
        for i, c in enumerate(ligne.findall("m:c", NS)):
            col = _colonne(c.get("r", "")) if c.get("r") else i
            type_ = c.get("t")
            v = c.find("m:v", NS)
            if type_ == "s" and v is not None:
                valeurs[col] = partagees[int(v.text)]
            elif type_ == "inlineStr":
                valeurs[col] = "".join(t.text or "" for t in c.iter(f"{{{NS['m']}}}t"))
            elif v is not None and v.text is not None:
                valeurs[col] = v.text
        if valeurs:
            tableau.append([valeurs.get(k, "") for k in range(max(valeurs) + 1)])
    if not tableau:
        return []
    entetes = [h.strip().lower() for h in tableau[0]]
    lignes = []
    for brut in tableau[1:]:
        d = {h: (brut[i].strip() if i < len(brut) else "") for i, h in enumerate(entetes) if h}
        if d.get("date") and d["date"].replace(".", "", 1).isdigit():
            d["date"] = (date(1899, 12, 30) + timedelta(days=int(float(d["date"])))).isoformat()
        lignes.append(d)
    return lignes


def lire_tableau(nom_fichier: str, contenu: bytes) -> list[dict[str, str]]:
    if len(contenu) > TAILLE_MAX:
        raise FichierIllisible("fichier trop volumineux (2 Mo au plus)")
    nom = nom_fichier.lower()
    if nom.endswith(".xlsx"):
        return lire_xlsx(contenu)
    if nom.endswith(".csv") or nom.endswith(".txt"):
        try:
            return lire_csv(contenu)
        except UnicodeDecodeError as e:
            raise FichierIllisible("le CSV doit être encodé en UTF-8") from e
    raise FichierIllisible("format accepté : .csv ou .xlsx")
