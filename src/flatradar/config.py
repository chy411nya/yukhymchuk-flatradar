from pathlib import Path
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    data_path: Path = Path("data/large.jsonl")
    db_path: Path = Path("data/flatradar.db")
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    batch_size: int = 500
    concurrency: int = 10
    api_base_url: str = ""
    api_token: SecretStr = SecretStr("")


def mask(secret: str) -> str:
    """Лишає видимими лише останні чотири символи."""
    if len(secret) <= 4:
        return "****"
    return "*" * (len(secret) - 4) + secret[-4:]
