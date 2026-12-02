"""Rapports exportables (A12.7) : PDF (reportlab) et Excel (.xlsx écrit directement, format Office Open XML),
plus les rapports planifiés (tâche hebdomadaire SIMULÉE envoyée en notification).

Un tableau de bord (dict) est d'abord mis à plat en sections : « clé → valeur » ou tableaux (listes de dicts).
"""

import io
import json
import zipfile
from datetime import UTC, date, datetime, timedelta
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

LIBELLES_KPI = {
    "taux_conformite": "Taux de conformité",
    "taux_rejet": "Taux de rejet",
    "temps_moyen_transit_h": "Temps moyen de transit (h)",
    "part_valeur_producteur": "Part de valeur producteur",
}


def _texte(v) -> str:
    if v is None:
        return "—"
    if isinstance(v, float):
        return f"{v:,.4g}".replace(",", " ") if abs(v) < 1 else f"{v:,.1f}".replace(",", " ")
    if isinstance(v, (dict, list)):
        return json.dumps(v, ensure_ascii=False, default=str)[:300]
    return str(v)


def sections(tableau: dict) -> list[tuple[str, list[str], list[list]]]:
    """[(titre, en-têtes, lignes)] à partir d'un tableau de bord."""
    resultat: list[tuple[str, list[str], list[list]]] = []
    if "kpi" in tableau:
        resultat.append(
            (
                "KPI",
                ["Indicateur", "Valeur"],
                [[LIBELLES_KPI.get(k, k), v] for k, v in tableau["kpi"].items()],
            )
        )
    for nom, valeur in (tableau.get("indicateurs") or {}).items():
        titre = nom.replace("_", " ").capitalize()
        if isinstance(valeur, list) and valeur and isinstance(valeur[0], dict):
            entetes = list(dict.fromkeys(k for ligne in valeur for k in ligne))
            resultat.append((titre, entetes, [[ligne.get(k) for k in entetes] for ligne in valeur]))
        elif isinstance(valeur, list):
            resultat.append((titre, ["Valeur"], [[v] for v in valeur] or [["(aucun)"]]))
        elif isinstance(valeur, dict):
            lignes = []
            for k, v in valeur.items():
                if isinstance(v, dict) and all(not isinstance(x, (dict, list)) for x in v.values()):
                    lignes.extend([[f"{k} / {k2}", v2] for k2, v2 in v.items()])
                else:
                    lignes.append([k, v])
            resultat.append((titre, ["Élément", "Valeur"], lignes))
        else:
            resultat.append((titre, ["Valeur"], [[valeur]]))
    return resultat


def pdf(tableau: dict, titre: str) -> bytes:
    tampon = io.BytesIO()
    doc = SimpleDocTemplate(tampon, pagesize=A4, title=titre, leftMargin=36, rightMargin=36)
    styles = getSampleStyleSheet()
    elements = [
        Paragraph(titre, styles["Title"]),
        Paragraph(
            f"Généré le {datetime.now(UTC):%d/%m/%Y %H:%M} UTC par TraçaBénin. Paiements et météo : SIMULÉS ; "
            "prix de référence : DÉMO.",
            styles["Italic"],
        ),
        Spacer(1, 12),
    ]
    for nom, entetes, lignes in sections(tableau):
        elements.append(Paragraph(nom, styles["Heading2"]))
        donnees = [entetes] + [
            [Paragraph(escape(_texte(c)), styles["BodyText"]) for c in ligne] for ligne in lignes
        ]
        t = Table(donnees, repeatRows=1)
        t.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f5f3f")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        elements += [t, Spacer(1, 10)]
    doc.build(elements)
    return tampon.getvalue()


# --- Excel : écriture directe du format .xlsx (zip de fichiers XML) ----------------------------------------


def _colonne(i: int) -> str:
    """0 → A, 25 → Z, 26 → AA."""
    nom = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        nom = chr(65 + r) + nom
    return nom


def _cellule(ref: str, v) -> str:
    if (
        isinstance(v, bool)
        or v is None
        or isinstance(v, (dict, list, str))
        or not isinstance(v, (int, float))
    ):
        return f'<c r="{ref}" t="inlineStr"><is><t xml:space="preserve">{escape(_texte(v))}</t></is></c>'
    return f'<c r="{ref}"><v>{v}</v></c>'


def _feuille(entetes: list[str], lignes: list[list]) -> str:
    rangs = []
    for i, ligne in enumerate([entetes, *lignes], start=1):
        cellules = "".join(_cellule(f"{_colonne(j)}{i}", v) for j, v in enumerate(ligne))
        rangs.append(f'<row r="{i}">{cellules}</row>')
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f"<sheetData>{''.join(rangs)}</sheetData></worksheet>"
    )


def xlsx(feuilles: list[tuple[str, list[str], list[list]]]) -> bytes:
    """Classeur Excel minimal et valide (une feuille par section, noms limités à 31 caractères)."""
    noms, vus = [], set()
    for nom, _, _ in feuilles:
        n = "".join(c for c in nom if c not in "[]:*?/\\")[:31] or "Feuille"
        base, k = n, 2
        while n in vus:
            n = f"{base[:28]}_{k}"
            k += 1
        vus.add(n)
        noms.append(n)
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            + "".join(
                f'<Override PartName="/xl/worksheets/sheet{i}.xml" '
                'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                for i in range(1, len(feuilles) + 1)
            )
            + "</Types>",
        )
        z.writestr(
            "_rels/.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
            'Target="xl/workbook.xml"/></Relationships>',
        )
        z.writestr(
            "xl/workbook.xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
            + "".join(
                f'<sheet name="{escape(n)}" sheetId="{i}" r:id="rId{i}"/>'
                for i, n in enumerate(noms, start=1)
            )
            + "</sheets></workbook>",
        )
        z.writestr(
            "xl/_rels/workbook.xml.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            + "".join(
                f'<Relationship Id="rId{i}" '
                'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
                f'Target="worksheets/sheet{i}.xml"/>'
                for i in range(1, len(feuilles) + 1)
            )
            + "</Relationships>",
        )
        for i, (_, entetes, lignes) in enumerate(feuilles, start=1):
            z.writestr(f"xl/worksheets/sheet{i}.xml", _feuille(entetes, lignes))
    return tampon.getvalue()


def prochain_lundi(d: date) -> date:
    """Date du prochain envoi hebdomadaire (le lundi suivant)."""
    return d + timedelta(days=7 - d.weekday())
