import pytest

from flatradar.domain.text import normalize_title


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("  2-кімнатна   ЦЕНТР ", "2-кімнатна центр"),
        ("", ""),
        ("   ", ""),
        (None, ""),
        ("2-КІМНАТНА	ЦЕНТР", "2-кімнатна центр"),
        ("Python Developer", "python developer"),
    ],
)
def test_normalize_title(raw: str | None, expected: str) -> None:
    assert normalize_title(raw) == expected
