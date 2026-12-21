from pathlib import Path

import pytest

from legacy import loader

DATA = Path(__file__).resolve().parent.parent / "data" / "listings.json"


@pytest.fixture(autouse=True)
def utf8_open(monkeypatch):
    monkeypatch.setattr(loader, "open", lambda f: open(f, encoding="utf-8"), raising=False)


def test_legacy_output_is_stable():
    rows = loader.process(DATA)
    assert len(rows) == 9
    assert rows[0] == ["2-кімнатна центр", "Приморський", 45000, "Одеса"]
    assert rows[1][2] == 0
    assert rows[1][0] == "студія біля моря"
