import logging
from collections import Counter
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from itertools import islice

from pydantic import ValidationError

from flatradar.domain.models import Listing
from flatradar.services.ports import ListingRepository, Source
from flatradar.services.schemas import ListingIn

logger = logging.getLogger(__name__)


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
    stored: int | None = None
    by_source: Counter[str] = field(default_factory=Counter)
    by_city: Counter[str] = field(default_factory=Counter)
    by_district: dict[tuple[str, str], DistrictAgg] = field(default_factory=dict)
    price_count: int = 0
    price_sum: int = 0
    price_min: int | None = None
    price_max: int | None = None

    @property
    def price_avg(self) -> float | None:
        return self.price_sum / self.price_count if self.price_count else None


class Pipeline:
    def __init__(self, sources: Sequence[Source]) -> None:
        self._sources = sources

    def stream(self, stats: PipelineStats) -> Iterator[Listing]:
        seen: set[tuple[str, str]] = set()
        logger.info("start processing %d source(s)", len(self._sources))
        for source in self._sources:
            for listing in self._parse(source, stats):
                if listing.key in seen:
                    stats.duplicates += 1
                    continue
                seen.add(listing.key)
                stats.by_source[source.name] += 1
                yield listing
        logger.info(
            "done: read %d, invalid %d, duplicates %d",
            stats.read,
            stats.invalid,
            stats.duplicates,
        )
        if stats.invalid:
            logger.warning("skipped %d invalid rows", stats.invalid)

    def run(self) -> PipelineStats:
        stats = PipelineStats()
        collect(self.stream(stats), stats)
        return stats

    def run_into(self, repository: ListingRepository) -> PipelineStats:
        stats = PipelineStats()
        stats.stored = repository.add_many(self._accounted(self.stream(stats), stats))
        logger.info("stored %d new listing(s)", stats.stored)
        return stats

    @staticmethod
    def _accounted(items: Iterable[Listing], stats: PipelineStats) -> Iterator[Listing]:
        for listing in items:
            account(listing, stats)
            yield listing

    @staticmethod
    def _parse(source: Source, stats: PipelineStats) -> Iterator[Listing]:
        for row in source.read():
            stats.read += 1
            try:
                yield ListingIn.model_validate(row).to_domain()
            except ValidationError as exc:
                stats.invalid += 1
                logger.debug("skip row: %d validation errors", exc.error_count())


def account(listing: Listing, stats: PipelineStats) -> None:
    stats.kept += 1
    stats.by_city[listing.city] += 1
    ppm2 = listing.price_per_m2
    if ppm2 is not None:
        agg = stats.by_district.setdefault((listing.city, listing.district), DistrictAgg())
        agg.count += 1
        agg.total_ppm2 += ppm2
    price = listing.price
    if price is None:
        return
    stats.price_count += 1
    stats.price_sum += price
    if stats.price_min is None or price < stats.price_min:
        stats.price_min = price
    if stats.price_max is None or price > stats.price_max:
        stats.price_max = price


def collect(items: Iterable[Listing], stats: PipelineStats) -> None:
    for listing in items:
        account(listing, stats)


def batched[T](items: Iterable[T], size: int) -> Iterator[tuple[T, ...]]:
    iterator = iter(items)
    while batch := tuple(islice(iterator, size)):
        yield batch
