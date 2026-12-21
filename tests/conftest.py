import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from tests.fakes import FakeRepository, FakeSource

SourceFactory = Callable[..., FakeSource]


@pytest.fixture
def row() -> dict[str, Any]:
    """Один коректний сирий запис."""
    return {
        "title": "Квартира Центр",
        "district": "Приморський",
        "price": "45000",
        "area": "50",
        "city": "Одеса",
    }


@pytest.fixture
def rows(row: dict[str, Any]) -> list[dict[str, Any]]:
    """1 валідний, 1 дублікат, 1 битий, 1 без ціни."""
    return [
        row,
        dict(row, title="  квартира   ЦЕНТР "),
        dict(row, title="", district="Київський"),
        dict(row, title="Студія", price="договірна", area="25"),
    ]


@pytest.fixture
def fake_source() -> SourceFactory:
    def factory(rows: list[dict[str, Any]], name: str = "fake") -> FakeSource:
        return FakeSource(rows, name)

    return factory


@pytest.fixture
def fake_repository() -> FakeRepository:
    return FakeRepository()


@pytest.fixture
def jsonl_file(tmp_path: Path, rows: list[dict[str, Any]]) -> Path:
    """Тимчасовий .jsonl — зникає разом із tmp_path."""
    path = tmp_path / "listings.jsonl"
    body = "\n".join(json.dumps(r, ensure_ascii=False) for r in rows)
    path.write_text(body + "\n", encoding="utf-8")
    return path
