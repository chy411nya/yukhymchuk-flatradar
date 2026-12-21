def normalize_district(raw: str | None) -> str | None:
    normalized = " ".join((raw or "").split()).lower()
    return normalized or None
