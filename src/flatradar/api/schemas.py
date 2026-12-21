from typing import Self

from pydantic import BaseModel, ConfigDict, Field, field_validator

from flatradar.domain.models import Listing
from flatradar.domain.text import normalize_title
from flatradar.services.read_models import ListingRecord


class ListingOut(BaseModel):
    """Оголошення у відповіді API."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    district: str
    city: str
    price: int | None = None
    area_m2: float | None = None
    price_per_m2: float | None = Field(default=None, description="ціна за квадратний метр")

    @field_validator("price_per_m2")
    @classmethod
    def round_price_per_m2(cls, value: float | None) -> float | None:
        return None if value is None else round(value, 2)

    @classmethod
    def of(cls, record: ListingRecord) -> Self:
        return cls.model_validate(record)


class ListingCreate(BaseModel):
    """Те, що клієнт має право надіслати для створення оголошення."""

    title: str = Field(min_length=1, max_length=200, examples=["2-кімнатна центр"])
    district: str = Field(min_length=1, max_length=200, examples=["Приморський"])
    city: str = Field(min_length=1, max_length=100, examples=["Одеса"])
    price: int | None = Field(default=None, gt=0, examples=[45000])
    area_m2: float | None = Field(default=None, gt=0, allow_inf_nan=False, examples=[54.0])

    @field_validator("title")
    @classmethod
    def normalize(cls, value: str) -> str:
        return normalize_title(value)

    @field_validator("district", "city")
    @classmethod
    def strip_spaces(cls, value: str) -> str:
        return " ".join(value.split())

    def to_domain(self) -> Listing:
        return Listing(self.title, self.district, self.price, self.area_m2, self.city)


class Page(BaseModel):
    """Сторінка результатів разом із загальною кількістю."""

    items: list[ListingOut]
    total: int
    limit: int
    offset: int


class CityStat(BaseModel):
    city: str
    listings: int


class DistrictStat(BaseModel):
    city: str
    district: str
    avg_price_per_m2: float


class Health(BaseModel):
    status: str
    listings: int
