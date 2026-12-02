"""Exporte les textes à lire des modules de formation (JSON) pour scripts/generer_audio_formation.ps1."""

import json
import sys

from app.pilotage.formation_contenu import MODULES


def textes() -> list[dict]:
    sortie = []
    for m in MODULES:
        francais = " ".join(
            [m["titre"]["fr"] + ".", m["resume"]] + [f"{s['titre']}. {s['texte']}" for s in m["sections"]]
        )
        sortie.append({"fichier": f"{m['code']}-fr.wav", "texte": francais})
        local = m["resume_local"]
        sortie.append({"fichier": f"{m['code']}-{local['langue']}.wav", "texte": local["texte"]})
    return sortie


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(textes(), ensure_ascii=False))
