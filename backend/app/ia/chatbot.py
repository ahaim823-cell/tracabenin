"""Chatbot multilingue (A7.e1) et assistant acheteur (A7.e2).

- Base de connaissances : connaissances.json (FAQ normes, prix, démarches), questions en fr/en (+ fon/yo pour 20).
- Recherche par similarité TF-IDF (implémentée ici, sans dépendance lourde) : vecteurs de mots et de trigrammes
  de caractères (robustes aux fautes et aux accents), similarité cosinus ; en dessous du seuil, le bot dit qu'il
  ne sait pas plutôt que d'inventer.
- Réponse dans la langue demandée si elle existe ; sinon en français, en le signalant.
- Assistant acheteur : un code de lot (TB-…) dans la question → réponse construite à partir des données publiques
  du lot (origine, parcours, vérification), jamais inventée.
- LLM externe : [OPTION] non activée (aucune donnée n'est envoyée hors du serveur).
"""

import json
import math
import re
import unicodedata
from collections import Counter
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modeles import Lot

CHEMIN = Path(__file__).resolve().parent / "connaissances.json"
SEUIL = 0.35  # mesuré : vraies questions ≥ 0,5 ; questions hors sujet ≤ 0,30
MOTIF_LOT = re.compile(r"\bTB-[A-Z]{3}-\d{4}-[A-Z0-9]{6}\b", re.IGNORECASE)
LANGUES = ("fr", "en", "fon", "yo")
NE_SAIS_PAS = {
    "fr": "Je n'ai pas trouvé de réponse fiable. Reformulez, ou contactez votre coopérative.",
    "en": "I could not find a reliable answer. Please rephrase, or contact your cooperative.",
    "fon": "Un mɔ xósin ɖagbe ɖé ǎ. Ðɔ ɖó ali ɖevo mɛ, alǒ ylɔ́ kooperativu towe.",
    "yo": "Mi ò rí ìdáhùn tó dájú. Tún ìbéèrè náà sọ, tàbí kàn sí ẹgbẹ́ alájọṣepọ̀ rẹ.",
}
NOMS_FILIERE = {
    "anacarde": "anacarde (noix de cajou)",
    "ananas": "ananas",
    "soja": "soja",
    "karite": "karité",
}
ETAPES_FR = {
    "recolte": "récolte", "collecte": "collecte", "sechage": "séchage", "stockage": "stockage",
    "transformation": "transformation", "conditionnement": "conditionnement", "transport": "transport",
    "douane": "douane", "export": "export", "livraison": "livraison", "transfert": "transfert",
}  # fmt: skip


def normaliser(texte: str) -> str:
    sans_accents = unicodedata.normalize("NFKD", texte.lower())
    sans_accents = "".join(c for c in sans_accents if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9ɛɔɖ ]+", " ", sans_accents)


def termes(texte: str) -> Counter:
    """Mots (≥ 2 lettres) + trigrammes de caractères de chaque mot entouré d'espaces."""
    mots = [m for m in normaliser(texte).split() if len(m) >= 2]
    sac = Counter(mots)
    for m in mots:
        borde = f" {m} "
        sac.update(borde[i : i + 3] for i in range(len(borde) - 2))
    return sac


class Index:
    """Index TF-IDF des questions : idf = ln((1 + N) / (1 + df)) + 1 ; vecteurs normalisés (cosinus)."""

    def __init__(self, documents: list[tuple[str, str]]):
        self.ids = [i for i, _ in documents]
        sacs = [termes(t) for _, t in documents]
        n = len(sacs)
        df = Counter(t for sac in sacs for t in sac)
        self.idf = {t: math.log((1 + n) / (1 + d)) + 1 for t, d in df.items()}
        self.vecteurs = [self._vecteur(sac) for sac in sacs]

    def _vecteur(self, sac: Counter) -> dict[str, float]:
        v = {t: (1 + math.log(f)) * self.idf[t] for t, f in sac.items() if t in self.idf}
        norme = math.sqrt(sum(x * x for x in v.values())) or 1.0
        return {t: x / norme for t, x in v.items()}

    def chercher(self, texte: str) -> list[tuple[str, float]]:
        q = self._vecteur(termes(texte))
        meilleurs: dict[str, float] = {}
        for ident, v in zip(self.ids, self.vecteurs, strict=True):
            s = sum(x * v.get(t, 0.0) for t, x in q.items())
            meilleurs[ident] = max(meilleurs.get(ident, 0.0), s)
        return sorted(meilleurs.items(), key=lambda x: -x[1])


@lru_cache
def base() -> dict:
    return json.loads(CHEMIN.read_text(encoding="utf-8"))


@lru_cache
def index() -> Index:
    docs = []
    for e in base()["entrees"]:
        for langue in LANGUES:
            docs += [(e["id"], q) for q in e["questions"].get(langue, [])]
    return Index(docs)


def repondre_faq(question: str, langue: str) -> dict:
    resultats = index().chercher(question)
    entrees = {e["id"]: e for e in base()["entrees"]}
    ident, score = resultats[0] if resultats else (None, 0.0)
    suggestions = [entrees[i]["questions"]["fr"][0] for i, s in resultats[1:4] if s >= SEUIL / 2]
    if ident is None or score < SEUIL:
        return {"type": "inconnu", "reponse": NE_SAIS_PAS.get(langue, NE_SAIS_PAS["fr"]), "langue": langue,
                "score": round(score, 3), "suggestions": suggestions}  # fmt: skip
    entree = entrees[ident]
    reponses = entree["reponses"]
    langue_reponse = langue if langue in reponses else "fr"
    return {
        "type": "faq",
        "id": ident,
        "categorie": entree["categorie"],
        "reponse": reponses[langue_reponse],
        "langue": langue_reponse,
        "traduction_indisponible": langue_reponse != langue,
        "traduction_a_valider": langue_reponse in ("fon", "yo"),
        "score": round(score, 3),
        "suggestions": suggestions,
    }


def _date(iso: str) -> str:
    return datetime.fromisoformat(iso).strftime("%d/%m/%Y")


def repondre_lot(session: Session, code: str, langue: str) -> dict:
    """Assistant acheteur : « d'où vient ce produit ? » à partir des seules données publiques du lot."""
    from app.blockchain.service import verifier_lot
    from app.services.scan import histoire

    lot = session.scalar(select(Lot).where(Lot.code == code.upper()))
    if lot is None:
        return {"type": "lot_inconnu", "langue": "fr",
                "reponse": f"Aucun lot ne porte le code {code.upper()}. Vérifiez le code imprimé sur l'étiquette."}  # fmt: skip
    h = histoire(session, lot)
    producteurs = ", ".join(p["nom"] for p in h["producteurs"]) or "producteur non renseigné"
    communes = ", ".join(h["communes"])
    phrases = [
        f"Le lot {h['code']} est un lot de {NOMS_FILIERE.get(h['filiere'], h['filiere'])} de "
        f"{h['quantite_kg']:g} kg" + (f", grade {h['grade']}" if h["grade"] else "") + ".",
        f"Il provient de {h['nb_parcelles']} parcelle(s) à {communes}, cultivée(s) par {producteurs}"
        + (f", récolté le {_date(h['date_recolte'])}" if h["date_recolte"] else "")
        + ".",
    ]
    etapes = [p for p in h["parcours"] if p["type"] in ETAPES_FR]
    if etapes:
        resume = " → ".join(f"{ETAPES_FR[p['type']]} ({p['commune'] or p['acteur']})" for p in etapes[:8])
        phrases.append(f"Parcours : {resume}.")
    try:
        v = verifier_lot(session, lot)
        statut = v.get("statut")
    except Exception:  # noqa: BLE001 : la blockchain peut être injoignable, la réponse reste utile
        statut = "indisponible"
    libelles = {
        "verifie": "l'historique est intact : il correspond à l'empreinte enregistrée sur la blockchain",
        "partiel": "l'historique est intact jusqu'au dernier ancrage blockchain ; les étapes suivantes attendent leur ancrage",
        "non_ancre": "le lot n'est pas encore ancré sur la blockchain",
        "non_conforme": "ATTENTION : l'historique ne correspond plus à l'empreinte enregistrée sur la blockchain",
        "indisponible": "la blockchain est momentanément injoignable",
    }
    phrases.append(f"Vérification : {libelles.get(statut, statut)}.")
    if h["statut"] == "rappele":
        phrases.append("Ce lot a fait l'objet d'un RAPPEL : ne le consommez pas.")
    return {
        "type": "lot",
        "code": h["code"],
        "reponse": " ".join(phrases),
        "langue": "fr",
        "traduction_indisponible": langue != "fr",
        "verification": statut,
        "lien": f"/scan/{h['code']}",
    }


def repondre(session: Session, question: str, langue: str = "fr") -> dict:
    langue = langue if langue in LANGUES else "fr"
    code = MOTIF_LOT.search(question)
    if code:
        return repondre_lot(session, code.group(0), langue)
    return repondre_faq(question, langue)
