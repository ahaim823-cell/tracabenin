"""Identité décentralisée (DID W3C) et signatures ECDSA des organisations.

- Chaque organisation possède une paire de clés ECDSA P-256 ; la clé privée est chiffrée au repos (Fernet).
- DID = did:tracabenin:<32 premiers caractères hex du SHA-256 de la clé publique (DER)>.
- Le document DID suit le modèle W3C DID Core (verificationMethod JsonWebKey2020).
- Les signatures portent sur le JSON canonique (RFC 8785) du message ; elles sont faites côté serveur
  pour le compte de l'organisation de l'utilisateur authentifié (SPEC §5.8).
"""

import base64
import hashlib

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.securite import chiffrer, dechiffrer
from app.formules.chainage import json_canonique
from app.modeles import DidDocument, Organisation


def _b64url(octets: bytes) -> str:
    return base64.urlsafe_b64encode(octets).rstrip(b"=").decode()


def document_did(did: str, cle_publique: ec.EllipticCurvePublicKey) -> dict:
    nombres = cle_publique.public_numbers()
    jwk = {
        "kty": "EC",
        "crv": "P-256",
        "x": _b64url(nombres.x.to_bytes(32, "big")),
        "y": _b64url(nombres.y.to_bytes(32, "big")),
    }
    methode = f"{did}#cle-1"
    return {
        "@context": ["https://www.w3.org/ns/did/v1", "https://w3id.org/security/suites/jws-2020/v1"],
        "id": did,
        "verificationMethod": [
            {"id": methode, "type": "JsonWebKey2020", "controller": did, "publicKeyJwk": jwk}
        ],
        "authentication": [methode],
        "assertionMethod": [methode],
    }


def creer_did(session: Session, organisation: Organisation) -> DidDocument:
    """Crée (une seule fois) la paire de clés et le DID d'une organisation."""
    existant = session.scalar(select(DidDocument).where(DidDocument.organisation_id == organisation.id))
    if existant:
        return existant
    cle_privee = ec.generate_private_key(ec.SECP256R1())
    publique = cle_privee.public_key()
    der = publique.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    did = f"did:tracabenin:{hashlib.sha256(der).hexdigest()[:32]}"
    doc = document_did(did, publique)
    pem_prive = cle_privee.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()
    enregistrement = DidDocument(
        did=did,
        organisation_id=organisation.id,
        cle_publique=publique.public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        ).decode(),
        cle_privee_chiffree=chiffrer(pem_prive),
        document=doc,
        # Empreinte du document : c'est elle qui sera ancrée sur la blockchain en P2
        hash_document=hashlib.sha256(json_canonique(doc)).hexdigest(),
    )
    session.add(enregistrement)
    organisation.did = did
    session.flush()
    # L'empreinte du document DID est ancrée sur la blockchain (A1.2)
    from app.blockchain.service import mettre_en_file_did

    mettre_en_file_did(session, enregistrement)
    return enregistrement


def did_de(session: Session, organisation: Organisation) -> DidDocument:
    """DID de l'organisation, créé à la demande pour les organisations antérieures à P1."""
    return creer_did(session, organisation)


def signer(session: Session, organisation: Organisation, message: dict) -> str:
    did = did_de(session, organisation)
    cle = serialization.load_pem_private_key(dechiffrer(did.cle_privee_chiffree).encode(), password=None)
    assert isinstance(cle, ec.EllipticCurvePrivateKey)
    return base64.b64encode(cle.sign(json_canonique(message), ec.ECDSA(hashes.SHA256()))).decode()


def verifier_signature(cle_publique_pem: str, message: dict, signature_b64: str) -> bool:
    cle = serialization.load_pem_public_key(cle_publique_pem.encode())
    assert isinstance(cle, ec.EllipticCurvePublicKey)
    try:
        cle.verify(base64.b64decode(signature_b64), json_canonique(message), ec.ECDSA(hashes.SHA256()))
    except (InvalidSignature, ValueError):
        return False
    return True
