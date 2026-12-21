import asyncio
import time
from collections import Counter
from typing import Any

import httpx
import pytest

from flatradar.errors import SourceError
from flatradar.sources import async_api
from flatradar.sources.api import ApiSource
from flatradar.sources.async_api import AsyncApiSource
from flatradar.sources.http_client import RetryPolicy

FAST = RetryPolicy(attempts=2, backoff_base=0.0, backoff_max=0.0, jitter=0.0)


def make_rows(count: int) -> list[dict[str, Any]]:
    return [
        {"title": f"квартира {i}", "district": "Центр", "price": "1000", "area": "10", "city": "К"}
        for i in range(count)
    ]


class Recorder:
    """Підставний сервер: віддає сторінки й рахує, скільки запитів виконується одночасно."""

    def __init__(
        self,
        total: int = 250,
        page_size: int = 100,
        latency: float = 0.01,
        report_total: bool = True,
        fail_page: int | None = None,
    ) -> None:
        self.rows = make_rows(total)
        self.page_size = page_size
        self.latency = latency
        self.report_total = report_total
        self.fail_page = fail_page
        self.in_flight = 0
        self.peak = 0
        self.pages: Counter[int] = Counter()

    async def handler(self, request: httpx.Request) -> httpx.Response:
        self.in_flight += 1
        self.peak = max(self.peak, self.in_flight)
        try:
            page = int(request.url.params["page"])
            self.pages[page] += 1
            await asyncio.sleep(self.latency)
            if page == self.fail_page:
                return httpx.Response(404)
            start = (page - 1) * self.page_size
            body: dict[str, Any] = {"items": self.rows[start : start + self.page_size]}
            if self.report_total:
                body["total"] = len(self.rows)
            return httpx.Response(200, json=body)
        finally:
            self.in_flight -= 1

    def client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            transport=httpx.MockTransport(self.handler), base_url="http://api.test"
        )


def collect(recorder: Recorder, **kwargs: Any) -> list[dict[str, Any]]:
    async def run() -> list[dict[str, Any]]:
        async with recorder.client() as client:
            source = AsyncApiSource(client, policy=FAST, page_size=recorder.page_size, **kwargs)
            return await source.fetch_all()

    return asyncio.run(run())


def test_all_pages_are_collected() -> None:
    assert len(collect(Recorder(total=250))) == 250


def test_order_matches_sequential_reading() -> None:
    recorder = Recorder(total=250)
    parallel = collect(recorder)

    sequential_client = httpx.Client(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(
                200,
                json={
                    "items": recorder.rows[
                        (int(request.url.params["page"]) - 1) * 100 : int(
                            request.url.params["page"]
                        )
                        * 100
                    ]
                },
            )
        ),
        base_url="http://api.test",
    )
    sequential = list(ApiSource(sequential_client, policy=FAST).read())

    assert parallel == sequential


def test_every_page_is_requested_exactly_once() -> None:
    recorder = Recorder(total=450)

    collect(recorder)

    assert recorder.pages == {1: 1, 2: 1, 3: 1, 4: 1, 5: 1}


def test_semaphore_limits_simultaneous_requests() -> None:
    """Понад задану межу одночасних запитів бути не має."""
    recorder = Recorder(total=2000, latency=0.02)

    collect(recorder, concurrency=3)

    assert 1 < recorder.peak <= 3


def test_concurrency_one_is_sequential() -> None:
    recorder = Recorder(total=500)

    collect(recorder, concurrency=1)

    assert recorder.peak == 1


def test_parallel_reading_is_faster_than_sequential() -> None:
    latency = 0.05
    recorder = Recorder(total=1000, latency=latency)

    started = time.perf_counter()
    collect(recorder, concurrency=10)
    elapsed = time.perf_counter() - started

    assert elapsed < 10 * latency * 0.6


def test_empty_first_page_gives_empty_result() -> None:
    assert collect(Recorder(total=0)) == []


def test_single_short_page_needs_no_other_requests() -> None:
    recorder = Recorder(total=30)

    assert len(collect(recorder)) == 30
    assert sum(recorder.pages.values()) == 1


def test_missing_total_with_full_first_page_is_a_clear_error() -> None:
    with pytest.raises(SourceError, match="does not report total"):
        collect(Recorder(total=250, report_total=False))


def test_missing_total_with_short_first_page_is_fine() -> None:
    assert len(collect(Recorder(total=40, report_total=False))) == 40


def test_error_on_any_page_stops_the_whole_collection() -> None:
    with pytest.raises(SourceError, match="HTTP 404"):
        collect(Recorder(total=500, fail_page=3))


def test_plain_list_response_is_accepted() -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=make_rows(5)))

    async def run() -> list[dict[str, Any]]:
        async with httpx.AsyncClient(transport=transport, base_url="http://api.test") as client:
            return await AsyncApiSource(client, policy=FAST).fetch_all()

    assert len(asyncio.run(run())) == 5


@pytest.mark.parametrize("payload", ["text", 42, {"other": 1}, {"items": "x"}])
def test_unexpected_structure_is_source_error(payload: Any) -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=payload))

    async def run() -> list[dict[str, Any]]:
        async with httpx.AsyncClient(transport=transport, base_url="http://api.test") as client:
            return await AsyncApiSource(client, policy=FAST).fetch_all()

    with pytest.raises(SourceError, match="unexpected response structure"):
        asyncio.run(run())


def test_invalid_json_is_source_error_with_cause() -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(200, text="<html>no</html>"))

    async def run() -> list[dict[str, Any]]:
        async with httpx.AsyncClient(transport=transport, base_url="http://api.test") as client:
            return await AsyncApiSource(client, policy=FAST).fetch_all()

    with pytest.raises(SourceError, match="not valid JSON") as info:
        asyncio.run(run())

    assert info.value.__cause__ is not None


def test_page_limit_is_enforced(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(async_api, "MAX_PAGES", 3)

    with pytest.raises(SourceError, match="page limit of 3 exceeded"):
        collect(Recorder(total=1000))


def test_read_bridges_to_synchronous_world_and_closes_client() -> None:
    recorder = Recorder(total=250)
    client = recorder.client()

    rows = list(AsyncApiSource(client, policy=FAST).read())

    assert len(rows) == 250
    assert client.is_closed


def test_read_cannot_be_used_inside_a_running_loop() -> None:
    recorder = Recorder(total=10)

    async def run() -> None:
        source = AsyncApiSource(recorder.client(), policy=FAST)
        with pytest.raises(RuntimeError, match="running event loop"):
            list(source.read())

    asyncio.run(run())


def test_concurrency_must_be_positive() -> None:
    with pytest.raises(ValueError, match="at least 1"):
        AsyncApiSource(Recorder().client(), concurrency=0)


def test_retry_inside_pages_uses_injected_sleep() -> None:
    answers = [httpx.Response(500), httpx.Response(200, json={"items": [], "total": 0})]

    async def handler(request: httpx.Request) -> httpx.Response:
        return answers.pop(0)

    waits: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        waits.append(seconds)

    async def run() -> list[dict[str, Any]]:
        client = httpx.AsyncClient(
            transport=httpx.MockTransport(handler), base_url="http://api.test"
        )
        async with client:
            source = AsyncApiSource(client, policy=FAST, sleep=fake_sleep)
            return await source.fetch_all()

    assert asyncio.run(run()) == []
    assert len(waits) == 1


def test_source_satisfies_the_source_protocol() -> None:
    from flatradar.services.ports import Source

    source: Source = AsyncApiSource(Recorder(total=0).client(), policy=FAST)

    assert source.name == "async_api"


def test_first_error_cancels_remaining_page_requests() -> None:
    recorder = Recorder(total=3000, latency=0.05, fail_page=2)

    with pytest.raises(SourceError, match="HTTP 404"):
        collect(recorder, concurrency=2)

    assert len(recorder.pages) < 30
