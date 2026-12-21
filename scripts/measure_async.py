"""Вимірювання прискорення асинхронного збирача (сам запускає підставний сервер із затримкою 100 мс)."""

import asyncio
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import httpx

from flatradar.sources.api import ApiSource
from flatradar.sources.async_api import AsyncApiSource
from flatradar.sources.async_client import make_async_client
from flatradar.sources.http_client import make_client

PORT = 8097
BASE = f"http://127.0.0.1:{PORT}"
TOTAL = 2000
LATENCY = 0.1
PAGE = 100


def start_server() -> subprocess.Popen[bytes]:
    script = Path(__file__).with_name("fake_api.py")
    server = subprocess.Popen(
        [
            sys.executable,
            str(script),
            "--port",
            str(PORT),
            "--total",
            str(TOTAL),
            "--latency",
            str(LATENCY),
        ],
        stdout=subprocess.DEVNULL,
    )
    for _ in range(50):
        try:
            httpx.get(f"{BASE}/stats")
            return server
        except httpx.TransportError:
            time.sleep(0.1)
    server.kill()
    raise SystemExit("сервер не запустився")


STATS = httpx.Client(base_url=BASE)


def connections() -> int:
    return int(STATS.get("/stats").json()["connections"])


def run_sequential() -> tuple[int, float]:
    started = time.perf_counter()
    with make_client(BASE) as client:
        rows = list(ApiSource(client, per_page=PAGE).read())
    return len(rows), time.perf_counter() - started


def run_async(concurrency: int) -> tuple[int, float]:
    client = make_async_client(BASE, concurrency=concurrency)
    started = time.perf_counter()
    rows = list(AsyncApiSource(client, page_size=PAGE, concurrency=concurrency).read())
    return len(rows), time.perf_counter() - started


def io_experiment() -> None:
    pages = TOTAL // PAGE
    print(f"Сторінок: {pages}, затримка відповіді: {LATENCY * 1000:.0f} мс\n")
    before = connections()
    count, base = run_sequential()
    used = connections() - before
    print(f"{'Спосіб':14} {'Записів':>8} {'Час':>8} {'Прискорення':>12} {'З’єднань':>9}")
    print(f"{'послідовно':14} {count:>8} {base:7.2f} с {'—':>12} {used:>9}")
    results: list[tuple[int, float]] = []
    for concurrency in (2, 5, 10, 20):
        before = connections()
        count, elapsed = run_async(concurrency)
        used = connections() - before
        results.append((concurrency, elapsed))
        print(
            f"{f'семафор {concurrency}':14} {count:>8} {elapsed:7.2f} с {f'×{base / elapsed:.1f}':>12} {used:>9}"
        )

    print(f"\n{'Семафор':>8} {'Хвиль':>6} {'У теорії':>10} {'Насправді':>10} {'Накладні':>10}")
    for concurrency, elapsed in results:
        waves = -(-(pages - 1) // concurrency)
        theory = (waves + 1) * LATENCY
        print(
            f"{concurrency:>8} {waves:>6} {theory:8.2f} с {elapsed:8.2f} с {elapsed - theory:8.2f} с"
        )


def cpu_work() -> int:
    return sum(i * i for i in range(6_000_000))


async def in_threads() -> None:
    await asyncio.gather(*(asyncio.to_thread(cpu_work) for _ in range(4)))


def cpu_experiment() -> None:
    started = time.perf_counter()
    for _ in range(4):
        cpu_work()
    serial = time.perf_counter() - started

    started = time.perf_counter()
    asyncio.run(in_threads())
    threads = time.perf_counter() - started

    started = time.perf_counter()
    with ProcessPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda_free_cpu_work, range(4)))
    processes = time.perf_counter() - started

    print("\nОбчислення (4 однакові завдання):")
    print(f"  4 обчислення поспіль          {serial:.2f} с")
    print(f"  4 у потоках (asyncio)         {threads:.2f} с   ×{serial / threads:.2f}")
    print(f"  4 у процесах                  {processes:.2f} с   ×{serial / processes:.2f}")


def lambda_free_cpu_work(_: int) -> int:
    return cpu_work()


def main() -> None:
    server = start_server()
    try:
        io_experiment()
    finally:
        server.kill()
    cpu_experiment()


if __name__ == "__main__":
    main()
