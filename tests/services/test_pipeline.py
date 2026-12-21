from collections.abc import Iterable
from typing import Any

from flatradar.domain.models import Listing
from flatradar.services.pipeline import Pipeline, PipelineStats, batched, collect
from tests.conftest import SourceFactory
from tests.fakes import FakeRepository


def test_rows_fixture_gives_known_counts(
    rows: list[dict[str, Any]], fake_source: SourceFactory
) -> None:
    stats = Pipeline([fake_source(rows)]).run()

    assert (stats.read, stats.invalid, stats.duplicates, stats.kept) == (4, 1, 1, 2)


def test_invalid_row_is_skipped_not_raised(row: dict[str, Any], fake_source: SourceFactory) -> None:
    stats = Pipeline([fake_source([row, {"title": "", "district": "Центр"}])]).run()

    assert stats.invalid == 1
    assert stats.kept == 1
    assert stats.read == 2


def test_duplicates_across_sources(row: dict[str, Any], fake_source: SourceFactory) -> None:
    sources = [fake_source([row], "a"), fake_source([row], "b")]

    stats = Pipeline(sources).run()

    assert stats.duplicates == 1
    assert stats.by_source == {"a": 1}


def test_unknown_price_is_not_an_error(row: dict[str, Any], fake_source: SourceFactory) -> None:
    stats = Pipeline([fake_source([dict(row, price="договірна")])]).run()

    assert stats.kept == 1
    assert stats.invalid == 0
    assert stats.price_count == 0


def test_empty_source(fake_source: SourceFactory) -> None:
    stats = Pipeline([fake_source([])]).run()

    assert (stats.read, stats.kept, stats.invalid, stats.duplicates) == (0, 0, 0, 0)


def test_no_sources() -> None:
    assert Pipeline([]).run().kept == 0


def test_listings_from_several_cities_are_counted(
    row: dict[str, Any], fake_source: SourceFactory
) -> None:
    rows = [
        dict(row, title="a", city="Київ"),
        dict(row, title="b", city="Київ"),
        dict(row, title="c", city="Львів"),
    ]

    stats = Pipeline([fake_source(rows)]).run()

    assert stats.by_city == {"Київ": 2, "Львів": 1}


def test_negative_price_is_rejected(row: dict[str, Any], fake_source: SourceFactory) -> None:
    stats = Pipeline([fake_source([dict(row, price="-5")])]).run()

    assert (stats.invalid, stats.kept) == (1, 0)


def test_location_alias_is_accepted_for_city(fake_source: SourceFactory) -> None:
    row = {"title": "Квартира", "district": "Центр", "price": "1", "area": "1", "location": "Одеса"}

    stats = Pipeline([fake_source([row])]).run()

    assert stats.by_city == {"Одеса": 1}


def test_price_aggregates_in_one_pass(row: dict[str, Any], fake_source: SourceFactory) -> None:
    rows = [dict(row, title="a", price="1000"), dict(row, title="b", price="3000")]

    stats = Pipeline([fake_source(rows)]).run()

    assert (stats.price_count, stats.price_min, stats.price_max) == (2, 1000, 3000)
    assert stats.price_avg == 2000


def test_price_avg_is_none_without_prices() -> None:
    assert PipelineStats().price_avg is None


def test_stream_is_lazy(row: dict[str, Any], fake_source: SourceFactory) -> None:
    source = fake_source([dict(row, title=f"t{i}") for i in range(1000)])
    stats = PipelineStats()
    stream = Pipeline([source]).stream(stats)

    first = next(stream)

    assert first.title == "t0"
    assert stats.read == 1
    assert source.rows_given == 1


def test_stream_does_not_consume_endless_source(row: dict[str, Any]) -> None:
    consumed = 0

    class Endless:
        name = "endless"

        def read(self) -> Any:
            nonlocal consumed
            i = 0
            while True:
                consumed += 1
                i += 1
                yield dict(row, title=f"t{i}")

    stats = PipelineStats()
    stream = Pipeline([Endless()]).stream(stats)

    taken = [next(stream) for _ in range(3)]

    assert len(taken) == 3
    assert consumed == 3


def test_batched_splits_tail() -> None:
    assert [len(b) for b in batched(range(7), 3)] == [3, 3, 1]


def test_batched_empty_input() -> None:
    assert list(batched([], 3)) == []


def test_collect_aggregates_district_price_per_m2(
    row: dict[str, Any], fake_source: SourceFactory
) -> None:
    rows = [
        dict(row, title="a", price="1000", area="10", city="Київ", district="Центр"),
        dict(row, title="b", price="3000", area="10", city="Київ", district="Центр"),
    ]
    stats = PipelineStats()

    collect(Pipeline([fake_source(rows)]).stream(stats), stats)

    assert stats.by_district[("Київ", "Центр")].avg == 200


def test_run_into_writes_to_repository_and_reports_count(
    rows: list[dict[str, Any]], fake_source: SourceFactory, fake_repository: FakeRepository
) -> None:
    stats = Pipeline([fake_source(rows)]).run_into(fake_repository)

    assert stats.stored == 2
    assert stats.kept == 2
    assert fake_repository.count() == 2
    assert fake_repository.top_cities() == [("Одеса", 2)]


def test_run_into_twice_stores_nothing_new(
    rows: list[dict[str, Any]], fake_source: SourceFactory, fake_repository: FakeRepository
) -> None:
    Pipeline([fake_source(rows)]).run_into(fake_repository)

    stats = Pipeline([fake_source(rows)]).run_into(fake_repository)

    assert stats.stored == 0
    assert fake_repository.count() == 2


def test_run_into_keeps_the_stream_lazy(row: dict[str, Any], fake_source: SourceFactory) -> None:
    class FirstOnly:
        def add_many(self, listings: Iterable[Listing]) -> int:
            next(iter(listings))
            return 1

        def count(self) -> int:
            return 1

        def top_cities(self, limit: int = 5) -> list[tuple[str, int]]:
            return []

    source = fake_source([dict(row, title=f"t{i}") for i in range(1000)])

    Pipeline([source]).run_into(FirstOnly())

    assert source.rows_given == 1
