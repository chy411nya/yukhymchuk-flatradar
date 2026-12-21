from flatradar.domain.text import normalize_title


def test_normalize_title_collapses_spaces_and_lowercases():
    assert normalize_title("  2-кімнатна   ЦЕНТР ") == "2-кімнатна центр"
