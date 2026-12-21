from collections.abc import Iterable, Iterator
from typing import Any, Protocol

from flatradar.domain.models import Listing
from flatradar.services.read_models import ListingRecord


class Source(Protocol):
    """Будь-що, що віддає сирі записи для конвеєра."""

    name: str

    def read(self) -> Iterator[dict[str, Any]]: ...


class ListingSink(Protocol):
    """Будь-що, куди можна скласти оголошення. Більшого конвеєру не треба."""

    def add_many(self, listings: Iterable[Listing]) -> int: ...


class ListingRepository(ListingSink, Protocol):
    """Повне сховище: запис плюс усі запити, потрібні API."""

    def count(self) -> int: ...

    def get(self, listing_id: int) -> ListingRecord | None: ...

    def add_one(self, listing: Listing) -> ListingRecord | None: ...

    def search(
        self,
        city: str | None = None,
        district: str | None = None,
        min_price: int | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> list[ListingRecord]: ...

    def count_matching(
        self,
        city: str | None = None,
        district: str | None = None,
        min_price: int | None = None,
    ) -> int: ...

    def top_cities(self, limit: int = 5) -> list[tuple[str, int]]: ...

    def district_ranking(
        self, city: str | None = None, limit: int = 5
    ) -> list[tuple[str, str, float]]: ...
