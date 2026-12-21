from pathlib import Path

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
