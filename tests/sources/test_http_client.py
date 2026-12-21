from datetime import UTC, datetime, timedelta
from email.utils import format_datetime
from typing import Any

import httpx
import pytest

from flatradar.errors import SourceError
from flatradar.sources.http_client import (
    RETRYABLE_STATUS,
    RetryPolicy,
    get_with_retries,
    make_client,
    retry_after,
)

NO_JITTER = RetryPolicy(attempts=4, backoff_base=0.5, backoff_max=8.0, jitter=0.0)


class Recorder:
    """Замість справжнього очікування запам'ятовує, скільки б ми спали."""

    def __init__(self) -> None:
        self.waits: list[float] = []

    def __call__(self, seconds: float) -> None:
        self.waits.append(seconds)


def status(code: int, headers: dict[str, str] | None = None) -> httpx.Response:
    return httpx.Response(code, headers=headers, json={})


def ok() -> httpx.Response:
    return httpx.Response(200, json={"items": []})


def client_returning(*responses: httpx.Response | Exception) -> tuple[httpx.Client, list[str]]:
    """Клієнт, який віддає задані відповіді по черзі й запам'ятовує запити."""
    queue = list(responses)
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        item = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(item, Exception):
            raise item
        return item

    client = httpx.Client(transport=httpx.MockTransport(handler), base_url="http://api.test")
    return client, seen


def test_successful_request_is_made_exactly_once() -> None:
    client, seen = client_returning(ok())
    sleep = Recorder()

    response = get_with_retries(client, "/listings", NO_JITTER, sleep=sleep)

    assert response.status_code == 200
    assert len(seen) == 1
    assert sleep.waits == []


@pytest.mark.parametrize("code", sorted(RETRYABLE_STATUS))
def test_retryable_status_is_retried(code: int) -> None:
    client, seen = client_returning(status(code), ok())

    response = get_with_retries(client, "/x", NO_JITTER, sleep=Recorder())

    assert response.status_code == 200
    assert len(seen) == 2


@pytest.mark.parametrize("code", [400, 401, 403, 404, 422])
def test_client_errors_are_not_retried(code: int) -> None:
    client, seen = client_returning(status(code), ok())

    with pytest.raises(SourceError, match=f"HTTP {code}"):
        get_with_retries(client, "/x", NO_JITTER, sleep=Recorder())

    assert len(seen) == 1


def test_gives_up_after_all_attempts() -> None:
    client, seen = client_returning(status(503))
    sleep = Recorder()

    with pytest.raises(SourceError, match="exhausted 4 attempts"):
        get_with_retries(client, "/x", NO_JITTER, sleep=sleep)

    assert len(seen) == 4
    assert len(sleep.waits) == 3


def test_network_errors_are_retried_and_cause_is_kept() -> None:
    error = httpx.ConnectError("boom")
    client, seen = client_returning(error)

    with pytest.raises(SourceError) as info:
        get_with_retries(client, "/x", NO_JITTER, sleep=Recorder())

    assert isinstance(info.value.__cause__, httpx.ConnectError)
    assert len(seen) == 4


def test_network_error_then_success() -> None:
    client, _ = client_returning(httpx.ReadTimeout("slow"), ok())

    assert get_with_retries(client, "/x", NO_JITTER, sleep=Recorder()).status_code == 200


def test_backoff_grows_exponentially() -> None:
    client, _ = client_returning(status(500), status(500), ok())
    sleep = Recorder()

    get_with_retries(client, "/x", NO_JITTER, sleep=sleep)

    assert sleep.waits == [0.5, 1.0]


def test_backoff_is_capped() -> None:
    policy = RetryPolicy(attempts=10, backoff_base=1.0, backoff_max=4.0, jitter=0.0)

    assert [policy.delay(n) for n in range(1, 6)] == [1.0, 2.0, 4.0, 4.0, 4.0]


def test_jitter_stays_within_bounds() -> None:
    policy = RetryPolicy(backoff_base=1.0, backoff_max=8.0, jitter=0.1)

    delays = {policy.delay(2) for _ in range(200)}

    assert all(2.0 <= value <= 2.2 for value in delays)
    assert len(delays) > 1


def test_retry_after_seconds_beats_own_backoff() -> None:
    client, _ = client_returning(status(429, {"Retry-After": "7"}), ok())
    sleep = Recorder()

    get_with_retries(client, "/x", NO_JITTER, sleep=sleep)

    assert sleep.waits == [7.0]


def test_retry_after_http_date() -> None:
    moment = datetime.now(UTC) + timedelta(seconds=30)
    response = status(503, {"Retry-After": format_datetime(moment, usegmt=True)})

    value = retry_after(response)

    assert value is not None
    assert 25 <= value <= 30


@pytest.mark.parametrize(
    ("header", "expected"),
    [(None, None), ("2", 2.0), ("-5", 0.0), ("not a date", None)],
)
def test_retry_after_forms(header: str | None, expected: float | None) -> None:
    headers = {"Retry-After": header} if header is not None else None

    assert retry_after(status(429, headers)) == expected


def test_retry_after_past_date_is_zero() -> None:
    moment = datetime.now(UTC) - timedelta(seconds=60)

    assert retry_after(status(503, {"Retry-After": format_datetime(moment, usegmt=True)})) == 0.0


def test_client_has_separate_timeouts() -> None:
    client = make_client("http://api.test")

    timeout: Any = client.timeout
    assert (timeout.connect, timeout.read) == (3.0, 10.0)
    assert client.timeout.connect != client.timeout.read


def test_token_is_sent_as_bearer_header() -> None:
    client = make_client("http://api.test", token="secret-123")

    assert client.headers["Authorization"] == "Bearer secret-123"


def test_no_authorization_header_without_token() -> None:
    assert "Authorization" not in make_client("http://api.test").headers


def test_retry_after_date_without_timezone_is_treated_as_utc() -> None:
    value = retry_after(status(503, {"Retry-After": "Wed, 01 Jan 2031 00:00:00 -0000"}))

    assert value is not None
    assert value > 0


def test_retry_after_zero_means_no_wait() -> None:
    client, _ = client_returning(status(429, {"Retry-After": "0"}), ok())
    sleep = Recorder()

    get_with_retries(client, "/x", NO_JITTER, sleep=sleep)

    assert sleep.waits == [0.0]


def test_retry_after_is_capped_by_policy() -> None:
    client, _ = client_returning(status(503, {"Retry-After": "86400"}), ok())
    sleep = Recorder()
    policy = RetryPolicy(jitter=0.0, retry_after_max=60.0)

    get_with_retries(client, "/x", policy, sleep=sleep)

    assert sleep.waits == [60.0]
