from pathlib import Path

from flatradar.services.pipeline import load_listings

DATA = Path(__file__).resolve().parent.parent / "data" / "listings.json"


def test_pipeline_output_is_stable() -> None:
    listings = load_listings(DATA)
    assert len(listings) == 9
    first, second, *_ = listings
    assert (first.title, first.district, first.price, first.city) == (
        "2-кімнатна центр",
        "Приморський",
        45000,
        "Одеса",
    )
    assert second.title == "студія біля моря"
    assert second.price is None
