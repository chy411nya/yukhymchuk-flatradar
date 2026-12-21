from collections.abc import Iterable, Iterator
from typing import Any, Protocol

from flatradar.domain.models import Listing


class Source(Protocol):
    """Будь-що, що віддає сирі записи для конвеєра."""

    name: str

    def read(self) -> Iterator[dict[str, Any]]: ...


class ListingRepository(Protocol):
    """Сховище оголошень: приймає й віддає доменні об'єкти."""

    def add_many(self, listings: Iterable[Listing]) -> int: ...

    def count(self) -> int: ...

    def top_cities(self, limit: int = 5) -> list[tuple[str, int]]: ...
