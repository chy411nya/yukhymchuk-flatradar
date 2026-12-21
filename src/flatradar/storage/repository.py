from collections.abc import Callable, Iterable
from functools import wraps
from typing import Any, cast

from sqlalchemy import ColumnElement, CursorResult, func, select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from flatradar.domain.models import Listing
from flatradar.errors import StorageError
from flatradar.services.read_models import ListingRecord
from flatradar.storage.models import ListingRow


def guarded[**P, R](method: Callable[P, R]) -> Callable[P, R]:
    """Чужі винятки бази не виходять за межі сховища: SQLAlchemyError -> StorageError."""

    @wraps(method)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        try:
            return method(*args, **kwargs)
        except SQLAlchemyError as exc:
            raise StorageError("storage failure") from exc

    return wrapper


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


def _to_record(row: ListingRow) -> ListingRecord:
    return ListingRecord(row.id, row.title, row.district, row.city, row.price, row.area_m2)


def _filters(
    city: str | None, district: str | None, min_price: int | None
) -> list[ColumnElement[bool]]:
    """Умови відбору, спільні для вибірки й підрахунку."""
    conditions: list[ColumnElement[bool]] = []
    if city is not None:
        conditions.append(ListingRow.city == city)
    if district is not None:
        conditions.append(ListingRow.district == district)
    if min_price is not None:
        conditions.append(ListingRow.price >= min_price)
    return conditions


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

    @guarded
    def add_one(self, listing: Listing) -> ListingRecord | None:
        """Додає одне оголошення; None, якщо така пара «назва + район» уже є."""
        if self._flush([_to_row(listing)]) == 0:
            return None
        row = self._session.scalars(
            select(ListingRow).where(
                ListingRow.title == listing.title, ListingRow.district == listing.district
            )
        ).one()
        self._session.commit()
        return _to_record(row)

    @guarded
    def get(self, listing_id: int) -> ListingRecord | None:
        row = self._session.get(ListingRow, listing_id)
        return None if row is None else _to_record(row)

    @guarded
    def search(
        self,
        city: str | None = None,
        district: str | None = None,
        min_price: int | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> list[ListingRecord]:
        statement = select(ListingRow)
        for condition in _filters(city, district, min_price):
            statement = statement.where(condition)
        rows = self._session.scalars(
            statement.order_by(ListingRow.id).limit(limit).offset(offset)
        ).all()
        return [_to_record(row) for row in rows]

    @guarded
    def count_matching(
        self,
        city: str | None = None,
        district: str | None = None,
        min_price: int | None = None,
    ) -> int:
        statement = select(func.count()).select_from(ListingRow)
        for condition in _filters(city, district, min_price):
            statement = statement.where(condition)
        return int(self._session.scalar(statement) or 0)

    @guarded
    def count(self) -> int:
        return self.count_matching()

    @guarded
    def by_city(self, city: str, limit: int = 20) -> list[Listing]:
        rows = self._session.scalars(
            select(ListingRow).where(ListingRow.city == city).order_by(ListingRow.id).limit(limit)
        ).all()
        return [_to_domain(row) for row in rows]

    @guarded
    def top_cities(self, limit: int = 5) -> list[tuple[str, int]]:
        rows = self._session.execute(
            select(ListingRow.city, func.count().label("n"))
            .group_by(ListingRow.city)
            .order_by(func.count().desc(), ListingRow.city)
            .limit(limit)
        ).all()
        return [(city, int(n)) for city, n in rows]

    @guarded
    def average_price(self) -> float | None:
        value = self._session.scalar(select(func.avg(ListingRow.price)))
        return None if value is None else float(value)

    @guarded
    def district_ranking(
        self, city: str | None = None, limit: int = 5
    ) -> list[tuple[str, str, float]]:
        ppm2 = func.avg(ListingRow.price * 1.0 / ListingRow.area_m2)
        statement = select(ListingRow.city, ListingRow.district, ppm2.label("ppm2")).where(
            ListingRow.price.is_not(None), ListingRow.area_m2.is_not(None)
        )
        if city is not None:
            statement = statement.where(ListingRow.city == city)
        rows = self._session.execute(
            statement.group_by(ListingRow.city, ListingRow.district)
            .order_by(ppm2.desc(), ListingRow.city, ListingRow.district)
            .limit(limit)
        ).all()
        return [(row_city, district, float(value)) for row_city, district, value in rows]
