"""Arbre de Merkle des événements d'un lot : prouver UN événement sans révéler les autres (A6.8).

Conventions (docs/FORMULES.md) :
- feuille_i = SHA-256( JSON_canonique(événement_i) )  (même JSON canonique RFC 8785 que le chaînage) ;
- nœud parent = SHA-256( gauche ‖ droite ) sur les 32 octets bruts de chaque enfant ;
- un niveau de taille impaire duplique son dernier élément ;
- racine d'un arbre à une feuille = la feuille ; liste vide : erreur.
La racine des événements 1..n est ancrée sur la chaîne avec H_n.
"""

import hashlib
from collections.abc import Sequence

from app.formules.chainage import json_canonique


def feuille(evenement: dict) -> str:
    return hashlib.sha256(json_canonique(evenement)).hexdigest()


def _parent(gauche: str, droite: str) -> str:
    return hashlib.sha256(bytes.fromhex(gauche) + bytes.fromhex(droite)).hexdigest()


def _niveau_suivant(niveau: list[str]) -> list[str]:
    if len(niveau) % 2:
        niveau = [*niveau, niveau[-1]]
    return [_parent(niveau[i], niveau[i + 1]) for i in range(0, len(niveau), 2)]


def racine(feuilles: Sequence[str]) -> str:
    if not feuilles:
        raise ValueError("aucune feuille")
    niveau = list(feuilles)
    while len(niveau) > 1:
        niveau = _niveau_suivant(niveau)
    return niveau[0]


def preuve(feuilles: Sequence[str], index: int) -> list[dict]:
    """Chemin de la feuille `index` à la racine : liste de {hash, position} (position du frère)."""
    if not 0 <= index < len(feuilles):
        raise IndexError("index hors de l'arbre")
    chemin: list[dict] = []
    niveau = list(feuilles)
    while len(niveau) > 1:
        if len(niveau) % 2:
            niveau = [*niveau, niveau[-1]]
        frere = index ^ 1
        chemin.append({"hash": niveau[frere], "position": "gauche" if frere < index else "droite"})
        niveau = [_parent(niveau[i], niveau[i + 1]) for i in range(0, len(niveau), 2)]
        index //= 2
    return chemin


def verifier(feuille_hex: str, chemin: Sequence[dict], racine_attendue: str) -> bool:
    courant = feuille_hex
    try:
        for etape in chemin:
            if etape["position"] == "gauche":
                courant = _parent(etape["hash"], courant)
            elif etape["position"] == "droite":
                courant = _parent(courant, etape["hash"])
            else:
                return False
    except (KeyError, ValueError):
        return False
    return courant == racine_attendue
