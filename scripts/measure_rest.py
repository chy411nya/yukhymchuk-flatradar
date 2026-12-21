"""Скільки важить сторінка при різних limit (потрібен запущений сервер: uvicorn flatradar.api.app:app)."""

import statistics
import time

import httpx

BASE = "http://127.0.0.1:8000"


def measure(
    client: httpx.Client, params: dict[str, object], repeats: int = 30
) -> tuple[int, float]:
    client.get("/listings", params=params)
    times: list[float] = []
    size = 0
    for _ in range(repeats):
        t0 = time.perf_counter()
        response = client.get("/listings", params=params)
        times.append((time.perf_counter() - t0) * 1000)
        size = len(response.content)
    return size, statistics.median(times)


def main() -> None:
    with httpx.Client(base_url=BASE) as client:
        total = client.get("/health").json()["listings"]
        print(f"Оголошень у базі: {total}")
        print(f"{'Запит':44} {'Розмір':>10} {'Медіана':>10}")
        for label, params in (
            ("limit=20", {"limit": 20}),
            ("limit=100 (верхня межа)", {"limit": 100}),
            ("limit=100, offset=100000", {"limit": 100, "offset": 100_000}),
            (
                "city=Львів, min_price=100000, limit=20",
                {"city": "Львів", "min_price": 100_000, "limit": 20},
            ),
        ):
            size, median = measure(client, params)
            print(f"{label:44} {size / 1024:7.1f} КБ {median:7.2f} мс")
        response = client.get("/listings", params={"limit": 1_000_000})
        print(
            f"\nlimit=1000000 -> HTTP {response.status_code}, {len(response.content)} байт (до бази запит не доходить)"
        )


if __name__ == "__main__":
    main()
