import dataclasses

import pytest

from flatradar.domain.models import Listing


@pytest.mark.parametrize(
    ("title", "district", "price", "area", "city"),
    [
        ("  ", "Приморський", 1000, 10.0, "Одеса"),
        ("кв", "", 1000, 10.0, "Одеса"),
        ("кв", "Приморський", 1000, 10.0, " "),
        ("кв", "Приморський", -5, 10.0, "Одеса"),
        ("кв", "Приморський", 0, 10.0, "Одеса"),
        ("кв", "Приморський", 1000, 0.0, "Одеса"),
        ("кв", "Приморський", 1000, -3.0, "Одеса"),
        ("кв", "Приморський", 1000, float("nan"), "Одеса"),
        ("кв", "Приморський", 1000, float("inf"), "Одеса"),
    ],
)
def test_invalid_listing_rejected(
    title: str, district: str, price: int, area: float, city: str
) -> None:
    with pytest.raises(ValueError):
        Listing(title, district, price, area, city)


def test_frozen_model_is_hashable() -> None:
    a = Listing("кв", "Приморський", 1000, 10.0, "Одеса")
    b = Listing("кв", "Приморський", 1000, 10.0, "Одеса")
    assert len({a, b}) == 1


def test_frozen_model_cannot_be_changed() -> None:
    listing = Listing("кв", "Приморський", 1000, 10.0, "Одеса")
    with pytest.raises(dataclasses.FrozenInstanceError):
        listing.price = 5000  # type: ignore[misc]


def test_price_per_m2_and_premium() -> None:
    assert Listing("кв", "д", 3000, 100.0, "Київ").price_per_m2 == 30.0
    assert Listing("кв", "д", None, 100.0, "Київ").price_per_m2 is None
    assert Listing("кв", "д", 100, None, "Київ").price_per_m2 is None
    assert Listing("кв", "д", 3000, 2.0, "Київ").is_premium
    assert not Listing("кв", "д", 3000, 100.0, "Київ").is_premium
    assert not Listing("кв", "д", None, None, "Київ").is_premium
