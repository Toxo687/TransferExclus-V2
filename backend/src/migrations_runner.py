"""Application programmatique des migrations Alembic (démarrage en dev, CLI en prod)."""

import logging

from alembic import command
from alembic.config import Config

from src.config import BASE_DIR, settings

logger = logging.getLogger(__name__)


def alembic_config() -> Config:
    cfg = Config(str(BASE_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BASE_DIR / "alembic"))
    cfg.attributes["configure_logger"] = False
    return cfg


def appliquer_migrations() -> None:
    logger.info("Application des migrations Alembic (upgrade head) sur %s", settings.ENVIRONMENT.value)
    command.upgrade(alembic_config(), "head")
