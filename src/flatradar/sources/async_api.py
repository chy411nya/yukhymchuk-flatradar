import asyncio
import json
import logging
import math
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

import httpx

from flatradar.errors import SourceError
from flatradar.sources.async_client import Sleeper, aget_with_retries
from flatradar.sources.http_client import RetryPolicy

logger = logging.getLogger(__name__)

MAX_PAGES = 1000


def _loop_is_running() -> bool:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return False
    return True


@dataclass(frozen=True, slots=True)
class PageData:
    items: list[dict[str, Any]]
    total: int | None


class AsyncApiSource:
    """Читає сторінки API паралельно; назовні виглядає як звичайне синхронне джерело."""

    name = "async_api"

    def __init__(
        self,
        client: httpx.AsyncClient,
        path: str = "/listings",
        policy: RetryPolicy | None = None,
        page_size: int = 100,
        concurrency: int = 10,
        sleep: Sleeper | None = None,
    ) -> None:
        if concurrency < 1:
            raise ValueError("concurrency must be at least 1")
        self._client = client
        self._path = path
        self._policy = policy or RetryPolicy()
        self._page_size = page_size
        self._concurrency = concurrency
        self._sleep = sleep

    def read(self) -> Iterator[dict[str, Any]]:
        """Міст у синхронний світ: конвеєр не знає про асинхронність.

        Джерело володіє клієнтом: закриває його в тому самому циклі подій, де він працював.
        """
        if _loop_is_running():
            raise RuntimeError(
                "read() cannot be used inside a running event loop; await fetch_all() instead"
            )
        yield from asyncio.run(self._collect())

    async def _collect(self) -> list[dict[str, Any]]:
        try:
            return await self.fetch_all()
        finally:
            await self._client.aclose()

    async def fetch_all(self) -> list[dict[str, Any]]:
        """Збирає всі сторінки; повертає записи в порядку сторінок."""
        first = await self._fetch_page(1)
        if not first.items:
            return []
        if first.total is None:
            if len(first.items) < self._page_size:
                return first.items
            raise SourceError(
                f"{self._path}: server does not report total, cannot read in parallel"
            )

        pages = math.ceil(first.total / self._page_size)
        if pages > MAX_PAGES:
            raise SourceError(f"page limit of {MAX_PAGES} exceeded")
        if pages <= 1:
            return first.items

        semaphore = asyncio.Semaphore(self._concurrency)

        async def one(number: int) -> list[dict[str, Any]]:
            async with semaphore:
                return (await self._fetch_page(number)).items

        logger.info("pages: %d, concurrent requests: %d", pages, self._concurrency)
        try:
            async with asyncio.TaskGroup() as group:
                tasks = [group.create_task(one(n)) for n in range(2, pages + 1)]
        except ExceptionGroup as failure:
            raise failure.exceptions[0] from failure
        rest = [task.result() for task in tasks]

        items = list(first.items)
        for page_items in rest:
            items.extend(page_items)
        return items

    async def _fetch_page(self, page: int) -> PageData:
        extra = {"sleep": self._sleep} if self._sleep else {}
        response = await aget_with_retries(
            self._client,
            self._path,
            self._policy,
            params={"page": page, "per_page": self._page_size},
            **extra,
        )
        try:
            payload = response.json()
        except json.JSONDecodeError as exc:
            raise SourceError(f"{self._path}: response is not valid JSON") from exc
        return self._parse(payload)

    def _parse(self, payload: Any) -> PageData:
        if isinstance(payload, list):
            return PageData(payload, None)
        if isinstance(payload, dict) and isinstance(payload.get("items"), list):
            total = payload.get("total")
            return PageData(payload["items"], total if isinstance(total, int) else None)
        raise SourceError(f"{self._path}: unexpected response structure")
