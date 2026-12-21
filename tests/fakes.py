from collections.abc import Iterator
from typing import Any


class FakeSource:
    """Підставне джерело: віддає задані записи без файлів і мережі."""

    def __init__(self, rows: list[dict[str, Any]], name: str = "fake") -> None:
        self.name = name
        self._rows = rows
        self.rows_given = 0

    def read(self) -> Iterator[dict[str, Any]]:
        for row in self._rows:
            self.rows_given += 1
            yield row
