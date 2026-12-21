from pydantic import BaseModel, ConfigDict, Field, field_validator

from flatradar.domain.models import Listing
from flatradar.domain.text import normalize_title


class ListingIn(BaseModel):
    model_config = ConfigDict(populate_by_name=True, str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=200)
    district: str = Field(min_length=1)
    city: str = Field(min_length=1, alias="location")
    price: int | None = Field(default=None, gt=0)
    area_m2: float | None = Field(default=None, gt=0, allow_inf_nan=False, alias="area")

    @field_validator("price", mode="before")
    @classmethod
    def unknown_price(cls, value: object) -> object:
        if isinstance(value, str):
            try:
                return int(value)
            except ValueError:
                return None
        return value

    @field_validator("area_m2", mode="before")
    @classmethod
    def unknown_area(cls, value: object) -> object:
        if isinstance(value, str):
            try:
                return float(value)
            except ValueError:
                return None
        return value

    @field_validator("title")
    @classmethod
    def normalize(cls, value: str) -> str:
        return normalize_title(value)

    @field_validator("district", "city")
    @classmethod
    def strip_spaces(cls, value: str) -> str:
        return " ".join(value.split())

    def to_domain(self) -> Listing:
        return Listing(
            title=self.title,
            district=self.district,
            price=self.price,
            area_m2=self.area_m2,
            city=self.city,
        )
