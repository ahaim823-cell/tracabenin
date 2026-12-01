"""Images SIMULÉES [DÉMO] pour l'ananas, le soja et le karité (aucun jeu public adapté trouvé).

Chaque image est dessinée (PIL) avec des formes et couleurs typiques du produit, puis le défaut de la classe :
- ananas : sain, meurtri (taches brunes), moisi (duvet blanc-vert) ;
- soja : sain, grains cassés, impuretés (cailloux, tiges) ;
- karité : sain, moisi (taches vert-blanc), parasité (trous d'insectes).
Le modèle entraîné sur ces images démontre le pipeline ; il n'a AUCUNE valeur sur de vraies photos.

Usage (depuis ia/) : uv run python scripts/generer_images_demo.py
"""

import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

SORTIE = Path(__file__).resolve().parents[1] / "donnees" / "demo"
TAILLE = 224
NB = {"train": 160, "test": 50}


def _fond(a: random.Random) -> Image.Image:
    teinte = a.choice([(235, 230, 220), (200, 190, 170), (150, 120, 90), (90, 90, 90), (240, 240, 240)])
    im = Image.new("RGB", (TAILLE, TAILLE), teinte)
    d = ImageDraw.Draw(im)
    for _ in range(200):  # grain du support (bâche, table)
        x, y = a.randrange(TAILLE), a.randrange(TAILLE)
        v = a.randint(-12, 12)
        d.point((x, y), fill=tuple(max(0, min(255, c + v)) for c in teinte))
    return im


def _taches(d: ImageDraw.ImageDraw, a, boite, couleurs, n, rayon):
    x0, y0, x1, y1 = boite
    for _ in range(n):
        x, y, r = a.uniform(x0, x1), a.uniform(y0, y1), a.uniform(*rayon)
        d.ellipse((x - r, y - r, x + r, y + r), fill=a.choice(couleurs))


def ananas(a: random.Random, defaut: str) -> Image.Image:
    im = _fond(a)
    d = ImageDraw.Draw(im)
    cx, cy = TAILLE / 2 + a.uniform(-10, 10), TAILLE / 2 + 20
    rx, ry = a.uniform(45, 60), a.uniform(65, 80)
    for k in range(9):  # couronne de feuilles
        ang = math.radians(-90 + (k - 4) * 14)
        d.polygon([(cx - 6, cy - ry + 5), (cx + 6, cy - ry + 5),
                   (cx + 70 * math.cos(ang), cy - ry + 70 * math.sin(ang))], fill=(40, 120 + a.randint(0, 40), 50))  # fmt: skip
    jaune = (200 + a.randint(-20, 30), 150 + a.randint(-20, 30), 40)
    d.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=jaune)
    for i in range(-6, 7):  # écailles en losange
        for j in range(-8, 9):
            x, y = cx + i * 9 + (j % 2) * 4.5, cy + j * 9
            if ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 < 0.9:
                d.line((x - 3, y, x, y - 3, x + 3, y), fill=(140, 100, 30))
    boite = (cx - rx * 0.7, cy - ry * 0.7, cx + rx * 0.7, cy + ry * 0.7)
    if defaut == "meurtri":
        _taches(d, a, boite, [(110, 70, 30), (90, 55, 25)], a.randint(2, 4), (10, 22))
    elif defaut == "moisi":
        _taches(d, a, boite, [(230, 235, 225), (170, 200, 160), (210, 220, 200)], a.randint(6, 12), (5, 12))
    return im.filter(ImageFilter.GaussianBlur(0.6))


def soja(a: random.Random, defaut: str) -> Image.Image:
    im = _fond(a)
    d = ImageDraw.Draw(im)
    for _ in range(a.randint(55, 75)):
        x, y, r = a.uniform(10, 214), a.uniform(10, 214), a.uniform(7, 10)
        teinte = (215 + a.randint(-15, 15), 190 + a.randint(-15, 15), 130 + a.randint(-15, 15))
        if defaut == "casse" and a.random() < 0.4:
            debut = a.uniform(0, 360)
            d.pieslice((x - r, y - r, x + r, y + r), debut, debut + 180, fill=teinte)
        else:
            d.ellipse((x - r, y - r * 0.85, x + r, y + r * 0.85), fill=teinte)
            d.arc((x - r * 0.4, y - 2, x + r * 0.4, y + 2), 0, 180, fill=(120, 100, 70))  # hile
    if defaut == "impuretes":
        for _ in range(a.randint(6, 12)):
            x, y = a.uniform(10, 214), a.uniform(10, 214)
            if a.random() < 0.5:
                r = a.uniform(5, 9)
                d.polygon([(x + r * math.cos(t), y + r * math.sin(t) * 0.8) for t in (0, 1.4, 2.6, 3.9, 5.1)],
                          fill=(90 + a.randint(0, 40),) * 3)  # fmt: skip
            else:
                ang = a.uniform(0, math.pi)
                d.line((x, y, x + 30 * math.cos(ang), y + 30 * math.sin(ang)), fill=(110, 80, 40), width=3)
    return im.filter(ImageFilter.GaussianBlur(0.5))


def karite(a: random.Random, defaut: str) -> Image.Image:
    im = _fond(a)
    d = ImageDraw.Draw(im)
    for _ in range(a.randint(10, 16)):
        x, y = a.uniform(25, 199), a.uniform(25, 199)
        rx, ry = a.uniform(14, 20), a.uniform(10, 14)
        brun = (120 + a.randint(-20, 20), 80 + a.randint(-15, 15), 45 + a.randint(-10, 10))
        d.ellipse((x - rx, y - ry, x + rx, y + ry), fill=brun, outline=(70, 45, 25))
        if defaut == "moisi" and a.random() < 0.6:
            _taches(d, a, (x - rx * 0.6, y - ry * 0.6, x + rx * 0.6, y + ry * 0.6),
                    [(200, 215, 190), (150, 180, 140), (230, 230, 220)], a.randint(2, 5), (2, 5))  # fmt: skip
        if defaut == "parasite" and a.random() < 0.6:
            for _ in range(a.randint(1, 3)):
                hx, hy = x + a.uniform(-rx / 2, rx / 2), y + a.uniform(-ry / 2, ry / 2)
                d.ellipse((hx - 2.5, hy - 2.5, hx + 2.5, hy + 2.5), fill=(25, 15, 10))
    return im.filter(ImageFilter.GaussianBlur(0.5))


CLASSES = {
    "ananas_sain": (ananas, "sain"),
    "ananas_meurtri": (ananas, "meurtri"),
    "ananas_moisi": (ananas, "moisi"),
    "soja_sain": (soja, "sain"),
    "soja_casse": (soja, "casse"),
    "soja_impuretes": (soja, "impuretes"),
    "karite_sain": (karite, "sain"),
    "karite_moisi": (karite, "moisi"),
    "karite_parasite": (karite, "parasite"),
}


def main() -> None:
    for partie, n in NB.items():
        for classe, (dessin, defaut) in CLASSES.items():
            dossier = SORTIE / partie / classe
            dossier.mkdir(parents=True, exist_ok=True)
            for i in range(n):
                a = random.Random(f"{partie}:{classe}:{i}")
                dessin(a, defaut).save(dossier / f"{i:04d}.png")
        print(f"{partie} : {n * len(CLASSES)} images ({len(CLASSES)} classes) dans {SORTIE / partie}")


if __name__ == "__main__":
    main()
