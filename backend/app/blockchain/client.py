"""Accès au réseau blockchain avec web3.py : connexion, déploiement des contrats, envoi de transactions.

- Réseau local (Hardhat) : le compte de service est le compte 0 déverrouillé du nœud (aucune clé à gérer).
- Testnet (Polygon Amoy) : la clé du compte de service vient de BLOCKCHAIN_PRIVATE_KEY (jamais du dépôt).
- Les nœuds validateurs ont chacun un compte ; leur clé est chiffrée au repos et sert à signer localement.
"""

import hashlib
import json
from functools import lru_cache
from pathlib import Path

from eth_account import Account
from web3 import Web3
from web3.contract import Contract

from app.core.config import parametres

DOSSIER_CONTRATS = Path(__file__).parent / "contrats"
NOMS = ("Gouvernance", "LotRegistry", "Sequestre", "CertificatNFT")


class BlockchainIndisponible(Exception):
    pass


@lru_cache
def artefact(nom: str) -> dict:
    return json.loads((DOSSIER_CONTRATS / f"{nom}.json").read_text(encoding="utf-8"))


@lru_cache
def empreinte_code(nom: str) -> str:
    return hashlib.sha256(artefact(nom)["bytecode"].encode()).hexdigest()


def octets32(hex_ou_octets: str | bytes) -> bytes:
    if isinstance(hex_ou_octets, bytes):
        return hex_ou_octets.rjust(32, b"\0")
    return bytes.fromhex(hex_ou_octets.removeprefix("0x")).rjust(32, b"\0")


def identifiant_lot(code: str) -> bytes:
    """Identifiant du lot sur la chaîne : keccak256 du code (le code lui-même n'est pas écrit)."""
    return Web3.keccak(text=code)


class Client:
    def __init__(self, url: str | None = None, cle_privee: str | None = None):
        p = parametres()
        self.url = url or p.blockchain_rpc_url
        self.reseau = p.blockchain_network
        self.w3 = Web3(Web3.HTTPProvider(self.url, request_kwargs={"timeout": 20}))
        cle = cle_privee if cle_privee is not None else p.blockchain_private_key
        self.compte = Account.from_key(cle) if cle else None
        self._chain_id: int | None = None

    def disponible(self) -> bool:
        try:
            return self.w3.is_connected()
        except Exception:  # noqa: BLE001 — tout échec réseau signifie « indisponible »
            return False

    def exiger(self) -> None:
        if not self.disponible():
            raise BlockchainIndisponible(f"Nœud blockchain injoignable ({self.url})")

    @property
    def chain_id(self) -> int:
        # L'identifiant de chaîne ne change pas pour une URL donnée : on évite un aller-retour par appel
        if self._chain_id is None:
            self._chain_id = self.w3.eth.chain_id
        return self._chain_id

    @property
    def adresse_service(self) -> str:
        return self.compte.address if self.compte else self.w3.eth.accounts[0]

    def contrat(self, nom: str, adresse: str) -> Contract:
        return self.w3.eth.contract(address=Web3.to_checksum_address(adresse), abi=artefact(nom)["abi"])

    def code_present(self, adresse: str) -> bool:
        return len(self.w3.eth.get_code(Web3.to_checksum_address(adresse))) > 0

    def _envoyer(self, construction, cle_privee: str | None = None, valeur: int = 0) -> dict:
        """Envoie une transaction (appel de fonction ou déploiement) et attend son reçu."""
        if cle_privee or self.compte:
            compte = Account.from_key(cle_privee) if cle_privee else self.compte
            tx = construction.build_transaction(
                {
                    "from": compte.address,
                    "nonce": self.w3.eth.get_transaction_count(compte.address, "pending"),
                    "chainId": self.chain_id,
                    "value": valeur,
                }
            )
            signee = compte.sign_transaction(tx)
            tx_hash = self.w3.eth.send_raw_transaction(signee.raw_transaction)
        else:
            tx_hash = construction.transact({"from": self.adresse_service, "value": valeur})
        recu = self.w3.eth.wait_for_transaction_receipt(tx_hash, timeout=120)
        if recu["status"] != 1:
            raise RuntimeError(f"Transaction annulée par le contrat : {tx_hash.hex()}")
        return recu

    def transaction(self, fonction, cle_privee: str | None = None, valeur: int = 0) -> dict:
        return self._envoyer(fonction, cle_privee, valeur)

    def deployer(self, nom: str, *args) -> tuple[str, str]:
        a = artefact(nom)
        fabrique = self.w3.eth.contract(abi=a["abi"], bytecode=a["bytecode"])
        recu = self._envoyer(fabrique.constructor(*args))
        return recu["contractAddress"], "0x" + recu["transactionHash"].hex().removeprefix("0x")

    def horodatage_bloc(self, numero: int) -> int:
        return self.w3.eth.get_block(numero)["timestamp"]

    def financer(self, adresse: str, eth: float) -> None:
        """Réseau local uniquement : verse des fonds de test à un compte (frais de transaction des validateurs)."""
        valeur = Web3.to_wei(eth, "ether")
        if self.compte:
            tx = {
                "to": Web3.to_checksum_address(adresse),
                "value": valeur,
                "gas": 21_000,
                "gasPrice": self.w3.eth.gas_price,
                "nonce": self.w3.eth.get_transaction_count(self.compte.address, "pending"),
                "chainId": self.chain_id,
            }
            tx_hash = self.w3.eth.send_raw_transaction(self.compte.sign_transaction(tx).raw_transaction)
        else:
            tx_hash = self.w3.eth.send_transaction(
                {"from": self.adresse_service, "to": Web3.to_checksum_address(adresse), "value": valeur}
            )
        self.w3.eth.wait_for_transaction_receipt(tx_hash, timeout=60)


def hex_tx(valeur) -> str:
    texte = valeur.hex() if hasattr(valeur, "hex") else str(valeur)
    return "0x" + texte.removeprefix("0x")


@lru_cache(maxsize=4)
def _client_pour(url: str, cle: str) -> Client:
    return Client(url, cle)


def client_partage() -> Client:
    """Client réutilisé entre les requêtes (connexion HTTP gardée ouverte) ; un par URL configurée."""
    p = parametres()
    return _client_pour(p.blockchain_rpc_url, p.blockchain_private_key)
