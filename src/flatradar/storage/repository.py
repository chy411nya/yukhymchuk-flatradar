from collections.abc import Iterable
from typing import Any, cast

from sqlalchemy import CursorResult, func, select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from flatradar.domain.models import Listing
from flatradar.storage.models import ListingRow


def _to_row(listing: Listing) -> dict[str, object]:
    return {
        "title": listing.title,
        "district": listing.district,
        "city": listing.city,
        "price": listing.price,
        "area_m2": listing.area_m2,
    }


def _to_domain(row: ListingRow) -> Listing:
    return Listing(row.title, row.district, row.price, row.area_m2, row.city)


class SqlListingRepository:
    def __init__(self, session: Session, batch_size: int = 500) -> None:
        self._session = session
        self._batch_size = batch_size

    def add_many(self, listings: Iterable[Listing]) -> int:
        """Записує пачками; повторний запуск не створює дублікатів."""
        written = 0
        batch: list[dict[str, object]] = []
        for listing in listings:
            batch.append(_to_row(listing))
            if len(batch) >= self._batch_size:
                written += self._flush(batch)
                batch = []
        if batch:
            written += self._flush(batch)
        return written

    def _flush(self, batch: list[dict[str, object]]) -> int:
        statement = sqlite_insert(ListingRow).values(batch)
        statement = statement.on_conflict_do_nothing(index_elements=["title", "district"])
        result = cast(CursorResult[Any], self._session.execute(statement))
        return int(result.rowcount)

    def count(self) -> int:
        return int(self._session.scalar(select(func.count()).select_from(ListingRow)) or 0)

    def by_city(self, city: str, limit: int = 20) -> list[Listing]:
        rows = self._session.scalars(
            select(ListingRow).where(ListingRow.city == city).order_by(ListingRow.id).limit(limit)
        ).all()
        return [_to_domain(row) for row in rows]

    def top_cities(self, limit: int = 5) -> list[tuple[str, int]]:
        rows = self._session.execute(
            select(ListingRow.city, func.count().label("n"))
            .group_by(ListingRow.city)
            .order_by(func.count().desc(), ListingRow.city)
            .limit(limit)
        ).all()
        return [(city, int(n)) for city, n in rows]

    def average_price(self) -> float | None:
        value = self._session.scalar(select(func.avg(ListingRow.price)))
        return None if value is None else float(value)

    def district_ranking(self, limit: int = 5) -> list[tuple[str, str, float]]:
        ppm2 = func.avg(ListingRow.price * 1.0 / ListingRow.area_m2)
        rows = self._session.execute(
            select(ListingRow.city, ListingRow.district, ppm2.label("ppm2"))
            .where(ListingRow.price.is_not(None), ListingRow.area_m2.is_not(None))
            .group_by(ListingRow.city, ListingRow.district)
            .order_by(ppm2.desc(), ListingRow.city, ListingRow.district)
            .limit(limit)
        ).all()
        return [(city, district, float(value)) for city, district, value in rows]
