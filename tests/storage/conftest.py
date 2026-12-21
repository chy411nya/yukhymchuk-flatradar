from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy.orm import Session, sessionmaker

from flatradar.storage.db import make_engine, make_session_factory
from flatradar.storage.models import Base
from flatradar.storage.repository import SqlListingRepository


@pytest.fixture
def factory(tmp_path: Path) -> Iterator[sessionmaker[Session]]:
    """Порожня база на один тест — у тимчасовому каталозі, не в проєкті."""
    engine = make_engine(tmp_path / "test.db")
    Base.metadata.create_all(engine)
    yield make_session_factory(engine)
    engine.dispose()


@pytest.fixture
def session(factory: sessionmaker[Session]) -> Iterator[Session]:
    db = factory()
    yield db
    db.close()


@pytest.fixture
def repo(session: Session) -> SqlListingRepository:
    return SqlListingRepository(session, batch_size=2)
