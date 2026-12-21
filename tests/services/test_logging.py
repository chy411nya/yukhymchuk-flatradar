import logging
from pathlib import Path
from typing import Any

import pytest

from flatradar.config import mask
from flatradar.errors import FlatRadarError, ParseError, SourceError
from flatradar.services.pipeline import Pipeline
from flatradar.sources.csv_file import CsvSource
from flatradar.sources.json_file import JsonSource
from flatradar.sources.jsonl import JsonlSource
from tests.conftest import SourceFactory


def test_invalid_rows_are_logged_as_warning(
    caplog: pytest.LogCaptureFixture, rows: list[dict[str, Any]], fake_source: SourceFactory
) -> None:
    caplog.set_level(logging.DEBUG)

    Pipeline([fake_source(rows)]).run()

    assert "skipped 1 invalid rows" in caplog.text
    assert "skip row: " in caplog.text


def test_progress_is_logged_as_info(
    caplog: pytest.LogCaptureFixture, row: dict[str, Any], fake_source: SourceFactory
) -> None:
    caplog.set_level(logging.INFO)

    Pipeline([fake_source([row])]).run()

    assert "start processing 1 source(s)" in caplog.text
    assert "done: read 1, invalid 0, duplicates 0" in caplog.text
    assert "WARNING" not in caplog.text


def test_debug_messages_are_hidden_by_default_level(
    caplog: pytest.LogCaptureFixture, fake_source: SourceFactory
) -> None:
    caplog.set_level(logging.INFO)

    Pipeline([fake_source([{"title": ""}])]).run()

    assert "skip row:" not in caplog.text


@pytest.mark.parametrize("source_cls", [JsonlSource, JsonSource, CsvSource])
def test_missing_file_raises_source_error(source_cls: type[JsonlSource]) -> None:
    with pytest.raises(SourceError, match="cannot open"):
        list(source_cls(Path("data/no-such.file")).read())


def test_source_error_keeps_original_cause() -> None:
    try:
        list(JsonlSource(Path("data/no-such.jsonl")).read())
    except SourceError as exc:
        assert isinstance(exc.__cause__, FileNotFoundError)
    else:
        raise AssertionError("SourceError not raised")


def test_invalid_json_raises_parse_error_with_cause(tmp_path: Path) -> None:
    path = tmp_path / "bad.json"
    path.write_text("[{broken", encoding="utf-8")
    with pytest.raises(ParseError) as info:
        list(JsonSource(path).read())
    assert info.value.__cause__ is not None


def test_malformed_jsonl_line_is_logged_at_debug(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    path = tmp_path / "x.jsonl"
    path.write_text('{"a": 1}\n{broken\n', encoding="utf-8")
    caplog.set_level(logging.DEBUG)

    assert list(JsonlSource(path).read()) == [{"a": 1}]
    assert "skip malformed line 2" in caplog.text


def test_all_application_errors_share_one_root() -> None:
    assert issubclass(ParseError, SourceError)
    assert issubclass(SourceError, FlatRadarError)


def test_secret_is_masked() -> None:
    assert mask("super-secret-token-4417") == "*******************4417"
    assert mask("abc") == "****"
