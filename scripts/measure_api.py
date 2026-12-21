"""Вимірювання поведінки HTTP-клієнта проти підставного сервера (scripts/fake_api.py)."""

import sys
import time
from collections.abc import Callable
from typing import Any

import httpx

from flatradar.errors import SourceError
from flatradar.sources.api import ApiSource
from flatradar.sources.http_client import RetryPolicy, get_with_retries, make_client

BASE = "http://127.0.0.1:8099"
stats_client = httpx.Client(base_url=BASE)


def server_stats() -> dict[str, Any]:
    return dict(stats_client.get("/stats").json())


def scenario(name: str, action: Callable[[], str]) -> None:
    stats_client.get("/reset")
    before = server_stats()["requests"]
    t0 = time.perf_counter()
    outcome = action()
    elapsed = time.perf_counter() - t0
    requests = server_stats()["requests"] - before
    print(f"{name:34} {requests:>7} {elapsed:7.2f} с   {outcome}")


def read_all() -> str:
    rows = list(ApiSource(make_client(BASE)).read())
    pages = "3 сторінки + порожня" if len(rows) == 250 else "?"
    return f"{len(rows)} записів, {pages}"


def flaky() -> str:
    response = get_with_retries(make_client(BASE), "/flaky", RetryPolicy())
    return f"успіх після двох повторів (HTTP {response.status_code})"


def throttled() -> str:
    start = time.perf_counter()
    get_with_retries(make_client(BASE), "/throttled", RetryPolicy())
    return f"чекали {time.perf_counter() - start:.1f} с (Retry-After: 1), а не 0,5 с"


def failing(path: str) -> Callable[[], str]:
    def action() -> str:
        client = httpx.Client(
            base_url=BASE, timeout=httpx.Timeout(connect=3.0, read=1.0, write=1.0, pool=1.0)
        )
        try:
            list(ApiSource(client, path=path, policy=RetryPolicy(attempts=2)).read())
        except SourceError as exc:
            cause = type(exc.__cause__).__name__ if exc.__cause__ else "без причини"
            return f"SourceError ← {cause}: {exc}"
        return "помилки не було"

    return action


def client_cost(shared: bool, requests: int = 200) -> tuple[int, float]:
    before = server_stats()["connections"]
    t0 = time.perf_counter()
    if shared:
        with httpx.Client(base_url=BASE) as client:
            for _ in range(requests):
                client.get("/listings", params={"page": 1, "per_page": 1})
    else:
        for _ in range(requests):
            with httpx.Client(base_url=BASE) as client:
                client.get("/listings", params={"page": 1, "per_page": 1})
    elapsed = time.perf_counter() - t0
    return server_stats()["connections"] - before, elapsed


def main() -> None:
    try:
        server_stats()
    except httpx.TransportError:
        sys.exit("Підставний сервер не запущено: python scripts/fake_api.py --port 8099")
    print(f"{'Сценарій':34} {'Запитів':>7} {'Час':>9}   Результат")
    scenario("250 оголошень, сторінки по 100", read_all)
    scenario("500, 500, потім 200", flaky)
    scenario("429 з Retry-After: 1", throttled)
    scenario("404", failing("/missing"))
    scenario("читання довше за таймаут (1 с)", failing("/slow"))
    scenario("200 з битим JSON", failing("/broken"))

    print("\nЦіна клієнта (200 запитів):")
    for shared in (True, False):
        connections, elapsed = client_cost(shared)
        label = "один httpx.Client на всі запити" if shared else "новий клієнт на кожен запит"
        print(f"{label:34} відкрито TCP-з'єднань: {connections:>3}   час: {elapsed:.2f} с")


if __name__ == "__main__":
    main()
