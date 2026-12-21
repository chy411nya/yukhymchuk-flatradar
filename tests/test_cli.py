import logging
from pathlib import Path
from typing import Any

import httpx
import pytest

from flatradar.cli import main

DATA = Path(__file__).resolve().parent.parent / "data" / "listings.json"


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    for name in ("LOG_LEVEL", "DATA_PATH", "BATCH_SIZE", "API_TOKEN"):
        monkeypatch.delenv(name, raising=False)


def test_cli_prints_statistics(capsys: pytest.CaptureFixture[str]) -> None:
    main([str(DATA)])
    out = capsys.readouterr().out
    assert "Залишилось:         9" in out
    assert "з json: 9" in out


def test_missing_file_exits_with_code_1(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as info:
        main(["no-such.jsonl"])
    assert info.value.code == 1
    out = capsys.readouterr().out
    assert "ERROR    flatradar.cli | cannot open no-such.jsonl" in out
    assert "Traceback" not in out


def test_unsupported_file_type_exits_with_code_1(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as info:
        main(["data.xml"])
    assert info.value.code == 1
    assert "unsupported file type: .xml" in capsys.readouterr().out


def test_unexpected_error_exits_with_code_2(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def boom(*_: object) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr("flatradar.cli.run", boom)
    with pytest.raises(SystemExit) as info:
        main([str(DATA)])
    assert info.value.code == 2
    assert "unexpected error" in capsys.readouterr().out


def test_invalid_env_level_is_config_error(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("LOG_LEVEL", "VERBOSE")
    with pytest.raises(SystemExit) as info:
        main([str(DATA)])
    assert info.value.code == 1
    assert "invalid settings" in capsys.readouterr().out


def test_log_level_priority_arg_over_env_over_dotenv(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    (tmp_path / ".env").write_text("LOG_LEVEL=ERROR\n", encoding="utf-8")

    main([str(DATA)])
    assert "INFO " not in capsys.readouterr().out

    monkeypatch.setenv("LOG_LEVEL", "WARNING")
    main([str(DATA)])
    out = capsys.readouterr().out
    assert "WARNING" in out
    assert "INFO " not in out

    main([str(DATA), "--log-level", "DEBUG"])
    assert "start processing" in capsys.readouterr().out


def test_api_token_is_masked_in_log(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("API_TOKEN", "super-secret-token-4417")
    main([str(DATA), "--log-level", "DEBUG"])
    out = capsys.readouterr().out
    assert "api token configured: *******************4417" in out
    assert "super-secret" not in out


def test_preview_shows_first_listings_and_reads_few_rows(
    jsonl_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    main([str(jsonl_file), "--preview", "1", "--log-level", "ERROR"])

    out = capsys.readouterr().out
    assert "Listing(title='квартира центр'" in out
    assert "прочитано рядків: 1" in out


def test_batch_size_counts_batches(jsonl_file: Path, capsys: pytest.CaptureFixture[str]) -> None:
    main([str(jsonl_file), "--batch-size", "1", "--log-level", "ERROR"])

    assert "Пакетів по 1: 2" in capsys.readouterr().out


def test_stats_flag_adds_time_and_memory(
    jsonl_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    main([str(jsonl_file), "--stats", "--log-level", "ERROR"])

    assert "пік пам'яті" in capsys.readouterr().out


def test_default_path_comes_from_environment(
    jsonl_file: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("DATA_PATH", str(jsonl_file))

    main(["--log-level", "ERROR"])

    assert "Залишилось:         2" in capsys.readouterr().out


def test_two_sources_share_deduplication(
    jsonl_file: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    copy = tmp_path / "copy.jsonl"
    copy.write_text(jsonl_file.read_text(encoding="utf-8"), encoding="utf-8")

    main([str(jsonl_file), str(copy), "--log-level", "ERROR"])

    out = capsys.readouterr().out
    assert "Прочитано записів:  8" in out
    assert "Залишилось:         2" in out
    assert "з jsonl: 2" in out


def test_flag_beats_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    levels: list[str] = []
    monkeypatch.setattr("flatradar.cli.setup", levels.append)
    monkeypatch.setenv("LOG_LEVEL", "ERROR")

    main([str(DATA), "--log-level", "DEBUG"])

    assert levels == ["INFO", "DEBUG"]


def test_db_option_stores_listings_and_second_run_writes_nothing(
    jsonl_file: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db = tmp_path / "out" / "flatradar.db"

    main([str(jsonl_file), "--db", str(db), "--log-level", "ERROR"])
    first = capsys.readouterr().out
    main([str(jsonl_file), "--db", str(db), "--log-level", "ERROR"])
    second = capsys.readouterr().out

    assert "Записано в базу:    2" in first
    assert "Записано в базу:    0" in second
    assert db.exists()


def test_without_db_option_nothing_is_stored(
    jsonl_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    main([str(jsonl_file), "--log-level", "ERROR"])

    assert "Записано в базу" not in capsys.readouterr().out


def api_client(pages: list[list[dict[str, Any]]]) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        number = int(request.url.params["page"])
        items = pages[number - 1] if number <= len(pages) else []
        return httpx.Response(200, json={"items": items})

    return httpx.Client(transport=httpx.MockTransport(handler), base_url="http://api.test")


@pytest.fixture
def mock_api(monkeypatch: pytest.MonkeyPatch, rows: list[dict[str, Any]]) -> list[tuple[str, str]]:
    calls: list[tuple[str, str]] = []

    def fake_make_client(base_url: str, token: str = "") -> httpx.Client:
        calls.append((base_url, token))
        return api_client([rows])

    monkeypatch.setattr("flatradar.cli.make_client", fake_make_client)
    return calls


def test_api_url_reads_from_api_only(
    mock_api: list[tuple[str, str]], capsys: pytest.CaptureFixture[str]
) -> None:
    main(["--api-url", "http://api.test", "--log-level", "ERROR"])

    out = capsys.readouterr().out
    assert "Залишилось:         2" in out
    assert "з api: 2" in out
    assert mock_api == [("http://api.test", "")]


def test_file_and_api_are_read_in_one_run(
    mock_api: list[tuple[str, str]], jsonl_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    main([str(jsonl_file), "--api-url", "http://api.test", "--log-level", "ERROR"])

    out = capsys.readouterr().out
    assert "Прочитано записів:  8" in out
    assert "Дублікатів:         4" in out
    assert "Залишилось:         2" in out


def test_api_url_can_come_from_environment(
    mock_api: list[tuple[str, str]],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("API_BASE_URL", "http://env.test")

    main(["--log-level", "ERROR"])

    assert mock_api == [("http://env.test", "")]
    assert "з api: 2" in capsys.readouterr().out


def test_token_goes_to_client_but_only_masked_to_log(
    mock_api: list[tuple[str, str]],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("API_TOKEN", "super-secret-token-4417")

    main(["--api-url", "http://api.test"])

    out = capsys.readouterr().out
    assert mock_api == [("http://api.test", "super-secret-token-4417")]
    assert "API source: http://api.test (token *******************4417)" in out
    assert "super-secret" not in out


def test_api_failure_exits_with_code_1(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(404))
    client = httpx.Client(transport=transport, base_url="http://api.test")
    monkeypatch.setattr("flatradar.cli.make_client", lambda base_url, token="": client)

    with pytest.raises(SystemExit) as info:
        main(["--api-url", "http://api.test", "--log-level", "ERROR"])

    assert info.value.code == 1
    assert "HTTP 404" in capsys.readouterr().out
    assert client.is_closed


def test_httpx_request_log_does_not_flood_the_journal(
    mock_api: list[tuple[str, str]], capsys: pytest.CaptureFixture[str]
) -> None:
    main(["--api-url", "http://api.test", "--log-level", "DEBUG"])

    assert logging.getLogger("httpx").level == logging.WARNING
    assert "HTTP Request" not in capsys.readouterr().out


def test_async_api_option_reads_in_parallel_and_matches_sequential(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], rows: list[dict[str, Any]]
) -> None:
    captured: dict[str, int] = {}

    async def handler(request: httpx.Request) -> httpx.Response:
        page = int(request.url.params["page"])
        items = rows if page == 1 else []
        return httpx.Response(200, json={"items": items, "total": len(rows)})

    def fake_make_async_client(
        base_url: str, token: str = "", concurrency: int = 10
    ) -> httpx.AsyncClient:
        captured["concurrency"] = concurrency
        return httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url=base_url)

    monkeypatch.setattr("flatradar.cli.make_async_client", fake_make_async_client)

    main(
        [
            "--api-url",
            "http://api.test",
            "--async-api",
            "--concurrency",
            "4",
            "--log-level",
            "ERROR",
        ]
    )

    out = capsys.readouterr().out
    assert captured == {"concurrency": 4}
    assert "Залишилось:         2" in out
    assert "з async_api: 2" in out


def test_concurrency_defaults_to_setting(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    captured: dict[str, int] = {}

    def fake_make_async_client(
        base_url: str, token: str = "", concurrency: int = 10
    ) -> httpx.AsyncClient:
        captured["concurrency"] = concurrency
        transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"items": []}))
        return httpx.AsyncClient(transport=transport, base_url=base_url)

    monkeypatch.setattr("flatradar.cli.make_async_client", fake_make_async_client)
    monkeypatch.setenv("CONCURRENCY", "7")

    main(["--api-url", "http://api.test", "--async-api", "--log-level", "ERROR"])

    assert captured == {"concurrency": 7}
