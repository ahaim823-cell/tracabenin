"""Analyse qualité par l'image (A7.a1-a4) et détection des maladies des feuilles (A7.d4).

Modèles ONNX (entraînés par ia/scripts/entrainer_vision.py, fiches JSON à côté) exécutés avec onnxruntime :
- anacarde_amandes : jeu public réel (Kaggle, CC0), 6 classes d'amandes de cajou ;
- anacarde_feuilles : jeu public réel (Kaggle, MIT), maladies des feuilles d'anacardier ;
- autres_filieres_demo : ananas, soja, karité sur images générées [DÉMO].

Du classifieur au grade (SPEC §5.9, seuils de filiere.seuils_grade) :
- défauts (%) = 100 × Σ P(classe défectueuse) × poids du défaut (ex. amande noircie 1 ; roussie 0,5) ;
- calibre : mesure saisie (KOR, poids…) ; à défaut, pour l'anacarde, estimation Σ P(classe) × KOR indicatif
  de la classe [DÉMO, hypothèse documentée dans docs/MODELES.md] ;
- humidité : saisie (humidimètre) ; sinon lecture d'un capteur SIMULÉ convertie par régression [DÉMO] ;
- autres critères (brix, matière grasse) : saisis, sinon le grade A/B exigeant ce critère n'est pas accordé.
"""

import hashlib
import io
import json
import random
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from app.formules.qualite import attribuer_grade

DOSSIER = Path(__file__).resolve().parent / "modeles"
MODELE_FILIERE = {
    "anacarde": "anacarde_amandes",
    "ananas": "autres_filieres_demo",
    "soja": "autres_filieres_demo",
    "karite": "autres_filieres_demo",
}
MODELE_FEUILLES = "anacarde_feuilles"

# Classe → (libellé, poids du défaut, catégorie de défaut, KOR indicatif en lbs/80 kg)
CLASSES_ANACARDE = {
    "240": ("Amande entière, gros calibre (W240)", 0.0, None, 52),
    "White": ("Amande entière blanche", 0.0, None, 48),
    "SW": ("Amande roussie (scorched)", 0.5, "roussie", 46),
    "Split": ("Amande brisée", 1.0, "brisure", 44),
    "Blackcashew": ("Amande noircie (moisissure, insectes ou séchage)", 1.0, "moisissure_parasites", 40),
    "Rawcashew": ("Noix brute non décortiquée", 0.0, None, None),
}
CLASSES_DEMO = {
    "ananas_sain": ("Ananas sain", 0.0, None),
    "ananas_meurtri": ("Ananas meurtri", 1.0, "meurtrissure"),
    "ananas_moisi": ("Ananas moisi", 1.0, "moisissure"),
    "soja_sain": ("Soja sain", 0.0, None),
    "soja_casse": ("Grains de soja cassés", 1.0, "brisure"),
    "soja_impuretes": ("Soja avec impuretés", 1.0, "impuretes"),
    "karite_sain": ("Amandes de karité saines", 0.0, None),
    "karite_moisi": ("Amandes de karité moisies", 1.0, "moisissure"),
    "karite_parasite": ("Amandes de karité parasitées", 1.0, "parasites"),
}
CLASSES_FEUILLES = {
    "anthracnose": ("Anthracnose", "Champignon : taches brunes à noires. Taillez et brûlez les parties atteintes ; "
                    "fongicide cuprique sur avis d'un conseiller."),
    "gumosis": ("Gommose", "Écoulement de gomme sur le tronc : nettoyez la plaie et badigeonnez de bouillie bordelaise."),
    "healthy": ("Feuille saine", "Aucun symptôme reconnu."),
    "leaf miner": ("Mineuse des feuilles", "Larves qui creusent des galeries : surveillez les jeunes pousses, "
                   "extraits de neem en cas d'attaque forte."),
    "red rust": ("Rouille rouge (algue)", "Taches orangées : améliorez l'aération (taille), traitement cuprique si étendu."),
}  # fmt: skip
# Humidité DÉMO : capteur capacitif SIMULÉ (lecture 0-1023) étalonné par régression linéaire sur 20 mesures
# simulées : humidité (%) = A × lecture + B (coefficients obtenus par moindres carrés, voir calibrer_humidite()).
ETALONNAGE_GRAINE = 11


class ModeleIndisponible(RuntimeError):
    pass


@lru_cache
def fiche(nom: str) -> dict:
    chemin = DOSSIER / f"{nom}.json"
    if not chemin.exists():
        raise ModeleIndisponible(f"Modèle {nom} absent : lancez ia/scripts/entrainer_vision.py")
    return json.loads(chemin.read_text(encoding="utf-8"))


@lru_cache
def session_onnx(nom: str):
    import onnxruntime as ort

    chemin = DOSSIER / f"{nom}.onnx"
    if not chemin.exists():
        raise ModeleIndisponible(f"Modèle {nom} absent : lancez ia/scripts/entrainer_vision.py")
    return ort.InferenceSession(str(chemin), providers=["CPUExecutionProvider"])


def pretraiter(contenu: bytes, f: dict) -> np.ndarray:
    """Même prétraitement qu'à l'entraînement : RGB sur fond blanc, carré 224 px, normalisation ImageNet."""
    im = Image.open(io.BytesIO(contenu))
    im = ImageOps.exif_transpose(im)
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        fond = Image.new("RGBA", im.size, (255, 255, 255, 255))
        im = Image.alpha_composite(fond, im)
    im = im.convert("RGB")
    im.thumbnail((1024, 1024))
    im = ImageOps.pad(im, (f["taille"], f["taille"]), color=im.getpixel((0, 0)))
    x = np.asarray(im, dtype=np.float32) / 255.0
    x = (x - np.array(f["moyenne"], dtype=np.float32)) / np.array(f["ecart_type"], dtype=np.float32)
    return x.transpose(2, 0, 1)[None, ...].astype(np.float32)


def classer(nom: str, contenu: bytes) -> dict[str, float]:
    f = fiche(nom)
    try:
        x = pretraiter(contenu, f)
    except Exception as e:  # image illisible
        raise ValueError("Image illisible : envoyez une photo JPEG ou PNG") from e
    p = session_onnx(nom).run(None, {"image": x})[0][0]
    return {c: float(v) for c, v in zip(f["classes"], p, strict=True)}


def calibrer_humidite() -> tuple[float, float]:
    """Régression linéaire (moindres carrés) sur 20 couples (lecture capteur, humidité étuve) SIMULÉS [DÉMO]."""
    a = random.Random(ETALONNAGE_GRAINE)
    humidites = [a.uniform(5, 16) for _ in range(20)]
    lectures = [300 + 38 * h + a.gauss(0, 6) for h in humidites]  # réponse simulée du capteur
    pente, origine = np.polyfit(lectures, humidites, 1)
    return float(pente), float(origine)


def humidite_depuis_capteur(lecture: float) -> float:
    pente, origine = calibrer_humidite()
    return round(pente * lecture + origine, 2)


def lecture_capteur_simulee(contenu: bytes, filiere: str) -> float:
    """Lecture SIMULÉE (déterministe pour une même photo) autour de l'humidité typique de la filière."""
    typique = {"anacarde": 8.5, "soja": 12.5, "karite": 7.5, "ananas": 85.0}.get(filiere, 10.0)
    a = random.Random(hashlib.sha256(contenu).hexdigest())
    return round(300 + 38 * (typique + a.uniform(-2, 2)), 1)


def analyser_produit(filiere: str, contenu: bytes, seuils: dict, mesures: dict | None = None) -> dict:
    """Classe la photo, estime défauts / calibre / humidité, puis attribue le grade A/B/C."""
    mesures = {k: v for k, v in (mesures or {}).items() if v is not None}
    nom = MODELE_FILIERE[filiere]
    f = fiche(nom)
    probas = classer(nom, contenu)
    estimations: dict[str, str] = {}
    if filiere == "anacarde":
        table = {c: (lib, poids, cat) for c, (lib, poids, cat, _) in CLASSES_ANACARDE.items()}
    else:
        # Le modèle DÉMO couvre 3 filières : on ne garde que les classes de la filière, renormalisées
        probas = {c: p for c, p in probas.items() if c.startswith(f"{filiere}_")}
        total = sum(probas.values()) or 1.0
        probas = {c: p / total for c, p in probas.items()}
        table = CLASSES_DEMO
    classe = max(probas, key=probas.get)
    defauts = {}
    for c, p in probas.items():
        _, poids, categorie = table[c]
        if categorie and p * poids > 0:  # seules les catégories de défaut réellement détectées sont listées
            defauts[categorie] = round(defauts.get(categorie, 0.0) + 100 * p * poids, 2)
    taux_defauts = round(sum(defauts.values()), 2)
    if "defauts" not in mesures:
        mesures["defauts"] = taux_defauts
        estimations["defauts"] = "estimé par l'image"
    if filiere == "anacarde" and "calibre" not in mesures:
        kor = [(p, CLASSES_ANACARDE[c][3]) for c, p in probas.items() if CLASSES_ANACARDE[c][3] is not None]
        poids_total = sum(p for p, _ in kor)
        if poids_total >= 0.5:  # noix brute dominante : le KOR ne se voit pas, il faut un test de coupe
            mesures["calibre"] = round(sum(p * k for p, k in kor) / poids_total, 1)
            estimations["calibre"] = "KOR estimé d'après la classe d'amande [DÉMO]"
    lecture = None
    if "humidite" not in mesures and filiere != "ananas":
        lecture = lecture_capteur_simulee(contenu, filiere)
        mesures["humidite"] = humidite_depuis_capteur(lecture)
        estimations["humidite"] = "capteur SIMULÉ + régression [DÉMO]"
    grade = attribuer_grade(mesures, seuils)
    manquants = sorted({k for g in seuils.values() for k in g} - set(mesures))
    return {
        "filiere": filiere,
        "modele": f["version"],
        "modele_titre": f["titre"],
        "demo": bool(f["demo"]) or bool(estimations.get("calibre")) or "humidite" in estimations,
        "modele_demo": bool(f["demo"]),
        "classe": classe,
        "classe_libelle": table[classe][0],
        "probabilites": {c: round(p, 4) for c, p in sorted(probas.items(), key=lambda x: -x[1])},
        "defauts": defauts,
        "taux_defauts_pct": taux_defauts,
        "humidite_estimee": mesures.get("humidite") if "humidite" in estimations else None,
        "lecture_capteur_simulee": lecture,
        "mesures": mesures,
        "estimations": estimations,
        "criteres_manquants": manquants,
        "grade": grade,
        "seuils": seuils,
    }


def analyser_feuille(contenu: bytes) -> dict:
    f = fiche(MODELE_FEUILLES)
    probas = classer(MODELE_FEUILLES, contenu)
    classe = max(probas, key=probas.get)
    libelle, conseil = CLASSES_FEUILLES.get(classe, (classe, ""))
    return {
        "modele": f["version"],
        "modele_titre": f["titre"],
        "demo": bool(f["demo"]),
        "classe": classe,
        "libelle": libelle,
        "conseil": conseil,
        "confiance": round(probas[classe], 4),
        "probabilites": {c: round(p, 4) for c, p in sorted(probas.items(), key=lambda x: -x[1])},
        "avertissement": "Diagnostic indicatif : à confirmer par un conseiller agricole avant tout traitement.",
    }


def modeles_disponibles() -> list[dict]:
    resultat = []
    for nom in sorted({*MODELE_FILIERE.values(), MODELE_FEUILLES}):
        try:
            f = fiche(nom)
        except ModeleIndisponible:
            resultat.append({"nom": nom, "disponible": False})
            continue
        resultat.append(
            {
                "nom": nom,
                "disponible": (DOSSIER / f"{nom}.onnx").exists(),
                "titre": f["titre"],
                "version": f["version"],
                "demo": f["demo"],
                "source_donnees": f["source_donnees"],
                "exactitude_test": f["metriques_test"]["exactitude"],
                "f1_macro": f["metriques_test"]["f1_macro"],
                "classes": f["classes"],
            }
        )
    return resultat
