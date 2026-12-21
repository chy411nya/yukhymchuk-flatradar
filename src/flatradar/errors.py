"""Ієрархія винятків застосунку: один корінь, кілька конкретних нащадків."""


class FlatRadarError(Exception):
    """Базовий виняток застосунку."""


class SourceError(FlatRadarError):
    """Проблема з джерелом даних: файл, мережа, формат."""


class ParseError(SourceError):
    """Запис або файл не вдалося розібрати."""


class ConfigError(FlatRadarError):
    """Некоректна конфігурація застосунку."""


class StorageError(FlatRadarError):
    """Проблема зі сховищем: підключення, схема, транзакція."""
