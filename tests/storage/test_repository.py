from pathlib import Path

import pytest

from flatradar.errors import StorageError
from flatradar.storage.db import make_engine, make_session_factory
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


def test_get_returns_record_with_id_or_none(repo: SqlListingRepository) -> None:
    repo.add_many([listing("a", price=1000, area=10.0)])

    record = repo.get(1)

    assert record is not None
    assert (record.id, record.title, record.price) == (1, "a", 1000)
    assert record.price_per_m2 == 100.0
    assert repo.get(999) is None


def test_record_price_per_m2_is_none_when_unknown(repo: SqlListingRepository) -> None:
    repo.add_many([listing("a", price=None, area=10.0)])

    record = repo.get(1)

    assert record is not None
    assert record.price_per_m2 is None


def test_add_one_returns_record_and_none_on_conflict(repo: SqlListingRepository) -> None:
    first = repo.add_one(listing("a"))
    second = repo.add_one(listing("a", price=5))

    assert first is not None
    assert first.id == 1
    assert second is None
    assert repo.count() == 1


def test_search_filters_orders_and_pages(repo: SqlListingRepository) -> None:
    repo.add_many(
        [
            listing("a", city="Київ", district="Центр", price=1000),
            listing("b", city="Київ", district="Поділ", price=3000),
            listing("c", city="Львів", district="Центр", price=5000),
            listing("d", city="Київ", district="Центр", price=7000),
        ]
    )

    assert [r.title for r in repo.search(city="Київ")] == ["a", "b", "d"]
    assert [r.title for r in repo.search(district="Центр", min_price=2000)] == ["c", "d"]
    assert [r.title for r in repo.search(limit=2, offset=1)] == ["b", "c"]
    assert repo.count_matching(city="Київ", min_price=2000) == 2
    assert repo.count_matching() == 4


def test_district_ranking_can_filter_by_city(repo: SqlListingRepository) -> None:
    repo.add_many([listing("a", city="Київ", price=2000), listing("b", city="Львів", price=9000)])

    assert repo.district_ranking(city="Київ") == [("Київ", "Центр", 200.0)]


def test_database_failure_becomes_storage_error(tmp_path: Path) -> None:
    engine = make_engine(tmp_path / "bare.db")
    session = make_session_factory(engine)()
    repo = SqlListingRepository(session)

    with pytest.raises(StorageError) as info:
        repo.count()

    assert info.value.__cause__ is not None
    session.close()
    engine.dispose()
