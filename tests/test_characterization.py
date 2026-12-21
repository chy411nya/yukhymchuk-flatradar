from pathlib import Path

import pytest

from flatradar.services.pipeline import load_listings
from legacy import loader

DATA = Path(__file__).resolve().parent.parent / "data" / "listings.json"


@pytest.fixture(autouse=True)
def utf8_open(monkeypatch):
    monkeypatch.setattr(loader, "open", lambda f: Path(f).open(encoding="utf-8"), raising=False)  # noqa: SIM115


def test_legacy_output_is_stable():
    rows = loader.process(DATA)
    assert len(rows) == 9
    assert rows[0] == ["2-кімнатна центр", "Приморський", 45000, "Одеса"]
    assert rows[1][2] == 0
    assert rows[1][0] == "студія біля моря"


def test_new_pipeline_matches_legacy_except_unknown_price():
    legacy_rows = loader.process(DATA)
    listings = load_listings(DATA)
    assert len(listings) == len(legacy_rows)
    for (title, district, price, city), listing in zip(legacy_rows, listings, strict=True):
        assert (listing.title, listing.district, listing.city) == (title, district, city)
        assert listing.price == (price or None)
