import json
from pathlib import Path

from flatradar.domain.models import Listing
from flatradar.domain.parsing import parse_area, parse_price, to_listing
from flatradar.services.pipeline import (
    PipelineStats,
    batched,
    build_pipeline,
    collect,
    deduplicate,
    parse_all,
)
from flatradar.sources.json_file import read_rows_jsonl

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


def test_invalid_rows_are_counted():
    rows = [
        {"title": "Квартира", "district": "A", "price": "100", "area": "10", "city": "Київ"},
        {"title": "", "district": "B", "price": "200", "area": "20", "city": "Львів"},
    ]
    stats = PipelineStats()

    result = list(parse_all(rows, stats))

    assert len(result) == 1
    assert stats.read == 2
    assert stats.invalid == 1


def test_deduplicate_keeps_first_and_counts_duplicates():
    stats = PipelineStats()
    items = [make("a"), make("b"), make("a", price=5)]

    result = list(deduplicate(items, stats))

    assert [x.title for x in result] == ["a", "b"]
    assert result[0].price == 1000
    assert stats.duplicates == 1


def test_collect_aggregates_in_one_pass():
    stats = PipelineStats()
    items = [
        make("a", price=1000, area=10, city="Київ"),
        make("b", price=3000, area=10, city="Київ"),
        make("c", price=None, city="Львів"),
    ]

    collect(items, stats)

    assert stats.kept == 3
    assert stats.by_city == {"Київ": 2, "Львів": 1}
    assert (stats.price_count, stats.price_min, stats.price_max) == (2, 1000, 3000)
    assert stats.price_avg == 2000
    assert stats.by_district[("Київ", "d")].avg == 200


def test_price_avg_is_none_without_prices():
    assert PipelineStats().price_avg is None


def test_batched_splits_tail():
    assert [len(b) for b in batched(range(7), 3)] == [3, 3, 1]


def test_pipeline_is_lazy_and_reads_only_needed_rows(tmp_path):
    path = tmp_path / "big.jsonl"
    row = {"district": "d", "price": "1", "area": "1", "city": "c"}
    lines = (json.dumps(dict(row, title=f"t{i}")) for i in range(1000))
    path.write_text("\n".join(lines), encoding="utf-8")
    stats = PipelineStats()
    pipeline = build_pipeline(path, stats)

    first = next(pipeline)

    assert first.title == "t0"
    assert stats.read == 1


def test_read_rows_jsonl_skips_broken_lines(tmp_path):
    path = tmp_path / "x.jsonl"
    path.write_text('{"a": 1}\n{broken\n\n{"a": 2}\n', encoding="utf-8")
    assert list(read_rows_jsonl(path)) == [{"a": 1}, {"a": 2}]


def test_sample_file_statistics():
    stats = PipelineStats()
    collect(build_pipeline(DATA, stats), stats)
    assert (stats.read, stats.invalid, stats.duplicates, stats.kept) == (14, 2, 3, 9)
    assert stats.by_city == {"Одеса": 3, "Київ": 2, "Львів": 2, "Харків": 2}
