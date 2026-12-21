from pathlib import Path

from flatradar.domain.models import Listing
from flatradar.domain.parsing import parse_area, parse_price, to_listing
from flatradar.services.pipeline import count_by_city, deduplicate, load_listings

DATA = Path(__file__).resolve().parent.parent / "data" / "listings.json"


def make(title="a", district="d", price=1000, area=10.0, city="Одеса"):
    return Listing(title, district, price, area, city)


def test_parse_price_returns_none_for_non_numeric():
    assert parse_price("45000") == 45000
    assert parse_price("договірна") is None
    assert parse_price(None) is None


def test_parse_area():
    assert parse_area("54") == 54.0
    assert parse_area("n/a") is None
    assert parse_area("nan") is None
    assert parse_area("inf") is None
    assert parse_area("-5") is None
    assert parse_area("0") is None


def test_to_listing_skips_empty_title():
    assert to_listing({"title": "  ", "district": "x"}) is None
    assert to_listing({"district": "x"}) is None


def test_price_per_m2():
    assert make(price=1000, area=10.0).price_per_m2 == 100.0
    assert make(price=None).price_per_m2 is None
    assert make(area=None).price_per_m2 is None


def test_deduplicate_keeps_first_and_order():
    items = [make("a"), make("b"), make("a", price=5)]
    assert [x.title for x in deduplicate(items)] == ["a", "b"]


def test_count_by_city():
    counts = count_by_city([make(city="Київ"), make("b", city="Київ"), make("c", city="Львів")])
    assert counts == {"Київ": 2, "Львів": 1}


def test_load_listings_from_sample_file():
    listings = load_listings(DATA)
    assert len(listings) == 9
    assert count_by_city(listings) == {"Одеса": 3, "Київ": 2, "Львів": 2, "Харків": 2}
