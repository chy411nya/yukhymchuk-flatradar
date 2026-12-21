import asyncio
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime

import httpx
import pytest

from flatradar.errors import SourceError
from flatradar.sources import async_client, http_client
from flatradar.sources.async_client import aget_with_retries, make_async_client
from flatradar.sources.http_client import RETRYABLE_STATUS, RetryPolicy

NO_JITTER = RetryPolicy(attempts=4, backoff_base=0.5, backoff_max=8.0, jitter=0.0)


class Recorder:
    """Замість справжнього очікування запам'ятовує, скільки б ми спали."""

    def __init__(self) -> None:
        self.waits: list[float] = []

    async def __call__(self, seconds: float) -> None:
        self.waits.append(seconds)


def status(code: int, headers: dict[str, str] | None = None) -> httpx.Response:
    return httpx.Response(code, headers=headers, json={})


def ok() -> httpx.Response:
    return httpx.Response(200, json={"items": []})


def client_returning(
    *responses: httpx.Response | Exception,
) -> tuple[httpx.AsyncClient, list[str]]:
    queue = list(responses)
    seen: list[str] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        item = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(item, Exception):
            raise item
        return item

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="http://api.test")
    return client, seen


def get(
    client: httpx.AsyncClient, policy: RetryPolicy = NO_JITTER, sleep: Recorder | None = None
) -> httpx.Response:
    async def run() -> httpx.Response:
        async with client:
            return await aget_with_retries(client, "/x", policy, sleep=sleep or Recorder())

    return asyncio.run(run())


def test_policy_is_shared_not_copied() -> None:
    namespace = vars(async_client)
    assert namespace["RETRYABLE_STATUS"] is http_client.RETRYABLE_STATUS
    assert namespace["RetryPolicy"] is http_client.RetryPolicy
    assert namespace["wait_time"] is http_client.wait_time


def test_successful_request_is_made_exactly_once() -> None:
    client, seen = client_returning(ok())
    sleep = Recorder()

    assert get(client, sleep=sleep).status_code == 200

    assert len(seen) == 1
    assert sleep.waits == []


@pytest.mark.parametrize("code", sorted(RETRYABLE_STATUS))
def test_retryable_status_is_retried(code: int) -> None:
    client, seen = client_returning(status(code), ok())

    assert get(client).status_code == 200
    assert len(seen) == 2


@pytest.mark.parametrize("code", [400, 401, 403, 404, 422])
def test_client_errors_are_not_retried(code: int) -> None:
    client, seen = client_returning(status(code), ok())

    with pytest.raises(SourceError, match=f"HTTP {code}"):
        get(client)

    assert len(seen) == 1


def test_gives_up_after_all_attempts() -> None:
    client, seen = client_returning(status(503))
    sleep = Recorder()

    with pytest.raises(SourceError, match="exhausted 4 attempts"):
        get(client, sleep=sleep)

    assert len(seen) == 4
    assert len(sleep.waits) == 3


def test_network_errors_are_retried_and_cause_is_kept() -> None:
    client, seen = client_returning(httpx.ConnectError("boom"))

    with pytest.raises(SourceError) as info:
        get(client)

    assert isinstance(info.value.__cause__, httpx.ConnectError)
    assert len(seen) == 4


def test_backoff_grows_exponentially() -> None:
    client, _ = client_returning(status(500), status(500), ok())
    sleep = Recorder()

    get(client, sleep=sleep)

    assert sleep.waits == [0.5, 1.0]


def test_retry_after_beats_own_backoff() -> None:
    client, _ = client_returning(status(429, {"Retry-After": "7"}), ok())
    sleep = Recorder()

    get(client, sleep=sleep)

    assert sleep.waits == [7.0]


def test_retry_after_date_is_honoured() -> None:
    moment = datetime.now(UTC) + timedelta(seconds=30)
    client, _ = client_returning(
        status(503, {"Retry-After": format_datetime(moment, usegmt=True)}), ok()
    )
    sleep = Recorder()

    get(client, sleep=sleep)

    assert 25 <= sleep.waits[0] <= 30


def test_retry_after_is_capped_and_zero_means_no_wait() -> None:
    huge, _ = client_returning(status(503, {"Retry-After": "86400"}), ok())
    zero, _ = client_returning(status(429, {"Retry-After": "0"}), ok())
    policy = RetryPolicy(jitter=0.0, retry_after_max=60.0)
    sleep_huge, sleep_zero = Recorder(), Recorder()

    get(huge, policy, sleep_huge)
    get(zero, policy, sleep_zero)

    assert sleep_huge.waits == [60.0]
    assert sleep_zero.waits == [0.0]


def test_waiting_does_not_block_the_event_loop() -> None:
    """Пауза між спробами має звільняти цикл подій для інших задач."""
    client, _ = client_returning(status(500), ok())
    order: list[str] = []

    async def go() -> list[str]:
        async def neighbour() -> None:
            await asyncio.sleep(0.01)
            order.append("сусідня задача")

        async def request() -> None:
            async with client:
                await aget_with_retries(client, "/x", NO_JITTER, sleep=asyncio.sleep)
            order.append("запит")

        fast = RetryPolicy(attempts=2, backoff_base=0.1, backoff_max=0.1, jitter=0.0)
        async with client:
            task = asyncio.create_task(aget_with_retries(client, "/x", fast, sleep=asyncio.sleep))
            await neighbour()
            await task
        order.append("запит")
        return order

    assert asyncio.run(go()) == ["сусідня задача", "запит"]


def test_async_client_limits_match_concurrency() -> None:
    client = make_async_client("http://api.test", concurrency=7)

    pool = client._transport._pool  # type: ignore[attr-defined]
    assert pool._max_connections == 7
    assert pool._max_keepalive_connections == 7
    asyncio.run(client.aclose())


def test_async_client_has_separate_timeouts() -> None:
    client = make_async_client("http://api.test")

    assert (client.timeout.connect, client.timeout.read) == (3.0, 10.0)
    asyncio.run(client.aclose())


def test_token_is_sent_as_bearer_header() -> None:
    client = make_async_client("http://api.test", token="secret-123")

    assert client.headers["Authorization"] == "Bearer secret-123"
    asyncio.run(client.aclose())


def test_no_authorization_header_without_token() -> None:
    client = make_async_client("http://api.test")

    assert "Authorization" not in client.headers
    asyncio.run(client.aclose())
