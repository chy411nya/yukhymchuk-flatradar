import dataclasses

import pytest

from flatradar.domain.models import PREMIUM_PRICE_PER_M2, Listing


def make(**overrides: object) -> Listing:
    """Будує валідне оголошення, замінюючи лише потрібні поля."""
    data: dict[str, object] = {
        "title": "2-кімнатна центр",
        "district": "Приморський",
        "price": 45000,
        "area_m2": 50.0,
        "city": "Одеса",
    }
    data.update(overrides)
    return Listing(**data)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"title": ""}, "title must not be empty"),
        ({"title": "   "}, "title must not be empty"),
        ({"district": ""}, "district must not be empty"),
        ({"city": " "}, "city must not be empty"),
        ({"price": 0}, "price must be positive"),
        ({"price": -100}, "price must be positive"),
        ({"area_m2": 0.0}, "area must be a positive finite number"),
        ({"area_m2": -3.0}, "area must be a positive finite number"),
        ({"area_m2": float("nan")}, "area must be a positive finite number"),
        ({"area_m2": float("inf")}, "area must be a positive finite number"),
    ],
)
def test_invalid_listing_is_rejected(overrides: dict[str, object], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        make(**overrides)


def test_unknown_price_and_area_are_allowed() -> None:
    listing = make(price=None, area_m2=None)

    assert listing.price is None
    assert listing.area_m2 is None


def test_key_is_title_and_district() -> None:
    assert make().key == ("2-кімнатна центр", "Приморський")


def test_model_is_frozen() -> None:
    with pytest.raises(dataclasses.FrozenInstanceError):
        make().price = 5000  # type: ignore[misc]


def test_equal_listings_merge_in_a_set() -> None:
    assert len({make(), make()}) == 1


@pytest.mark.parametrize(
    ("price", "area", "expected"),
    [
        (3000, 100.0, 30.0),
        (45000, 50.0, 900.0),
        (None, 100.0, None),
        (3000, None, None),
        (None, None, None),
    ],
)
def test_price_per_m2(price: int | None, area: float | None, expected: float | None) -> None:
    assert make(price=price, area_m2=area).price_per_m2 == expected


@pytest.mark.parametrize(
    ("price", "area", "expected"),
    [
        (None, 50.0, False),
        (45000, None, False),
        (45000, 50.0, False),
        (74999, 50.0, False),
        (75000, 50.0, True),
        (90000, 50.0, True),
    ],
)
def test_is_premium_boundary(price: int | None, area: float | None, expected: bool) -> None:
    assert PREMIUM_PRICE_PER_M2 == 1500.0
    assert make(price=price, area_m2=area).is_premium is expected


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("2-кімнатна центр", 2),
        ("1-кімнатна оболонь", 1),
        ("10-кімнатна вілла", 10),
        ("квартира 3-кімнатна біля парку", 3),
        ("2-к. квартира", 2),
        ("3к біля метро", 3),
        ("2 кімнатна", 2),
        ("студія біля моря", 1),
        ("будинок лісопарк", None),
        ("кімната у центрі", None),
    ],
)
def test_rooms_are_parsed_from_title(title: str, expected: int | None) -> None:
    assert make(title=title).rooms == expected
