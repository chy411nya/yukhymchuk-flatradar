from typing import Any

import httpx
import pytest

from flatradar.errors import SourceError
from flatradar.sources import api as api_module
from flatradar.sources.api import ApiSource
from flatradar.sources.http_client import RetryPolicy

FAST = RetryPolicy(attempts=2, backoff_base=0.0, backoff_max=0.0, jitter=0.0)


def listings(count: int, start: int = 0) -> list[dict[str, Any]]:
    return [
        {
            "title": f"квартира {i}",
            "district": "Центр",
            "price": "1000",
            "area": "10",
            "location": "Київ",
        }
        for i in range(start, start + count)
    ]


def pages_client(pages: list[Any]) -> tuple[httpx.Client, list[httpx.Request]]:
    """Клієнт, який віддає сторінки за номером із параметра page."""
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        number = int(request.url.params["page"])
        payload = pages[number - 1] if number <= len(pages) else {"items": []}
        return httpx.Response(200, json=payload)

    return httpx.Client(transport=httpx.MockTransport(handler), base_url="http://api.test"), seen


def test_reads_all_pages_until_empty() -> None:
    client, seen = pages_client([{"items": listings(2)}, {"items": listings(2, 2)}, {"items": []}])

    rows = list(ApiSource(client, policy=FAST, per_page=2).read())

    assert [r["title"] for r in rows] == [f"квартира {i}" for i in range(4)]
    assert len(seen) == 3


def test_reading_is_lazy() -> None:
    """Перша сторінка не має тягнути за собою решту."""
    client, seen = pages_client([{"items": listings(2)}, {"items": listings(2, 2)}, {"items": []}])

    first = next(iter(ApiSource(client, policy=FAST).read()))

    assert first["title"] == "квартира 0"
    assert len(seen) == 1


def test_page_parameters_are_sent() -> None:
    client, seen = pages_client([{"items": listings(1)}, {"items": []}])

    list(ApiSource(client, policy=FAST, per_page=50).read())

    assert dict(seen[0].url.params) == {"page": "1", "per_page": "50"}
    assert seen[1].url.params["page"] == "2"


def test_plain_list_response_is_accepted() -> None:
    client, _ = pages_client([listings(2), []])

    assert len(list(ApiSource(client, policy=FAST).read())) == 2


@pytest.mark.parametrize("payload", ["text", 42, {"other": 1}, {"items": "x"}])
def test_unexpected_structure_is_source_error(payload: Any) -> None:
    client, _ = pages_client([payload])

    with pytest.raises(SourceError, match="unexpected response structure"):
        list(ApiSource(client, policy=FAST).read())


def test_invalid_json_is_source_error_with_cause() -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(200, text="<html>no</html>"))
    client = httpx.Client(transport=transport, base_url="http://api.test")

    with pytest.raises(SourceError, match="not valid JSON") as info:
        list(ApiSource(client, policy=FAST).read())

    assert info.value.__cause__ is not None


def test_http_errors_become_source_errors() -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(404))
    client = httpx.Client(transport=transport, base_url="http://api.test")

    with pytest.raises(SourceError, match="HTTP 404"):
        list(ApiSource(client, policy=FAST).read())


def test_page_limit_stops_endless_server(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(api_module, "MAX_PAGES", 3)
    transport = httpx.MockTransport(
        lambda request: httpx.Response(200, json={"items": listings(1)})
    )
    client = httpx.Client(transport=transport, base_url="http://api.test")

    with pytest.raises(SourceError, match="page limit of 3 exceeded"):
        list(ApiSource(client, policy=FAST).read())


def test_retry_inside_source_uses_injected_sleep() -> None:
    answers = [httpx.Response(500), httpx.Response(200, json={"items": []})]
    transport = httpx.MockTransport(lambda request: answers.pop(0))
    client = httpx.Client(transport=transport, base_url="http://api.test")
    waits: list[float] = []

    rows = list(ApiSource(client, policy=FAST, sleep=waits.append).read())

    assert rows == []
    assert len(waits) == 1


def test_source_satisfies_the_source_protocol() -> None:
    from flatradar.services.ports import Source

    client, _ = pages_client([{"items": []}])
    source: Source = ApiSource(client, policy=FAST)

    assert source.name == "api"
    assert list(source.read()) == []
