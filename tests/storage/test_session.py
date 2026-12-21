from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

from flatradar.errors import StorageError
from flatradar.storage.db import make_engine, make_session_factory, session_scope
from flatradar.storage.models import Base
from flatradar.storage.repository import SqlListingRepository
from tests.fakes import listing

ROOT = Path(__file__).resolve().parent.parent.parent


def test_session_scope_commits_on_success(tmp_path: Path) -> None:
    engine = make_engine(tmp_path / "x.db")
    Base.metadata.create_all(engine)
    factory = make_session_factory(engine)

    with session_scope(factory) as session:
        SqlListingRepository(session).add_many([listing("a")])

    with session_scope(factory) as session:
        assert SqlListingRepository(session).count() == 1
    engine.dispose()


def test_failed_transaction_rolls_everything_back(tmp_path: Path) -> None:
    engine = make_engine(tmp_path / "x.db")
    Base.metadata.create_all(engine)
    factory = make_session_factory(engine)

    with (
        pytest.raises(StorageError, match="transaction failed") as info,
        session_scope(factory) as session,
    ):
        SqlListingRepository(session).add_many([listing("a"), listing("b")])
        raise RuntimeError("щось пішло не так уже після запису")

    assert isinstance(info.value.__cause__, RuntimeError)
    with session_scope(factory) as session:
        assert SqlListingRepository(session).count() == 0
    engine.dispose()


def test_each_test_gets_its_own_empty_database(session: object, repo: SqlListingRepository) -> None:
    assert repo.count() == 0


def alembic_config(db: Path) -> Config:
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "migrations"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{db}")
    return config


def test_migrations_upgrade_downgrade_and_match_models(tmp_path: Path) -> None:
    config = alembic_config(tmp_path / "migrated.db")

    command.upgrade(config, "head")
    command.check(config)
    command.downgrade(config, "-1")
    command.upgrade(config, "head")
    command.downgrade(config, "base")
    command.upgrade(config, "head")
