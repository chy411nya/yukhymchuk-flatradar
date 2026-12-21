from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ListingRecord:
    """Оголошення разом з його ідентифікатором у сховищі."""

    id: int
    title: str
    district: str
    city: str
    price: int | None
    area_m2: float | None

    @property
    def price_per_m2(self) -> float | None:
        if self.price is None or self.area_m2 is None:
            return None
        return self.price / self.area_m2
