"""Configuration globale (pydantic-settings), chargée depuis les variables d'environnement et backend/.env."""

import os
import secrets
from functools import cached_property
from pathlib import Path

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from src.constants import Environment

BASE_DIR = Path(__file__).resolve().parent.parent  # backend/


def _split_csv(valeur: str) -> list[str]:
    return [v.strip() for v in (valeur or "").split(",") if v.strip()]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=True,
    )

    ENVIRONMENT: Environment = Environment.DEVELOPMENT
    APP_VERSION: str = "1.0"
    LOG_LEVEL: str = "INFO"

    # --- Base de données
    DATABASE_URL: str
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 10
    DB_POOL_RECYCLE: int = 1800
    # Applique `alembic upgrade head` au démarrage (par défaut : oui hors production)
    DB_AUTO_MIGRATE: bool | None = None

    # --- Sécurité / JWT
    JWT_SECRET_KEY: SecretStr | None = None
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 1440

    # --- HTTP
    ALLOWED_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"
    ENABLE_TRYCLOUDFLARE_CORS: bool = True  # ignoré en production
    TRUSTED_PROXIES: str = "127.0.0.1,::1"
    # À activer UNIQUEMENT si le trafic arrive exclusivement via Cloudflare (tunnel / proxy orange)
    TRUST_CF_CONNECTING_IP: bool = False
    SERVE_FRONTEND: bool | None = None  # par défaut : oui en production si frontend/dist existe
    FRONTEND_DIST_DIR: Path = BASE_DIR.parent / "frontend" / "dist"

    # --- Intégrations
    GOOGLE_CLIENT_ID: str = ""
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: SecretStr = SecretStr("")
    SMTP_FROM: str = ""
    SMTP_STARTTLS: bool = True

    # --- Stockage (chemins relatifs résolus depuis le dossier de travail = backend/)
    UPLOADS_DIR: str = "uploads"
    LOGS_DIR: Path = BASE_DIR / "logs"
    MAX_UPLOAD_MB: int = 100
    # Plafonds globaux par IP cliente et par minute (0 = désactivé). Les routes sensibles ont en plus leurs limites propres.
    API_RATE_LIMIT_LECTURE_PAR_MIN: int = 1200
    API_RATE_LIMIT_ECRITURE_PAR_MIN: int = 240
    # Taille maximale d'un corps de requête hors envoi de fichiers audio (Ko)
    MAX_CORPS_JSON_KB: int = 256

    # --- Tâches de fond
    YOUTUBE_SCANNER_ENABLED: bool = True
    YOUTUBE_SCAN_INTERVAL_SECONDS: int = 900
    MAINTENANCE_INTERVAL_SECONDS: int = 3600

    @field_validator("DATABASE_URL")
    @classmethod
    def _exiger_mysql(cls, v: str) -> str:
        # TrackDeck ne supporte que MySQL (types, verrous et migrations historiques spécifiques)
        if not v.startswith("mysql+pymysql://"):
            raise ValueError("DATABASE_URL doit être une URL MySQL : mysql+pymysql://user:mdp@hote:port/base")
        return v

    @field_validator("ENVIRONMENT", mode="before")
    @classmethod
    def _normaliser_env(cls, v):
        if isinstance(v, Environment):
            return v
        return str(v or "development").strip().lower()

    @model_validator(mode="after")
    def _verifier_production(self):
        if self.is_production:
            secret = self.JWT_SECRET_KEY.get_secret_value() if self.JWT_SECRET_KEY else ""
            if len(secret.strip()) < 32:
                raise ValueError(
                    "JWT_SECRET_KEY (>= 32 caractères aléatoires) est obligatoire en production. "
                    'Générez-en une : python -c "import secrets; print(secrets.token_hex(48))"'
                )
            if "*" in _split_csv(self.ALLOWED_ORIGINS):
                raise ValueError("ALLOWED_ORIGINS='*' est interdit en production.")
        return self

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.is_production

    @property
    def is_debug(self) -> bool:
        return self.ENVIRONMENT.is_debug

    @property
    def allowed_origins(self) -> list[str]:
        return _split_csv(self.ALLOWED_ORIGINS)

    @property
    def trusted_proxies(self) -> set[str]:
        return set(_split_csv(self.TRUSTED_PROXIES))

    @property
    def auto_migrate(self) -> bool:
        if self.DB_AUTO_MIGRATE is None:
            return not self.is_production
        return self.DB_AUTO_MIGRATE

    @property
    def serve_frontend(self) -> bool:
        actif = self.is_production if self.SERVE_FRONTEND is None else self.SERVE_FRONTEND
        return actif and (self.FRONTEND_DIST_DIR / "index.html").is_file()

    @property
    def smtp_configure(self) -> bool:
        return bool(self.SMTP_HOST and self.SMTP_USER and self.SMTP_PASSWORD.get_secret_value())

    @property
    def plafond_requete_upload_octets(self) -> int:
        # Fichier + 5 Mo d'enveloppe multipart (champs de formulaire)
        return self.MAX_UPLOAD_MB * 1024 * 1024 + 5 * 1024 * 1024

    @cached_property
    def jwt_secret(self) -> str:
        secret = (self.JWT_SECRET_KEY.get_secret_value() if self.JWT_SECRET_KEY else "").strip()
        if len(secret) >= 32:
            return secret
        # Développement uniquement (la production refuse de démarrer sans clé) :
        # clé persistée localement pour ne pas invalider les sessions à chaque redémarrage.
        chemin = BASE_DIR / ".jwt_secret"
        try:
            contenu = chemin.read_text(encoding="utf-8").strip()
            if len(contenu) >= 32:
                return contenu
        except OSError:
            pass
        nouveau = secrets.token_hex(48)
        try:
            chemin.write_text(nouveau, encoding="utf-8")
            os.chmod(chemin, 0o600)
        except OSError:
            pass
        return nouveau


settings = Settings()

# Raccourcis historiques utilisés par les modules métier
IS_PRODUCTION = settings.is_production
GOOGLE_CLIENT_ID = settings.GOOGLE_CLIENT_ID.strip()
TRUSTED_PROXIES = settings.trusted_proxies
SECRET_KEY = settings.jwt_secret
ALGORITHM = settings.JWT_ALGORITHM
MAX_UPLOAD_BYTES = settings.MAX_UPLOAD_MB * 1024 * 1024

DOSSIER_UPLOADS = settings.UPLOADS_DIR
DOSSIER_PREVIEWS = os.path.join(DOSSIER_UPLOADS, "previews")
DOSSIER_FINGERPRINTS = os.path.join(DOSSIER_UPLOADS, "fingerprints")
DOSSIER_LOGS = str(settings.LOGS_DIR)


def preparer_dossiers_stockage() -> None:
    for dossier in (DOSSIER_UPLOADS, DOSSIER_PREVIEWS, DOSSIER_FINGERPRINTS, DOSSIER_LOGS):
        os.makedirs(dossier, exist_ok=True)


def app_configs() -> dict:
    """Paramètres FastAPI : documentation OpenAPI masquée en production."""
    configs: dict = {
        "title": "TrackDeck API",
        "version": settings.APP_VERSION,
        "description": "Plateforme d'échanges audio sécurisés, de messagerie éphémère et de livraisons certifiées.",
    }
    if not settings.ENVIRONMENT.is_debug:
        configs.update(openapi_url=None, docs_url=None, redoc_url=None)
    return configs
