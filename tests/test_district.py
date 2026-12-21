import pytest

from flatradar.domain.district import normalize_district


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("  Подільський ", "подільський"), ("Київ   Центр", "київ центр"), ("", None), (None, None)],
)
def test_normalize_district(raw: str | None, expected: str | None) -> None:
    assert normalize_district(raw) == expected
