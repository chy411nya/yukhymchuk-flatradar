import pytest
from pydantic import ValidationError

from flatradar.services.schemas import ListingIn


def test_valid_row_is_normalized_and_converted() -> None:
    row = {
        "title": "  2-кімнатна   ЦЕНТР ",
        "district": " Приморський ",
        "price": "45000",
        "area": "54",
        "city": "Одеса",
    }

    listing = ListingIn.model_validate(row).to_domain()

    assert listing.title == "2-кімнатна центр"
    assert listing.district == "Приморський"
    assert listing.price == 45000
    assert listing.area_m2 == 54.0


def test_field_can_be_passed_by_name_or_alias() -> None:
    base = {"title": "кв", "district": "д", "city": "Київ"}
    assert ListingIn.model_validate({**base, "area": "30"}).area_m2 == 30.0
    assert ListingIn.model_validate({**base, "area_m2": 30}).area_m2 == 30.0


@pytest.mark.parametrize("raw_price", ["договірна", "8 000", None, ""])
def test_unknown_price_becomes_none(raw_price: str | None) -> None:
    row = {"title": "кв", "district": "д", "city": "Київ", "price": raw_price}
    assert ListingIn.model_validate(row).price is None


@pytest.mark.parametrize(
    "row",
    [
        {"title": "   ", "district": "д", "city": "К"},
        {"title": "кв", "city": "К"},
        {"title": "кв", "district": "д"},
        {"title": "кв", "district": "д", "city": "К", "price": "-100"},
        {"title": "кв", "district": "д", "city": "К", "price": "0"},
        {"title": "кв", "district": "д", "city": "К", "area": "nan"},
        {"title": "кв", "district": "д", "city": "К", "area": "inf"},
        {"title": "кв", "district": "д", "city": "К", "area": "-5"},
        {"title": None, "district": "д", "city": "К"},
    ],
)
def test_invalid_rows_are_rejected(row: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        ListingIn.model_validate(row)


def test_validation_error_lists_every_broken_field() -> None:
    with pytest.raises(ValidationError) as info:
        ListingIn.model_validate({"title": "   ", "price": "-100"})
    fields = {err["loc"][0] for err in info.value.errors()}
    assert fields == {"title", "district", "location", "price"}


def test_unparseable_area_becomes_none() -> None:
    row = {"title": "кв", "district": "д", "city": "К", "area": "n/a"}
    assert ListingIn.model_validate(row).area_m2 is None
