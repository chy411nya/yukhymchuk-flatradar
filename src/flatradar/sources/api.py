import json
import logging
from collections.abc import Callable, Iterator
from typing import Any

import httpx

from flatradar.errors import SourceError
from flatradar.sources.http_client import RetryPolicy, get_with_retries

logger = logging.getLogger(__name__)

MAX_PAGES = 1000


class ApiSource:
    """Читає оголошення сторінками, доки сервер їх віддає."""

    name = "api"

    def __init__(
        self,
        client: httpx.Client,
        path: str = "/listings",
        policy: RetryPolicy | None = None,
        per_page: int = 100,
        sleep: Callable[[float], None] | None = None,
    ) -> None:
        self._client = client
        self._path = path
        self._policy = policy or RetryPolicy()
        self._per_page = per_page
        self._sleep = sleep

    def read(self) -> Iterator[dict[str, Any]]:
        for page in range(1, MAX_PAGES + 1):
            items = self._fetch_page(page)
            if not items:
                logger.info("page %d is empty: reading finished", page)
                return
            logger.debug("page %d: %d records", page, len(items))
            yield from items
        raise SourceError(f"page limit of {MAX_PAGES} exceeded")

    def _fetch_page(self, page: int) -> list[dict[str, Any]]:
        extra = {"sleep": self._sleep} if self._sleep else {}
        response = get_with_retries(
            self._client,
            self._path,
            self._policy,
            params={"page": page, "per_page": self._per_page},
            **extra,
        )
        try:
            payload = response.json()
        except json.JSONDecodeError as exc:
            raise SourceError(f"{self._path}: response is not valid JSON") from exc

        if isinstance(payload, dict):
            payload = payload.get("items")
        if isinstance(payload, list):
            items: list[dict[str, Any]] = payload
            return items
        raise SourceError(f"{self._path}: unexpected response structure")
