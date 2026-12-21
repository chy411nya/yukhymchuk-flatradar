import math
import re
from dataclasses import dataclass

PREMIUM_PRICE_PER_M2 = 1500.0
ROOMS_PATTERN = re.compile(r"(\d+)\s?-?\s?к(?:імнат|\.|\b)")


@dataclass(frozen=True, slots=True)
class Listing:
    title: str
    district: str
    price: int | None
    area_m2: float | None
    city: str

    def __post_init__(self) -> None:
        if not self.title.strip():
            raise ValueError("title must not be empty")
        if not self.district.strip():
            raise ValueError("district must not be empty")
        if not self.city.strip():
            raise ValueError("city must not be empty")
        if self.price is not None and self.price <= 0:
            raise ValueError("price must be positive")
        if self.area_m2 is not None and (not math.isfinite(self.area_m2) or self.area_m2 <= 0):
            raise ValueError("area must be a positive finite number")

    @property
    def key(self) -> tuple[str, str]:
        return self.title, self.district

    @property
    def price_per_m2(self) -> float | None:
        if self.price is None or self.area_m2 is None:
            return None
        return self.price / self.area_m2

    @property
    def is_premium(self) -> bool:
        ppm2 = self.price_per_m2
        return ppm2 is not None and ppm2 >= PREMIUM_PRICE_PER_M2

    @property
    def rooms(self) -> int | None:
        match = ROOMS_PATTERN.search(self.title)
        if match:
            return int(match.group(1))
        return 1 if "студі" in self.title else None
