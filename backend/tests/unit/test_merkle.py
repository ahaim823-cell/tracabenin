"""Preuve de Merkle (A6.8) : valeurs de référence calculées indépendamment avec sha256sum.

Feuilles de test : SHA-256 des chaînes ASCII "a", "b", "c" :
  a = ca978112ca1bbdcafac231b39a23dc4da786eff8147c4e72b9807785afee48bb
  b = 3e23e8160039594a33894f6564e1b1348bbd7a0088d42c4acb73eeaed59c009d
  c = 2e7d2c03a9507ae265ecf5b5356885a53393a2029d241394997265a1a25aefc6
Parents (concaténation des 32 octets bruts, puis SHA-256), calculés avec `xxd -r -p | sha256sum` :
  ab = e5a01fee14e0ed5c48714f22180f25ad8365b53f9779f79dc4a3d7e93963f94a
La racine de [a, b, c] = SHA-256(ab ‖ SHA-256(c ‖ c)).
"""

import hashlib

import pytest

from app.blockchain import merkle
from app.formules.chainage import json_canonique

A = "ca978112ca1bbdcafac231b39a23dc4da786eff8147c4e72b9807785afee48bb"
B = "3e23e8160039594a33894f6564e1b1348bbd7a0088d42c4acb73eeaed59c009d"
C = "2e7d2c03a9507ae265ecf5b5356885a53393a2029d241394997265a1a25aefc6"
AB = "e5a01fee14e0ed5c48714f22180f25ad8365b53f9779f79dc4a3d7e93963f94a"


def h(octets: bytes) -> str:
    return hashlib.sha256(octets).hexdigest()


def test_feuilles_de_reference():
    assert h(b"a") == A and h(b"b") == B and h(b"c") == C


def test_parent_de_reference():
    assert merkle.racine([A, B]) == AB


def test_racine_impaire_duplique_le_dernier():
    cc = h(bytes.fromhex(C) * 2)
    assert merkle.racine([A, B, C]) == h(bytes.fromhex(AB) + bytes.fromhex(cc))


def test_une_seule_feuille_et_liste_vide():
    assert merkle.racine([A]) == A
    with pytest.raises(ValueError):
        merkle.racine([])


def test_feuille_est_le_sha256_du_json_canonique():
    evt = {"type": "recolte", "lot": "TB-ACJ-2026-AAAAAA", "sequence": 1}
    assert merkle.feuille(evt) == h(json_canonique(evt))
    assert json_canonique(evt) == b'{"lot":"TB-ACJ-2026-AAAAAA","sequence":1,"type":"recolte"}'


@pytest.mark.parametrize("n", [1, 2, 3, 5, 8, 13])
def test_toute_feuille_a_une_preuve_valide(n):
    feuilles = [h(str(i).encode()) for i in range(n)]
    r = merkle.racine(feuilles)
    for i in range(n):
        assert merkle.verifier(feuilles[i], merkle.preuve(feuilles, i), r)


def test_preuve_de_c_dans_abc():
    chemin = merkle.preuve([A, B, C], 2)
    # Frère de C : C lui-même (duplication), puis AB à gauche
    assert chemin == [{"hash": C, "position": "droite"}, {"hash": AB, "position": "gauche"}]


def test_preuve_refuse_feuille_ou_chemin_falsifies():
    feuilles = [A, B, C]
    r = merkle.racine(feuilles)
    chemin = merkle.preuve(feuilles, 1)
    assert not merkle.verifier(A, chemin, r)  # mauvaise feuille
    assert not merkle.verifier(B, [{**chemin[0], "position": "droite"}, *chemin[1:]], r)
    assert not merkle.verifier(B, [{"hash": "zz", "position": "gauche"}], r)
    assert not merkle.verifier(B, [{"hash": A, "position": "haut"}], r)
    assert not merkle.verifier(B, [{"position": "gauche"}], r)
    with pytest.raises(IndexError):
        merkle.preuve(feuilles, 3)
