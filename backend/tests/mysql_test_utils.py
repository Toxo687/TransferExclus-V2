"""Gestion des bases MySQL jetables utilisées par la suite de tests."""

import os

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, make_url

# Par défaut : la base MySQL de développement lancée par `docker compose -f docker-compose.dev.yml up -d`
URL_TEST_PAR_DEFAUT = "mysql+pymysql://trackdeck:trackdeck_dev@127.0.0.1:3307/trackdeck_test?charset=utf8mb4"


def url_test() -> URL:
    url = make_url(os.environ.get("TEST_DATABASE_URL") or URL_TEST_PAR_DEFAUT)
    if url.get_backend_name() != "mysql":
        raise RuntimeError("TEST_DATABASE_URL doit pointer vers MySQL (mysql+pymysql://...)")
    if not url.database or "test" not in url.database:
        # Garde-fou : les bases de test sont supprimées puis recréées
        raise RuntimeError(f"Nom de base de test refusé ({url.database!r}) : il doit contenir 'test'")
    return url


def url_derivee(suffixe: str) -> URL:
    base = url_test()
    return base.set(database=f"{base.database}_{suffixe}")


def recreer_base(url: URL) -> None:
    """DROP puis CREATE de la base (connexion au serveur sans base sélectionnée)."""
    serveur = create_engine(url.set(database="information_schema"), isolation_level="AUTOCOMMIT")
    try:
        with serveur.connect() as conn:
            conn.execute(text(f"DROP DATABASE IF EXISTS `{url.database}`"))
            conn.execute(text(f"CREATE DATABASE `{url.database}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"))
    finally:
        serveur.dispose()


def supprimer_base(url: URL) -> None:
    serveur = create_engine(url.set(database="information_schema"), isolation_level="AUTOCOMMIT")
    try:
        with serveur.connect() as conn:
            conn.execute(text(f"DROP DATABASE IF EXISTS `{url.database}`"))
    finally:
        serveur.dispose()
