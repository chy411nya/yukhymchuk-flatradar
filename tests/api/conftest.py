from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from flatradar.api.app import create_app
from flatradar.api.deps import get_engine, get_session, get_settings
from flatradar.domain.models import Listing
from flatradar.storage.db import make_engine, make_session_factory
from flatradar.storage.models import Base
from flatradar.storage.repository import SqlListingRepository

SAMPLE = [
    Listing("1-кімнатна оболонь", "Оболонський", 28000, 38.0, "Київ"),
    Listing("2-кімнатна поділ", "Подільський", 45000, 50.0, "Київ"),
    Listing("3-кімнатна поділ", "Подільський", 75000, 82.0, "Київ"),
    Listing("студія печерськ", "Печерський", 30000, 25.0, "Київ"),
    Listing("кімната центр", "Печерський", None, None, "Київ"),
    Listing("квартира сихів", "Сихівський", 32000, 45.0, "Львів"),
    Listing("квартира франківськ", "Франківський", 35000, 47.0, "Львів"),
    Listing("2-кімнатна галицький", "Галицький", 50000, 52.0, "Львів"),
    Listing("студія біля моря", "Приморський", 40000, 25.0, "Одеса"),
    Listing("2-кімнатна центр", "Приморський", 45000, 54.0, "Одеса"),
    Listing("будинок лісопарк", "Київський", 120000, 140.0, "Одеса"),
]


@pytest.fixture
def session(tmp_path: Path) -> Iterator[Session]:
    """Порожня база на один тест."""
    engine = make_engine(tmp_path / "api.db")
    Base.metadata.create_all(engine)
    db = make_session_factory(engine)()
    yield db
    db.close()
    engine.dispose()


@pytest.fixture
def app(session: Session) -> Iterator[FastAPI]:
    """Застосунок, у якому справжню сесію підмінено тестовою."""
    application = create_app()
    application.dependency_overrides[get_session] = lambda: session
    yield application
    application.dependency_overrides.clear()


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    return TestClient(app)


@pytest.fixture
def filled(client: TestClient, session: Session) -> TestClient:
    SqlListingRepository(session).add_many(SAMPLE)
    session.commit()
    return client


@pytest.fixture
def real_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    """Справжнє складання без підмін: реальна база у тимчасовому каталозі."""
    monkeypatch.setenv("DB_PATH", str(tmp_path / "real.db"))
    get_settings.cache_clear()
    get_engine.cache_clear()
    yield TestClient(create_app())
    get_engine().dispose()
    get_settings.cache_clear()
    get_engine.cache_clear()
