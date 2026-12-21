from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from flatradar.api.deps import Repo
from flatradar.api.schemas import CityStat, DistrictStat, Health, ListingCreate, ListingOut, Page

router = APIRouter()


@router.get("/health", response_model=Health, tags=["service"])
def health(repo: Repo) -> Health:
    """Стан сервісу й кількість оголошень у сховищі."""
    return Health(status="ok", listings=repo.count())


@router.get("/listings", response_model=Page, tags=["listings"])
def list_listings(
    repo: Repo,
    city: Annotated[str | None, Query(description="точна назва міста")] = None,
    district: Annotated[str | None, Query(description="точна назва району")] = None,
    min_price: Annotated[int | None, Query(ge=0, description="мінімальна ціна")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page:
    """Сторінка оголошень із фільтрами; `total` рахується за тими самими умовами."""
    records = repo.search(city, district, min_price, limit, offset)
    total = repo.count_matching(city, district, min_price)
    return Page(items=[ListingOut.of(r) for r in records], total=total, limit=limit, offset=offset)


@router.get("/listings/{listing_id}", response_model=ListingOut, tags=["listings"])
def get_listing(listing_id: int, repo: Repo) -> ListingOut:
    """Одне оголошення за ідентифікатором."""
    record = repo.get(listing_id)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"оголошення {listing_id} не існує"
        )
    return ListingOut.of(record)


@router.post(
    "/listings", response_model=ListingOut, status_code=status.HTTP_201_CREATED, tags=["listings"]
)
def create_listing(payload: ListingCreate, repo: Repo) -> ListingOut:
    """Створює оголошення; назва нормалізується доменним правилом."""
    record = repo.add_one(payload.to_domain())
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="оголошення з такою назвою в цьому районі вже існує",
        )
    return ListingOut.of(record)


@router.get("/stats/cities", response_model=list[CityStat], tags=["stats"])
def city_stats(repo: Repo, limit: Annotated[int, Query(ge=1, le=50)] = 5) -> list[CityStat]:
    """Міста за кількістю оголошень."""
    return [CityStat(city=city, listings=count) for city, count in repo.top_cities(limit)]


@router.get("/stats/districts", response_model=list[DistrictStat], tags=["stats"])
def district_stats(
    repo: Repo,
    city: Annotated[str | None, Query(description="лише це місто")] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 5,
) -> list[DistrictStat]:
    """Райони за середньою ціною квадратного метра."""
    return [
        DistrictStat(city=c, district=d, avg_price_per_m2=round(value, 2))
        for c, d, value in repo.district_ranking(city, limit)
    ]
