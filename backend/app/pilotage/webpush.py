"""Web Push réel (A14.1), sans dépendance externe : chiffrement du message (RFC 8291, aes128gcm, RFC 8188)
et authentification du serveur auprès du service push du navigateur (VAPID, RFC 8292).

Le navigateur fournit à l'abonnement : `endpoint` (URL du service push, ex. FCM ou Mozilla), `p256dh` (sa clé
publique ECDH P-256) et `auth` (secret de 16 octets). Seul ce navigateur peut déchiffrer le message.
"""

import base64
import json
import os
import struct
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

import jwt
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from sqlalchemy.orm import Session

from app.core.config import parametres
from app.core.securite import chiffrer, dechiffrer

TAILLE_ENREGISTREMENT = 4096


def b64url(donnees: bytes) -> str:
    return base64.urlsafe_b64encode(donnees).rstrip(b"=").decode()


def b64url_decoder(texte: str) -> bytes:
    return base64.urlsafe_b64decode(texte + "=" * (-len(texte) % 4))


def _publique_brute(cle: ec.EllipticCurvePublicKey) -> bytes:
    """Point non compressé (65 octets : 0x04 || X || Y), format attendu par les navigateurs."""
    return cle.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def _hkdf(sel: bytes, ikm: bytes, info: bytes, longueur: int) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=longueur, salt=sel, info=info).derive(ikm)


def chiffrer_message(
    contenu: bytes,
    p256dh: str,
    auth: str,
    *,
    cle_ephemere: ec.EllipticCurvePrivateKey | None = None,
    sel: bytes | None = None,
) -> bytes:
    """Corps chiffré « aes128gcm » (RFC 8291 §3.4) : en-tête (sel, taille, clé publique éphémère) + données.

    `cle_ephemere` et `sel` ne sont fixés que par les tests (vecteur de la RFC 8291) ; sinon aléatoires."""
    publique_ua = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), b64url_decoder(p256dh))
    secret_auth = b64url_decoder(auth)
    cle_as = cle_ephemere or ec.generate_private_key(ec.SECP256R1())
    publique_as = _publique_brute(cle_as.public_key())
    sel = sel or os.urandom(16)

    secret_ecdh = cle_as.exchange(ec.ECDH(), publique_ua)
    # IKM = HKDF(auth, ecdh, "WebPush: info" || 0x00 || clé UA || clé AS, 32)
    info_cle = b"WebPush: info\x00" + b64url_decoder(p256dh) + publique_as
    ikm = _hkdf(secret_auth, secret_ecdh, info_cle, 32)
    cek = _hkdf(sel, ikm, b"Content-Encoding: aes128gcm\x00", 16)
    nonce = _hkdf(sel, ikm, b"Content-Encoding: nonce\x00", 12)
    # Un seul enregistrement : contenu || 0x02 (délimiteur du dernier enregistrement)
    if len(contenu) + 1 + 16 > TAILLE_ENREGISTREMENT:
        raise ValueError("message trop long pour un seul enregistrement Web Push")
    chiffre = AESGCM(cek).encrypt(nonce, contenu + b"\x02", None)
    entete = sel + struct.pack("!I", TAILLE_ENREGISTREMENT) + bytes([len(publique_as)]) + publique_as
    return entete + chiffre


def dechiffrer_message(corps: bytes, cle_ua: ec.EllipticCurvePrivateKey, auth: str) -> bytes:
    """Opération inverse, côté navigateur. Sert aux tests (et à un service push factice local)."""
    sel, idlen = corps[:16], corps[20]
    publique_as = corps[21 : 21 + idlen]
    chiffre = corps[21 + idlen :]
    cle_as = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), publique_as)
    secret_ecdh = cle_ua.exchange(ec.ECDH(), cle_as)
    info_cle = b"WebPush: info\x00" + _publique_brute(cle_ua.public_key()) + publique_as
    ikm = _hkdf(b64url_decoder(auth), secret_ecdh, info_cle, 32)
    cek = _hkdf(sel, ikm, b"Content-Encoding: aes128gcm\x00", 16)
    nonce = _hkdf(sel, ikm, b"Content-Encoding: nonce\x00", 12)
    clair = AESGCM(cek).decrypt(nonce, chiffre, None)
    return clair.rstrip(b"\x00")[:-1]  # retire le bourrage éventuel puis le délimiteur 0x02


# --- Clés VAPID -------------------------------------------------------------------------------------------


def _cle_depuis_brut(brut: bytes) -> ec.EllipticCurvePrivateKey:
    return ec.derive_private_key(int.from_bytes(brut, "big"), ec.SECP256R1())


def cle_vapid(session: Session) -> ec.EllipticCurvePrivateKey:
    """Clé du serveur : variable d'environnement, sinon générée une fois et conservée chiffrée en base."""
    from app.modeles import Parametre

    configuree = parametres().vapid_cle_privee
    if configuree:
        return _cle_depuis_brut(b64url_decoder(configuree))
    p = session.get(Parametre, "vapid")
    if p is not None and isinstance(p.valeur, dict) and p.valeur.get("cle_chiffree"):
        return _cle_depuis_brut(b64url_decoder(dechiffrer(p.valeur["cle_chiffree"])))
    cle = ec.generate_private_key(ec.SECP256R1())
    brut = cle.private_numbers().private_value.to_bytes(32, "big")
    session.merge(
        Parametre(
            cle="vapid",
            valeur={"cle_chiffree": chiffrer(b64url(brut))},
            description="Clé privée VAPID (Web Push), chiffrée au repos",
        )
    )
    session.flush()
    return cle


def cle_publique_vapid(session: Session) -> str:
    """Clé publique à donner au navigateur (applicationServerKey)."""
    return b64url(_publique_brute(cle_vapid(session).public_key()))


def entete_vapid(session: Session, endpoint: str, maintenant: float | None = None) -> str:
    """En-tête Authorization « vapid t=<JWT ES256>, k=<clé publique> » (RFC 8292)."""
    morceaux = urlsplit(endpoint)
    cle = cle_vapid(session)
    jeton = jwt.encode(
        {
            "aud": f"{morceaux.scheme}://{morceaux.netloc}",
            "exp": int((maintenant or time.time()) + 12 * 3600),
            "sub": parametres().vapid_contact,
        },
        cle,
        algorithm="ES256",
    )
    return f"vapid t={jeton}, k={b64url(_publique_brute(cle.public_key()))}"


def envoyer(session: Session, endpoint: str, p256dh: str, auth: str, charge: dict, delai_s: float = 5) -> int:
    """Envoie le message chiffré au service push ; renvoie le code HTTP (201 = accepté).

    Lève urllib.error.URLError si le service est injoignable (ex. machine hors ligne)."""
    corps = chiffrer_message(json.dumps(charge, ensure_ascii=False).encode(), p256dh, auth)
    requete = urllib.request.Request(
        endpoint,
        data=corps,
        method="POST",
        headers={
            "Authorization": entete_vapid(session, endpoint),
            "Content-Encoding": "aes128gcm",
            "Content-Type": "application/octet-stream",
            "TTL": "86400",
            "Urgency": "normal",
        },
    )
    try:
        with urllib.request.urlopen(requete, timeout=delai_s) as r:  # noqa: S310 (URL fournie par le navigateur)
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
