"""Formule 1 : chaînage cryptographique des événements.

H_0 = SHA-256("GENESIS")
H_n = SHA-256( JSON_canonique(événement_n) || H_(n-1) )

Conventions (SPEC §5.1) :
- JSON canonique = RFC 8785 (clés triées, aucun espace, UTF-8) ;
- "||" = concaténation des octets du JSON canonique et de H_(n-1) écrit en hexadécimal minuscule (ASCII).
"""

import hashlib
from collections.abc import Sequence

import rfc8785

H_0: str = hashlib.sha256(b"GENESIS").hexdigest()


def json_canonique(evenement: dict) -> bytes:
    return rfc8785.dumps(evenement)


def hash_evenement(evenement: dict, hash_precedent: str) -> str:
    """Calcule H_n à partir de l'événement n et de H_(n-1)."""
    donnees = json_canonique(evenement) + hash_precedent.encode("ascii")
    return hashlib.sha256(donnees).hexdigest()


def chainer(evenements: Sequence[dict]) -> list[str]:
    """Renvoie [H_1, ..., H_n] pour une suite d'événements (H_0 implicite)."""
    hashes: list[str] = []
    precedent = H_0
    for evt in evenements:
        precedent = hash_evenement(evt, precedent)
        hashes.append(precedent)
    return hashes


def premier_ecart(evenements: Sequence[dict], hashes_attendus: Sequence[str]) -> int | None:
    """Indice (0-based) du premier événement dont le hash recalculé diffère, ou None si tout concorde."""
    recalcules = chainer(evenements)
    if len(recalcules) != len(hashes_attendus):
        return min(len(recalcules), len(hashes_attendus))
    for i, (a, b) in enumerate(zip(recalcules, hashes_attendus, strict=True)):
        if a != b:
            return i
    return None
