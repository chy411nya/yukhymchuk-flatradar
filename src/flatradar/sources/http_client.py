import logging
import random
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

import httpx

from flatradar.errors import SourceError

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT = httpx.Timeout(connect=3.0, read=10.0, write=10.0, pool=3.0)
RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504})


@dataclass(frozen=True, slots=True)
class RetryPolicy:
    """Скільки разів пробувати і скільки чекати між спробами."""

    attempts: int = 4
    backoff_base: float = 0.5
    backoff_max: float = 8.0
    jitter: float = 0.1
    retry_after_max: float = 60.0

    def delay(self, attempt: int) -> float:
        """Експоненційна витримка з невеликим випадковим зсувом."""
        raw: float = min(self.backoff_base * 2.0 ** (attempt - 1), self.backoff_max)
        return raw + random.uniform(0.0, self.jitter * raw)


def make_client(base_url: str, token: str = "") -> httpx.Client:
    """Один клієнт на весь прогін: з'єднання перевикористовуються."""
    headers = {"Accept": "application/json", "User-Agent": "flatradar/0.1"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return httpx.Client(base_url=base_url, headers=headers, timeout=DEFAULT_TIMEOUT)


def retry_after(response: httpx.Response) -> float | None:
    value = response.headers.get("Retry-After")
    if value is None:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        pass
    try:
        moment = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return max(0.0, (moment - datetime.now(UTC)).total_seconds())


def wait_time(response: httpx.Response, policy: RetryPolicy, attempt: int) -> float:
    """Retry-After має пріоритет, але не довший за retry_after_max; 0 означає «можна одразу»."""
    requested = retry_after(response)
    if requested is None:
        return policy.delay(attempt)
    return min(requested, policy.retry_after_max)


def get_with_retries(
    client: httpx.Client,
    url: str,
    policy: RetryPolicy,
    params: Mapping[str, str | int] | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> httpx.Response:
    last_error: Exception | None = None

    for attempt in range(1, policy.attempts + 1):
        try:
            response = client.get(url, params=params)
        except httpx.TransportError as exc:
            last_error = exc
            logger.warning("%s: network error (%s), attempt %d", url, type(exc).__name__, attempt)
            if attempt == policy.attempts:
                break
            sleep(policy.delay(attempt))
            continue

        if response.status_code not in RETRYABLE_STATUS:
            if response.is_error:
                raise SourceError(f"{url} -> HTTP {response.status_code}")
            return response

        logger.warning("%s -> HTTP %d, attempt %d", url, response.status_code, attempt)
        if attempt == policy.attempts:
            break
        sleep(wait_time(response, policy, attempt))

    raise SourceError(f"{url}: exhausted {policy.attempts} attempts") from last_error
