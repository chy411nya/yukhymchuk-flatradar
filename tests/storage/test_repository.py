from flatradar.storage.repository import SqlListingRepository
from tests.fakes import listing


def test_empty_storage(repo: SqlListingRepository) -> None:
    assert repo.count() == 0
    assert repo.top_cities() == []
    assert repo.average_price() is None
    assert repo.district_ranking() == []


def test_add_many_writes_all_new_listings(repo: SqlListingRepository) -> None:
    written = repo.add_many([listing("a"), listing("b"), listing("c")])

    assert written == 3
    assert repo.count() == 3


def test_second_write_is_idempotent(repo: SqlListingRepository) -> None:
    data = [listing("a"), listing("b")]
    repo.add_many(data)

    written = repo.add_many(data)

    assert written == 0
    assert repo.count() == 2


def test_duplicate_inside_one_batch_is_written_once(repo: SqlListingRepository) -> None:
    written = repo.add_many([listing("a"), listing("a", price=5)])

    assert written == 1
    assert repo.count() == 1


def test_same_title_in_another_district_is_a_different_row(repo: SqlListingRepository) -> None:
    written = repo.add_many([listing("a", district="Центр"), listing("a", district="Поділ")])

    assert written == 2


def test_add_many_accepts_a_generator(repo: SqlListingRepository) -> None:
    assert repo.add_many(listing(f"t{i}") for i in range(5)) == 5


def test_by_city_filters_and_returns_domain_objects(repo: SqlListingRepository) -> None:
    repo.add_many(
        [listing("a", city="Київ"), listing("b", city="Львів"), listing("c", city="Київ")]
    )

    result = repo.by_city("Київ")

    assert [item.title for item in result] == ["a", "c"]
    assert result[0] == listing("a", city="Київ")


def test_by_city_respects_limit(repo: SqlListingRepository) -> None:
    repo.add_many(listing(f"t{i}") for i in range(5))
    assert len(repo.by_city("Київ", limit=2)) == 2


def test_top_cities_are_sorted_by_count(repo: SqlListingRepository) -> None:
    repo.add_many(
        [
            listing("a", city="Київ"),
            listing("b", city="Львів"),
            listing("c", city="Львів"),
            listing("d", city="Одеса"),
        ]
    )

    assert repo.top_cities(limit=2) == [("Львів", 2), ("Київ", 1)]


def test_average_price_ignores_null(repo: SqlListingRepository) -> None:
    repo.add_many([listing("a", price=1000), listing("b", price=3000), listing("c", price=None)])

    assert repo.average_price() == 2000


def test_district_ranking_uses_price_per_m2_and_skips_unknown(repo: SqlListingRepository) -> None:
    repo.add_many(
        [
            listing("a", district="Центр", price=1000, area=10.0),
            listing("b", district="Центр", price=3000, area=10.0),
            listing("c", district="Поділ", price=500, area=10.0),
            listing("d", district="Околиця", price=None, area=10.0),
            listing("e", district="Околиця", price=900, area=None),
        ]
    )

    assert repo.district_ranking() == [("Київ", "Центр", 200.0), ("Київ", "Поділ", 50.0)]


def test_unknown_price_and_area_are_stored_as_null(repo: SqlListingRepository) -> None:
    repo.add_many([listing("a", price=None, area=None)])

    stored = repo.by_city("Київ")[0]

    assert stored.price is None
    assert stored.area_m2 is None
