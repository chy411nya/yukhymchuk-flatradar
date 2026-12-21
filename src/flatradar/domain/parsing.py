from flatradar.domain.text import normalize_title


def normalize_row(row: dict[str, str]) -> dict[str, str]:
    return {**row, "title": normalize_title(row.get("title", ""))}
