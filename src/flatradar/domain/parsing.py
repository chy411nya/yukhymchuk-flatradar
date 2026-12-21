import math
from typing import Any

from flatradar.domain.models import Listing
from flatradar.domain.text import normalize_title


def parse_price(raw: Any) -> int | None:
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def parse_area(raw: Any) -> float | None:
    try:
        area = float(raw)
    except (TypeError, ValueError):
        return None
    return area if math.isfinite(area) and area > 0 else None


def to_listing(row: dict) -> Listing | None:
    title = normalize_title(row.get("title"))
    if not title:
        return None
    return Listing(
        title=title,
        district=row.get("district", ""),
        price=parse_price(row.get("price")),
        area_m2=parse_area(row.get("area")),
        city=row.get("city", ""),
    )
