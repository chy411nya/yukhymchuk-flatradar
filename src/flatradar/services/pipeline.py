from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from itertools import islice
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from flatradar.domain.models import Listing
from flatradar.services.schemas import ListingIn
from flatradar.sources.json_file import read_rows, read_rows_jsonl


@dataclass(slots=True)
class DistrictAgg:
    count: int = 0
    total_ppm2: float = 0.0

    @property
    def avg(self) -> float | None:
        return self.total_ppm2 / self.count if self.count else None


@dataclass(slots=True)
class PipelineStats:
    read: int = 0
    invalid: int = 0
    duplicates: int = 0
    kept: int = 0
    by_city: Counter[str] = field(default_factory=Counter)
    by_district: dict[tuple[str, str], DistrictAgg] = field(default_factory=dict)
    price_count: int = 0
    price_sum: int = 0
    price_min: int | None = None
    price_max: int | None = None

    @property
    def price_avg(self) -> float | None:
        return self.price_sum / self.price_count if self.price_count else None


def parse_all(rows: Iterable[dict[str, Any]], stats: PipelineStats) -> Iterator[Listing]:
    for row in rows:
        stats.read += 1
        try:
            yield ListingIn.model_validate(row).to_domain()
        except ValidationError:
            stats.invalid += 1


def deduplicate(items: Iterable[Listing], stats: PipelineStats) -> Iterator[Listing]:
    seen: set[tuple[str, str]] = set()
    for listing in items:
        if listing.key in seen:
            stats.duplicates += 1
            continue
        seen.add(listing.key)
        yield listing


def collect(items: Iterable[Listing], stats: PipelineStats) -> None:
    for listing in items:
        stats.kept += 1
        stats.by_city[listing.city] += 1
        ppm2 = listing.price_per_m2
        if ppm2 is not None:
            agg = stats.by_district.setdefault((listing.city, listing.district), DistrictAgg())
            agg.count += 1
            agg.total_ppm2 += ppm2
        price = listing.price
        if price is None:
            continue
        stats.price_count += 1
        stats.price_sum += price
        if stats.price_min is None or price < stats.price_min:
            stats.price_min = price
        if stats.price_max is None or price > stats.price_max:
            stats.price_max = price


def batched[T](items: Iterable[T], size: int) -> Iterator[tuple[T, ...]]:
    iterator = iter(items)
    while batch := tuple(islice(iterator, size)):
        yield batch


def read_source(path: Path) -> Iterator[dict[str, Any]]:
    return read_rows_jsonl(path) if path.suffix == ".jsonl" else read_rows(path)


def build_pipeline(path: Path, stats: PipelineStats) -> Iterator[Listing]:
    return deduplicate(parse_all(read_source(path), stats), stats)


def load_listings(path: Path) -> list[Listing]:
    return list(build_pipeline(path, PipelineStats()))
