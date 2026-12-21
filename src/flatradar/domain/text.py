def normalize_title(raw: str | None) -> str:
    return " ".join((raw or "").split()).lower()
