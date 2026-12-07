"""Application settings. Fails at start, naming every missing required variable."""

import sys
from functools import lru_cache

from pydantic import ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", case_sensitive=True)

    POSTGRES_USER: str
    POSTGRES_PASSWORD: str
    POSTGRES_DB: str
    POSTGRES_HOST: str
    SESSION_SECRET: str
    FRONTEND_ORIGIN: str

    POSTGRES_PORT_INTERNAL: int = 5432
    SESSION_IDLE_MINUTES: int = 30
    COOKIE_SECURE: bool = False
    APP_TIMEZONE: str = "Asia/Kuala_Lumpur"

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+psycopg://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT_INTERNAL}/{self.POSTGRES_DB}"
        )


class MissingSettingsError(RuntimeError):
    def __init__(self, names: list[str]):
        self.names = names
        super().__init__(
            "Missing required environment variable(s): " + ", ".join(names)
        )


def load_settings() -> Settings:
    """Build Settings, raising MissingSettingsError that names every missing variable."""
    try:
        return Settings()  # type: ignore[call-arg]
    except ValidationError as exc:
        missing = [str(e["loc"][0]) for e in exc.errors() if e["type"] == "missing"]
        if missing:
            raise MissingSettingsError(missing) from None
        raise


@lru_cache
def get_settings() -> Settings:
    try:
        return load_settings()
    except MissingSettingsError as exc:
        # Exit non-zero before anything is served; the message names each variable.
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
