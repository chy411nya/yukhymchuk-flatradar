from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Listing:
    title: str
    district: str
    price: int | None
    area_m2: float | None
    city: str

    @property
    def key(self) -> tuple[str, str]:
        return self.title, self.district

    @property
    def price_per_m2(self) -> float | None:
        if self.price is None or self.area_m2 is None or self.area_m2 <= 0:
            return None
        return self.price / self.area_m2
