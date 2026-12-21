import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from flatradar.errors import ParseError, SourceError


class JsonSource:
    name = "json"

    def __init__(self, path: Path) -> None:
        self._path = path

    def read(self) -> Iterator[dict[str, Any]]:
        try:
            handle = self._path.open(encoding="utf-8")
        except OSError as exc:
            raise SourceError(f"cannot open {self._path}") from exc

        # Any виправданий: структура рядка стане відомою після валідації
        with handle as f:
            try:
                rows = json.load(f)
            except json.JSONDecodeError as exc:
                raise ParseError(f"invalid JSON in {self._path}") from exc
        yield from rows
