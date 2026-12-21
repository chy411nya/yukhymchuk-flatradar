from collections import Counter
from collections.abc import Iterable, Iterator
from pathlib import Path

from flatradar.domain.models import Listing
from flatradar.domain.parsing import to_listing
from flatradar.sources.json_file import read_rows


def deduplicate(items: Iterable[Listing]) -> Iterator[Listing]:
    seen: set[tuple[str, str]] = set()
    for listing in items:
        if listing.key not in seen:
            seen.add(listing.key)
            yield listing


def count_by_city(items: Iterable[Listing]) -> Counter[str]:
    return Counter(listing.city for listing in items)


def load_listings(path: Path) -> list[Listing]:
    rows = read_rows(path)
    parsed = (to_listing(row) for row in rows)
    valid = (listing for listing in parsed if listing is not None)
    return list(deduplicate(valid))
