from pathlib import Path

from flatradar.sources.csv_file import CsvSource
from flatradar.sources.json_file import JsonSource
from flatradar.sources.jsonl import JsonlSource


def test_jsonl_source_skips_broken_lines(tmp_path: Path) -> None:
    path = tmp_path / "x.jsonl"
    path.write_text('{"a": 1}\n{broken\n\n{"a": 2}\n', encoding="utf-8")
    assert list(JsonlSource(path).read()) == [{"a": 1}, {"a": 2}]


def test_json_source_reads_array(tmp_path: Path) -> None:
    path = tmp_path / "x.json"
    path.write_text('[{"a": 1}, {"a": 2}]', encoding="utf-8")
    assert list(JsonSource(path).read()) == [{"a": 1}, {"a": 2}]


def test_sources_have_names() -> None:
    assert JsonlSource(Path("x")).name == "jsonl"
    assert JsonSource(Path("x")).name == "json"


def test_csv_source_reads_semicolon_separated_rows(tmp_path: Path) -> None:
    path = tmp_path / "x.csv"
    path.write_text("title;district;location\nкв;д;Київ\n", encoding="utf-8")

    rows = list(CsvSource(path).read())

    assert rows == [{"title": "кв", "district": "д", "location": "Київ"}]


def test_csv_source_accepts_custom_delimiter(tmp_path: Path) -> None:
    path = tmp_path / "x.csv"
    path.write_text("a,b\n1,2\n", encoding="utf-8")

    assert list(CsvSource(path, delimiter=",").read()) == [{"a": "1", "b": "2"}]
