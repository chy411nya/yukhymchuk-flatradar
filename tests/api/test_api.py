from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from flatradar.api.deps import get_repository, get_session
from flatradar.domain.models import Listing
from flatradar.errors import StorageError
from tests.fakes import FakeRepository

NEW = {"title": "  2-КІМНАТНА   Нова ", "district": "Центр", "city": "Київ", "price": 50000}


def test_health_on_empty_storage(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok", "listings": 0}


def test_health_counts_listings(filled: TestClient) -> None:
    assert filled.get("/health").json() == {"status": "ok", "listings": 11}


def test_empty_list(client: TestClient) -> None:
    body = client.get("/listings").json()

    assert body == {"items": [], "total": 0, "limit": 20, "offset": 0}


def test_list_item_shape(filled: TestClient) -> None:
    item = filled.get("/listings?limit=1").json()["items"][0]

    assert item == {
        "id": 1,
        "title": "1-кімнатна оболонь",
        "district": "Оболонський",
        "city": "Київ",
        "price": 28000,
        "area_m2": 38.0,
        "price_per_m2": 736.84,
    }


def test_unknown_values_are_null_in_response(filled: TestClient) -> None:
    item = filled.get("/listings", params={"district": "Печерський", "limit": 2}).json()["items"][1]

    assert item["price"] is None
    assert item["price_per_m2"] is None


@pytest.mark.parametrize(
    ("params", "expected_total"),
    [
        ({"city": "Київ"}, 5),
        ({"city": "Львів"}, 3),
        ({"district": "Подільський"}, 2),
        ({"min_price": 45000}, 5),
        ({"city": "Київ", "min_price": 45000}, 2),
        ({"city": "Одеса", "district": "Приморський", "min_price": 41000}, 1),
        ({"city": "Харків"}, 0),
    ],
)
def test_filters(filled: TestClient, params: dict[str, Any], expected_total: int) -> None:
    body = filled.get("/listings", params=params).json()

    assert body["total"] == expected_total
    assert len(body["items"]) == expected_total


def test_unknown_city_gives_empty_page(filled: TestClient) -> None:
    assert filled.get("/listings?city=Невідоме").json()["items"] == []


def test_limit_trims_page_but_not_total(filled: TestClient) -> None:
    body = filled.get("/listings?limit=3").json()

    assert len(body["items"]) == 3
    assert body["total"] == 11
    assert body["limit"] == 3


def test_offset_shifts_window_and_pages_do_not_overlap(filled: TestClient) -> None:
    first = filled.get("/listings?limit=5&offset=0").json()["items"]
    second = filled.get("/listings?limit=5&offset=5").json()["items"]
    last = filled.get("/listings?limit=5&offset=10").json()["items"]

    ids = [item["id"] for item in first + second + last]
    assert ids == list(range(1, 12))


@pytest.mark.parametrize(
    ("query", "field"),
    [
        ("limit=0", "limit"),
        ("limit=101", "limit"),
        ("limit=abc", "limit"),
        ("offset=-1", "offset"),
        ("min_price=-5", "min_price"),
    ],
)
def test_invalid_query_gives_422_with_location(client: TestClient, query: str, field: str) -> None:
    response = client.get(f"/listings?{query}")

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["query", field]


def test_get_one_listing(filled: TestClient) -> None:
    response = filled.get("/listings/2")

    assert response.status_code == 200
    assert response.json()["title"] == "2-кімнатна поділ"


def test_get_missing_is_404(filled: TestClient) -> None:
    response = filled.get("/listings/999")

    assert response.status_code == 404
    assert "999" in response.json()["detail"]


def test_non_numeric_id_is_422(client: TestClient) -> None:
    response = client.get("/listings/abc")

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["path", "listing_id"]


def test_create_returns_201_and_normalizes_title(client: TestClient) -> None:
    response = client.post("/listings", json=NEW)

    assert response.status_code == 201
    body = response.json()
    assert body["id"] == 1
    assert body["title"] == "2-кімнатна нова"
    assert body["area_m2"] is None


def test_created_listing_is_visible_in_list_and_by_id(client: TestClient) -> None:
    created = client.post("/listings", json=NEW).json()

    assert client.get(f"/listings/{created['id']}").json() == created
    assert client.get("/listings").json()["total"] == 1


def test_duplicate_is_409(client: TestClient) -> None:
    client.post("/listings", json=NEW)

    response = client.post("/listings", json=dict(NEW, title="2-кімнатна нова", price=1))

    assert response.status_code == 409
    assert "вже існує" in response.json()["detail"]
    assert client.get("/listings").json()["total"] == 1


def test_same_title_in_another_district_is_not_a_conflict(client: TestClient) -> None:
    client.post("/listings", json=NEW)

    assert client.post("/listings", json=dict(NEW, district="Поділ")).status_code == 201


@pytest.mark.parametrize(
    ("payload", "loc"),
    [
        ({"district": "д", "city": "К"}, ["body", "title"]),
        ({"title": "", "district": "д", "city": "К"}, ["body", "title"]),
        ({"title": "кв", "city": "К"}, ["body", "district"]),
        ({"title": "кв", "district": "д", "city": "К", "price": 0}, ["body", "price"]),
        ({"title": "кв", "district": "д", "city": "К", "price": -5}, ["body", "price"]),
        ({"title": "кв", "district": "д", "city": "К", "area_m2": 0}, ["body", "area_m2"]),
    ],
)
def test_invalid_body_is_422_with_location(
    client: TestClient, payload: dict[str, Any], loc: list[str]
) -> None:
    response = client.post("/listings", json=payload)

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == loc


def test_city_stats_are_sorted_by_count(filled: TestClient) -> None:
    body = filled.get("/stats/cities?limit=2").json()

    assert body == [{"city": "Київ", "listings": 5}, {"city": "Львів", "listings": 3}]


@pytest.mark.parametrize("limit", [0, 51])
def test_city_stats_limit_is_bounded(client: TestClient, limit: int) -> None:
    assert client.get(f"/stats/cities?limit={limit}").status_code == 422


def test_district_ranking_orders_by_price_per_m2(filled: TestClient) -> None:
    body = filled.get("/stats/districts?limit=2").json()

    assert [row["district"] for row in body] == ["Приморський", "Печерський"]
    assert body[0]["avg_price_per_m2"] == pytest.approx((1600 + 45000 / 54) / 2, abs=0.01)


def test_district_ranking_can_be_limited_to_a_city(filled: TestClient) -> None:
    body = filled.get("/stats/districts", params={"city": "Львів", "limit": 10}).json()

    assert {row["city"] for row in body} == {"Львів"}
    assert len(body) == 3


def test_openapi_contract_describes_all_operations(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()

    assert spec["info"]["title"] == "FlatRadar API"
    assert set(spec["paths"]) == {
        "/health",
        "/listings",
        "/listings/{listing_id}",
        "/stats/cities",
        "/stats/districts",
    }
    assert set(spec["paths"]["/listings"]) == {"get", "post"}
    assert "201" in spec["paths"]["/listings"]["post"]["responses"]


def test_docs_page_opens(client: TestClient) -> None:
    response = client.get("/docs")

    assert response.status_code == 200
    assert "swagger" in response.text.lower()


def test_storage_failure_is_503_without_traceback(app: FastAPI) -> None:
    class Broken(FakeRepository):
        def count(self) -> int:
            raise StorageError("disk is on fire")

    app.dependency_overrides[get_repository] = lambda: Broken()

    response = TestClient(app).get("/health")

    assert response.status_code == 503
    assert response.json() == {"detail": "сховище тимчасово недоступне"}
    assert "Traceback" not in response.text
    assert "disk" not in response.text


def test_missing_schema_is_503_not_500(app: FastAPI, tmp_path: Any) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'empty.db'}")
    bare: Session = sessionmaker(bind=engine)()
    app.dependency_overrides[get_session] = lambda: bare

    response = TestClient(app).get("/listings")

    assert response.status_code == 503
    assert "no such table" not in response.text
    bare.close()
    engine.dispose()


def test_data_survives_between_requests(real_client: TestClient) -> None:
    """Різні запити — різні сесії, але та сама база."""
    created = real_client.post(
        "/listings", json={"title": "Dev", "district": "Центр", "city": "Київ"}
    ).json()

    assert real_client.get(f"/listings/{created['id']}").status_code == 200
    assert real_client.get("/health").json()["listings"] == 1


def test_real_assembly_gives_409_on_duplicate(real_client: TestClient) -> None:
    payload = {"title": "Dev", "district": "Центр", "city": "Київ"}
    real_client.post("/listings", json=payload)

    assert real_client.post("/listings", json=payload).status_code == 409


def test_domain_listing_is_rebuilt_from_create_payload() -> None:
    from flatradar.api.schemas import ListingCreate

    listing = ListingCreate.model_validate(NEW).to_domain()

    assert listing == Listing("2-кімнатна нова", "Центр", 50000, None, "Київ")


def test_price_per_m2_is_rounded_to_two_decimals(filled: TestClient) -> None:
    item = filled.get("/listings/1").json()

    assert item["price_per_m2"] == round(28000 / 38.0, 2)
    assert len(str(item["price_per_m2"]).split(".")[1]) <= 2
