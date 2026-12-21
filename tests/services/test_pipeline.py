from collections.abc import Iterator
from typing import Any

from flatradar.services.pipeline import Pipeline, PipelineStats, batched, collect


class FakeSource:
    def __init__(self, rows: list[dict[str, Any]], name: str = "fake") -> None:
        self.name = name
        self._rows = rows
        self.rows_given = 0

    def read(self) -> Iterator[dict[str, Any]]:
        for row in self._rows:
            self.rows_given += 1
            yield row


ROW = {"title": "Квартира", "district": "Центр", "price": "45000", "area": "50", "city": "Київ"}


def test_invalid_row_is_skipped_not_raised() -> None:
    stats = Pipeline([FakeSource([ROW, {"title": "", "district": "Центр"}])]).run()
    assert stats.invalid == 1
    assert stats.kept == 1
    assert stats.read == 2


def test_duplicates_across_sources() -> None:
    stats = Pipeline([FakeSource([ROW], "a"), FakeSource([ROW], "b")]).run()
    assert stats.duplicates == 1
    assert stats.by_source == {"a": 1}


def test_unknown_price_is_not_an_error() -> None:
    stats = Pipeline([FakeSource([dict(ROW, price="договірна")])]).run()
    assert stats.kept == 1
    assert stats.invalid == 0
    assert stats.price_count == 0


def test_empty_source() -> None:
    stats = Pipeline([FakeSource([])]).run()
    assert (stats.read, stats.kept, stats.invalid, stats.duplicates) == (0, 0, 0, 0)


def test_no_sources() -> None:
    assert Pipeline([]).run().kept == 0


def test_listings_from_several_cities_are_counted() -> None:
    rows = [
        dict(ROW, title="a", city="Київ"),
        dict(ROW, title="b", city="Київ"),
        dict(ROW, title="c", city="Львів"),
    ]
    stats = Pipeline([FakeSource(rows)]).run()
    assert stats.by_city == {"Київ": 2, "Львів": 1}


def test_negative_price_is_rejected() -> None:
    stats = Pipeline([FakeSource([dict(ROW, price="-5")])]).run()
    assert (stats.invalid, stats.kept) == (1, 0)


def test_location_alias_is_accepted_for_city() -> None:
    row = {"title": "Квартира", "district": "Центр", "price": "1", "area": "1", "location": "Одеса"}
    stats = Pipeline([FakeSource([row])]).run()
    assert stats.by_city == {"Одеса": 1}


def test_price_aggregates_in_one_pass() -> None:
    rows = [dict(ROW, title="a", price="1000"), dict(ROW, title="b", price="3000")]
    stats = Pipeline([FakeSource(rows)]).run()
    assert (stats.price_count, stats.price_min, stats.price_max) == (2, 1000, 3000)
    assert stats.price_avg == 2000


def test_price_avg_is_none_without_prices() -> None:
    assert PipelineStats().price_avg is None


def test_stream_is_lazy() -> None:
    source = FakeSource([dict(ROW, title=f"t{i}") for i in range(1000)])
    stats = PipelineStats()
    stream = Pipeline([source]).stream(stats)

    first = next(stream)

    assert first.title == "t0"
    assert stats.read == 1
    assert source.rows_given == 1


def test_batched_splits_tail() -> None:
    assert [len(b) for b in batched(range(7), 3)] == [3, 3, 1]


def test_collect_aggregates_district_price_per_m2() -> None:
    rows = [
        dict(ROW, title="a", price="1000", area="10"),
        dict(ROW, title="b", price="3000", area="10"),
    ]
    stats = PipelineStats()
    collect(Pipeline([FakeSource(rows)]).stream(stats), stats)
    assert stats.by_district[("Київ", "Центр")].avg == 200
