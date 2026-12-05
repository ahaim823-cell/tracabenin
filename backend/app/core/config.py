"""Configuration de l'application, lue depuis les variables d'environnement (.env)."""

from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Le fichier .env est à la racine du dépôt (un niveau au-dessus de backend/)
RACINE = Path(__file__).resolve().parents[3]


class Parametres(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(RACINE / ".env", ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    environnement: str = "dev"
    database_url: str = "postgresql+psycopg://tracabenin:changeme@localhost:5432/tracabenin"
    database_url_test: str = "postgresql+psycopg://tracabenin:changeme@localhost:5432/tracabenin_test"

    jwt_secret: str = "changeme-long-random-string"
    jwt_expire_minutes: int = 60
    refresh_expire_jours: int = 30
    chiffrement_cle: str = ""

    admin_telephone: str = "+22990000000"
    seed_on_start: bool = False

    frontend_url: str = "http://localhost:5173"
    backend_url: str = "http://localhost:8000"

    blockchain_rpc_url: str = "http://hardhat:8545"
    blockchain_network: str = "local"
    # Clé du compte de service (testnet). Vide en local : le compte 0 déverrouillé du nœud Hardhat est utilisé.
    blockchain_private_key: str = ""
    # Ancrage automatique en arrière-plan (désactivé dans les tests, qui déclenchent la file eux-mêmes)
    blockchain_actif: bool = True
    blockchain_quorum: int = 2
    # Fonds (en ETH du réseau local) versés à chaque nœud validateur pour payer ses transactions
    blockchain_fonds_noeud_eth: float = 10.0

    mobile_money_mode: str = "simulated"
    # Secret partagé avec l'opérateur de paiement pour signer les notifications (webhook HMAC-SHA256)
    paiement_webhook_secret: str = "changeme-secret-webhook-paiement"
    # Web Push (VAPID) : clé privée P-256 en base64 url-safe (32 octets). Vide : générée au premier usage et
    # conservée chiffrée en base (paramètre « vapid »).
    vapid_cle_privee: str = ""
    vapid_contact: str = "mailto:contact@tracabenin.example"
    # P7 : passerelle USSD/SMS d'un opérateur (SIMULÉ). Vide : l'entrée passerelle est fermée, seul le
    # simulateur intégré (utilisateur connecté) fonctionne.
    ussd_secret_passerelle: str = ""
    # P7 : jeton exigé pour lire /metriques (Prometheus « bearer_token »). Vide : lecture libre (réseau interne).
    metriques_jeton: str = ""
    # P7 : dossier des outils PostgreSQL (pg_dump, pg_restore) pour la sauvegarde ; vide : cherchés dans le PATH
    pg_bin: str = ""
    satellite_mode: str = "simulated"
    sms_mode: str = "simulated"

    # Règles OTP (SPEC A1.7, A17.2)
    otp_duree_minutes: int = 5
    otp_essais_max: int = 5
    otp_demandes_max: int = 3  # par numéro
    otp_fenetre_minutes: int = 10

    @field_validator("database_url", "database_url_test")
    @classmethod
    def _pilote_psycopg(cls, url: str) -> str:
        """Les hébergeurs (Render, Neon…) donnent « postgres://… » ou « postgresql://… » : on y ajoute le pilote
        psycopg 3 attendu par SQLAlchemy. Une adresse qui précise déjà son pilote est laissée telle quelle."""
        for prefixe in ("postgres://", "postgresql://"):
            if url.startswith(prefixe):
                return "postgresql+psycopg://" + url[len(prefixe) :]
        return url

    @property
    def sms_simule(self) -> bool:
        return self.sms_mode == "simulated"


@lru_cache
def parametres() -> Parametres:
    return Parametres()
