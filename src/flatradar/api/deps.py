from collections.abc import Iterator
from functools import lru_cache
from typing import Annotated

from fastapi import Depends
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from flatradar.config import Settings
from flatradar.services.ports import ListingRepository
from flatradar.storage.db import make_engine, make_session_factory
from flatradar.storage.models import Base
from flatradar.storage.repository import SqlListingRepository


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Налаштування читаються з середовища один раз на процес."""
    return Settings()


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """Двигун бази — один на процес: він тримає пул з'єднань."""
    engine = make_engine(get_settings().db_path)
    Base.metadata.create_all(engine)
    return engine


def get_session() -> Iterator[Session]:
    """Сесія живе рівно один запит і закривається після відповіді."""
    session = make_session_factory(get_engine())()
    try:
        yield session
    finally:
        session.close()


def get_repository(session: Annotated[Session, Depends(get_session)]) -> ListingRepository:
    return SqlListingRepository(session)


Repo = Annotated[ListingRepository, Depends(get_repository)]
