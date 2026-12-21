from collections import Counter
from collections.abc import Iterable, Iterator
from typing import Any

from flatradar.domain.models import Listing


class FakeSource:
    """Підставне джерело: віддає задані записи без файлів і мережі."""

    def __init__(self, rows: list[dict[str, Any]], name: str = "fake") -> None:
        self.name = name
        self._rows = rows
        self.rows_given = 0

    def read(self) -> Iterator[dict[str, Any]]:
        for row in self._rows:
            self.rows_given += 1
            yield row


class FakeRepository:
    """Підставне сховище: тримає оголошення в пам'яті."""

    def __init__(self) -> None:
        self.items: dict[tuple[str, str], Listing] = {}
        self.batches = 0

    def add_many(self, listings: Iterable[Listing]) -> int:
        written = 0
        for item in listings:
            if item.key not in self.items:
                self.items[item.key] = item
                written += 1
        self.batches += 1
        return written

    def count(self) -> int:
        return len(self.items)

    def top_cities(self, limit: int = 5) -> list[tuple[str, int]]:
        counts = Counter(item.city for item in self.items.values())
        return counts.most_common(limit)


def listing(
    title: str = "a",
    district: str = "Центр",
    price: int | None = 1000,
    area: float | None = 10.0,
    city: str = "Київ",
) -> Listing:
    return Listing(title, district, price, area, city)
