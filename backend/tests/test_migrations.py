import pytest
from sqlalchemy import create_engine, inspect

import src.models  # noqa: F401
from mysql_test_utils import recreer_base, supprimer_base, url_derivee
from src.database import Base
from src.migrations_runner import alembic_config


@pytest.fixture
def base_mysql_vide(request):
    """Base MySQL vide dédiée au test, supprimée ensuite."""
    url = url_derivee(request.node.name[:20].lower())
    recreer_base(url)
    engine = create_engine(url)
    yield engine
    engine.dispose()
    supprimer_base(url)


def _upgrade_head(engine):
    from alembic import command

    cfg = alembic_config()
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "head")


def test_baseline_sur_base_existante_avant_alembic(base_mysql_vide):
    """Une base créée par l'ancien `create_all` doit être adoptée sans erreur par la baseline."""
    Base.metadata.create_all(base_mysql_vide)  # ancien démarrage
    _upgrade_head(base_mysql_vide)
    insp = inspect(base_mysql_vide)
    assert insp.has_table("alembic_version")
    assert insp.has_table("utilisateurs")


def test_schema_modeles_aligne_sur_migrations(base_mysql_vide):
    """Aucune différence entre les modèles et les migrations (sinon : alembic revision --autogenerate)."""
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext

    _upgrade_head(base_mysql_vide)
    _upgrade_head(base_mysql_vide)  # idempotent
    with base_mysql_vide.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == []
