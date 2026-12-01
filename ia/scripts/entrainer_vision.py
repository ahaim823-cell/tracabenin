"""Entraînement des classifieurs d'images (A7.a1, A7.a2, A7.d4) : transfert d'apprentissage MobileNetV3-Small.

Méthode (CPU) :
1. Toutes les images du jeu (dossiers d'entraînement ET de test fournis) sont DÉDOUBLONNÉES par empreinte MD5.
   Raison : le jeu Kaggle des amandes contient 7 200 fichiers pour seulement 93 images distinctes, et son « jeu de
   test » est fait de copies des images d'entraînement. Évaluer dessus donnerait des métriques fausses.
2. MobileNetV3-Small pré-entraîné sur ImageNet (torchvision), convolutions GELÉES : pour chaque image unique,
   caractéristiques (576 valeurs) d'une version propre et de N versions augmentées (fond, rotation, symétrie,
   luminosité, contraste).
3. Validation croisée stratifiée en K plis PAR IMAGE UNIQUE : la tête (576 → 256 → classes) est entraînée sur les
   images des K−1 plis (versions propres + augmentées) et évaluée sur les versions propres du pli restant.
   Les métriques (exactitude, précision / rappel / F1 par classe, matrice de confusion) cumulent les K plis :
   chaque image est prédite une fois, par un modèle qui ne l'a jamais vue.
4. Modèle final : tête entraînée sur toutes les images, export ONNX (modèle complet + softmax) et fiche JSON.

Usage (depuis ia/) :
  uv run python scripts/entrainer_vision.py noix       # amandes de cajou, jeu Kaggle CC0 (réel)
  uv run python scripts/entrainer_vision.py feuilles   # maladies des feuilles d'anacardier, jeu Kaggle MIT (réel)
  uv run python scripts/entrainer_vision.py demo       # ananas / soja / karité, images générées [DÉMO]
Variables : IA_MAX_PAR_CLASSE (images uniques gardées par classe), IA_PASSAGES (versions augmentées par image).
"""

import hashlib
import json
import os
import random
import sys
import time
from pathlib import Path

import numpy as np
import torch
from PIL import Image, ImageEnhance, ImageOps
from sklearn.metrics import accuracy_score, confusion_matrix, precision_recall_fscore_support
from sklearn.model_selection import StratifiedKFold
from torch import nn
from torchvision.models import MobileNet_V3_Small_Weights, mobilenet_v3_small

RACINE = Path(__file__).resolve().parents[1]
DONNEES = RACINE / "donnees"
SORTIE = RACINE.parent / "backend" / "app" / "ia" / "modeles"
TAILLE = 224
MOYENNE = [0.485, 0.456, 0.406]
ECART = [0.229, 0.224, 0.225]
GRAINE = 2026
MAX_PAR_CLASSE = int(os.environ.get("IA_MAX_PAR_CLASSE", 400))
PASSAGES = int(os.environ.get("IA_PASSAGES", 6))
PLIS_MAX = 5
EXTENSIONS = (".png", ".jpg", ".jpeg")
FONDS = [(255, 255, 255), (235, 235, 230), (200, 200, 200), (120, 90, 60), (60, 60, 60), (30, 30, 30), (180, 150, 110)]

JEUX = {
    "noix": {
        "nom": "anacarde_amandes",
        "titre": "Grade des amandes de cajou",
        "source": "Kaggle muthumphil11/cashewnuts-datasets (« Cashewnuts Datasets »), licence CC0-1.0",
        "dossiers": [DONNEES / "brut/noix/cahsews_1200/cahsews_1200", DONNEES / "brut/noix/Cashewnuts_7200/Cashewnuts_7200/training",
                     DONNEES / "brut/noix/Cashewnuts_7200/Cashewnuts_7200/testing"],
        # Les deux dossiers du jeu nomment les classes différemment : on les unifie
        "classes": {"240": "240", "blackcashew": "Blackcashew", "rawcashew": "Rawcashew", "split": "Split", "sw": "SW", "white": "White"},
        "demo": False,
    },
    "feuilles": {
        "nom": "anacarde_feuilles",
        "titre": "Maladies des feuilles d'anacardier",
        "source": "Kaggle ayushbpanchal/cashew-image-dataset (feuilles d'anacardier), licence MIT",
        "dossiers": [DONNEES / "brut/feuilles/Cashew/train_set", DONNEES / "brut/feuilles/Cashew/test_set"],
        "classes": None,
        "demo": False,
    },
    "demo": {
        "nom": "autres_filieres_demo",
        "titre": "Défauts ananas / soja / karité [DÉMO]",
        "source": "Images générées par ia/scripts/generer_images_demo.py (aucune donnée réelle)",
        "dossiers": [DONNEES / "demo/train", DONNEES / "demo/test"],
        "classes": None,
        "demo": True,
    },
}  # fmt: skip


def inventaire(jeu: dict) -> tuple[list[tuple[Path, int]], list[str], dict]:
    """Images uniques (MD5) par classe, plafonnées à MAX_PAR_CLASSE ; statistiques de dédoublonnage."""
    correspondance = jeu["classes"]
    vus: dict[str, tuple[Path, str]] = {}
    fichiers = 0
    for dossier in jeu["dossiers"]:
        for d in sorted(p for p in dossier.iterdir() if p.is_dir()):
            classe = correspondance[d.name.lower()] if correspondance else d.name
            for f in sorted(d.iterdir()):
                if f.suffix.lower() not in EXTENSIONS:
                    continue
                fichiers += 1
                empreinte = hashlib.md5(f.read_bytes()).hexdigest()
                vus.setdefault(empreinte, (f, classe))
    classes = sorted({c for _, c in vus.values()})
    par_classe: dict[str, list[Path]] = {c: [] for c in classes}
    for f, c in vus.values():
        par_classe[c].append(f)
    aleas = random.Random(GRAINE)
    exemples = []
    for i, c in enumerate(classes):
        liste = sorted(par_classe[c])
        aleas.shuffle(liste)
        exemples += [(f, i) for f in liste[:MAX_PAR_CLASSE]]
    stats = {
        "fichiers": fichiers,
        "images_uniques": len(vus),
        "retenues_par_classe": {c: min(len(par_classe[c]), MAX_PAR_CLASSE) for c in classes},
    }
    return exemples, classes, stats


def charger(chemin: Path, aleas: random.Random | None) -> Image.Image:
    """Image RGB carrée 224 px. Les détourages (fond transparent) sont posés sur un fond, aléatoire si augmentée."""
    im = Image.open(chemin)
    im.load()
    im = ImageOps.exif_transpose(im)
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        fond = Image.new("RGBA", im.size, (*(aleas.choice(FONDS) if aleas else (255, 255, 255)), 255))
        im = Image.alpha_composite(fond, im)
    im = im.convert("RGB")
    im.thumbnail((512, 512))
    if aleas:
        im = im.rotate(aleas.uniform(0, 360), expand=True, fillcolor=im.getpixel((0, 0)))
        if aleas.random() < 0.5:
            im = ImageOps.mirror(im)
        im = ImageEnhance.Brightness(im).enhance(aleas.uniform(0.75, 1.25))
        im = ImageEnhance.Contrast(im).enhance(aleas.uniform(0.8, 1.2))
    return ImageOps.pad(im, (TAILLE, TAILLE), color=im.getpixel((0, 0)))


def tenseur(im: Image.Image) -> torch.Tensor:
    x = torch.from_numpy(np.asarray(im, dtype=np.float32) / 255.0).permute(2, 0, 1)
    return (x - torch.tensor(MOYENNE)[:, None, None]) / torch.tensor(ECART)[:, None, None]


class Classifieur(nn.Module):
    """MobileNetV3-Small : convolutions ImageNet gelées + tête entraînée ; sortie = probabilités (softmax)."""

    def __init__(self, nb_classes: int):
        super().__init__()
        base = mobilenet_v3_small(weights=MobileNet_V3_Small_Weights.IMAGENET1K_V1)
        self.features = base.features
        self.pool = nn.AdaptiveAvgPool2d(1)
        self.tete = nn.Sequential(nn.Linear(576, 256), nn.Hardswish(), nn.Dropout(0.2), nn.Linear(256, nb_classes))

    def caracteristiques(self, x):
        return self.pool(self.features(x)).flatten(1)

    def forward(self, x):
        return torch.softmax(self.tete(self.caracteristiques(x)), dim=1)


@torch.no_grad()
def extraire(modele: Classifieur, exemples) -> tuple[torch.Tensor, torch.Tensor]:
    """Caractéristiques [image, version, 576] : version 0 = propre, versions 1..PASSAGES = augmentées."""
    sorties = []
    for k, (f, _) in enumerate(exemples):
        aleas = random.Random(f"{GRAINE}:{k}")
        lot = [charger(f, None)] + [charger(f, aleas) for _ in range(PASSAGES)]
        sorties.append(modele.caracteristiques(torch.stack([tenseur(im) for im in lot])))
        print(f"\r  extraction {k + 1}/{len(exemples)}", end="", flush=True)
    print()
    return torch.stack(sorties), torch.tensor([y for _, y in exemples])


def nouvelle_tete(nb_classes: int) -> nn.Sequential:
    return nn.Sequential(nn.Linear(576, 256), nn.Hardswish(), nn.Dropout(0.2), nn.Linear(256, nb_classes))


def entrainer_tete(tete: nn.Sequential, x: torch.Tensor, y: torch.Tensor, epoques: int = 80) -> None:
    """x : [n, versions, 576] ; toutes les versions des images d'entraînement servent d'exemples."""
    torch.manual_seed(GRAINE)
    xs = x.reshape(-1, x.shape[-1])
    ys = y.repeat_interleave(x.shape[1])
    # Pondération inverse à l'effectif : les classes rares (ex. 4 images « SW ») comptent autant que les autres
    effectifs = torch.bincount(ys, minlength=tete[-1].out_features).float().clamp(min=1)
    perte = nn.CrossEntropyLoss(weight=effectifs.sum() / (len(effectifs) * effectifs), label_smoothing=0.05)
    optimiseur = torch.optim.AdamW(tete.parameters(), lr=2e-3, weight_decay=1e-3)
    tete.train()
    for _ in range(epoques):
        ordre = torch.randperm(len(ys))
        for k in range(0, len(ys), 128):
            i = ordre[k : k + 128]
            optimiseur.zero_grad()
            perte(tete(xs[i]), ys[i]).backward()
            optimiseur.step()
    tete.eval()


def main() -> None:
    cle = sys.argv[1] if len(sys.argv) > 1 else "noix"
    jeu = JEUX[cle]
    debut = time.time()
    exemples, classes, stats = inventaire(jeu)
    print(f"{jeu['titre']} : {stats['fichiers']} fichiers, {stats['images_uniques']} images uniques ; retenues {stats['retenues_par_classe']}")
    torch.manual_seed(GRAINE)
    modele = Classifieur(len(classes)).eval()
    x, y = extraire(modele, exemples)

    # Validation croisée par image unique
    plis = min(PLIS_MAX, min(stats["retenues_par_classe"].values()))
    prevu = np.zeros(len(y), dtype=int)
    for k, (app, val) in enumerate(StratifiedKFold(plis, shuffle=True, random_state=GRAINE).split(np.zeros(len(y)), y.numpy())):
        tete = nouvelle_tete(len(classes))
        entrainer_tete(tete, x[app], y[app])
        with torch.no_grad():
            prevu[val] = tete(x[val, 0]).argmax(1).numpy()
        print(f"  pli {k + 1}/{plis} : exactitude {np.mean(prevu[val] == y.numpy()[val]):.3f}")
    reel = y.numpy()
    precision, rappel, f1, support = precision_recall_fscore_support(reel, prevu, labels=range(len(classes)), zero_division=0)
    metriques = {
        "protocole": f"validation croisée stratifiée en {plis} plis sur {len(y)} images uniques (sans doublon entre plis)",
        "exactitude": round(float(accuracy_score(reel, prevu)), 4),
        "par_classe": {
            c: {"precision": round(float(p), 4), "rappel": round(float(r), 4), "f1": round(float(f), 4), "support": int(s)}
            for c, p, r, f, s in zip(classes, precision, rappel, f1, support, strict=True)
        },
        "f1_macro": round(float(np.mean(f1)), 4),
        "matrice_confusion": confusion_matrix(reel, prevu, labels=range(len(classes))).tolist(),
    }
    print(json.dumps({k: v for k, v in metriques.items() if k != "matrice_confusion"}, indent=1, ensure_ascii=False))

    # Modèle final sur toutes les images, exporté en ONNX (entrée 1×3×224×224 normalisée → probabilités)
    entrainer_tete(modele.tete, x, y)
    SORTIE.mkdir(parents=True, exist_ok=True)
    chemin_onnx = SORTIE / f"{jeu['nom']}.onnx"
    torch.onnx.export(
        modele, torch.zeros(1, 3, TAILLE, TAILLE), chemin_onnx, input_names=["image"], output_names=["probabilites"],
        dynamic_axes={"image": {0: "n"}, "probabilites": {0: "n"}}, opset_version=17, dynamo=False,
    )  # fmt: skip
    fiche = {
        "nom": jeu["nom"],
        "titre": jeu["titre"],
        "version": f"{jeu['nom']}-mobilenetv3s-{time.strftime('%Y%m%d')}",
        "architecture": "MobileNetV3-Small (ImageNet, convolutions gelées) + tête 576→256→classes",
        "classes": classes,
        "taille": TAILLE,
        "moyenne": MOYENNE,
        "ecart_type": ECART,
        "source_donnees": jeu["source"],
        "demo": jeu["demo"],
        "donnees": stats,
        "augmentation": f"{PASSAGES} versions augmentées par image (fond, rotation, symétrie, luminosité, contraste)",
        "metriques_test": metriques,
        "duree_entrainement_s": round(time.time() - debut),
    }
    (SORTIE / f"{jeu['nom']}.json").write_text(json.dumps(fiche, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Modèle exporté : {chemin_onnx} ({chemin_onnx.stat().st_size / 1e6:.1f} Mo)")


if __name__ == "__main__":
    main()
