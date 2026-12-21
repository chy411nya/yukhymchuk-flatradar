import asyncio
import logging
from collections.abc import Awaitable, Callable, Mapping

import httpx

from flatradar.errors import SourceError
from flatradar.sources.http_client import (
    DEFAULT_TIMEOUT,
    RETRYABLE_STATUS,
    RetryPolicy,
    wait_time,
)

logger = logging.getLogger(__name__)

Sleeper = Callable[[float], Awaitable[None]]


def make_async_client(base_url: str, token: str = "", concurrency: int = 10) -> httpx.AsyncClient:
    """Один асинхронний клієнт на прогін; пул з'єднань узгоджено із семафором."""
    headers = {"Accept": "application/json", "User-Agent": "flatradar/0.1"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    limits = httpx.Limits(max_connections=concurrency, max_keepalive_connections=concurrency)
    return httpx.AsyncClient(
        base_url=base_url, headers=headers, timeout=DEFAULT_TIMEOUT, limits=limits
    )


async def aget_with_retries(
    client: httpx.AsyncClient,
    url: str,
    policy: RetryPolicy,
    params: Mapping[str, str | int] | None = None,
    sleep: Sleeper = asyncio.sleep,
) -> httpx.Response:
    last_error: Exception | None = None

    for attempt in range(1, policy.attempts + 1):
        try:
            response = await client.get(url, params=params)
        except httpx.TransportError as exc:
            last_error = exc
            logger.warning("%s: network error (%s), attempt %d", url, type(exc).__name__, attempt)
            if attempt == policy.attempts:
                break
            await sleep(policy.delay(attempt))
            continue

        if response.status_code not in RETRYABLE_STATUS:
            if response.is_error:
                raise SourceError(f"{url} -> HTTP {response.status_code}")
            return response

        logger.warning("%s -> HTTP %d, attempt %d", url, response.status_code, attempt)
        if attempt == policy.attempts:
            break
        await sleep(wait_time(response, policy, attempt))

    raise SourceError(f"{url}: exhausted {policy.attempts} attempts") from last_error
