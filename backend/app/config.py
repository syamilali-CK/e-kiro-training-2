"""Application settings. Fails at start, naming every missing required variable."""

import sys
from functools import lru_cache

import re

from pydantic import SecretStr, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


ALLOWED_PROVIDERS = ("mock", "bedrock")
BEDROCK_REQUIRED = ("AWS_BEARER_TOKEN_BEDROCK", "AWS_REGION", "BEDROCK_MODEL_ID")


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
    UPLOAD_DIR: str = "/data/uploads"
    SAMPLE_DATA_DIR: str = "/sample-data"

    # AI extraction. Bedrock values are required only when EXTRACTION_PROVIDER is "bedrock".
    EXTRACTION_PROVIDER: str = "mock"
    AWS_BEARER_TOKEN_BEDROCK: SecretStr | None = None
    AWS_REGION: str | None = None
    BEDROCK_MODEL_ID: str | None = None
    BEDROCK_TIMEOUT_SECONDS: int = 30

    @field_validator("EXTRACTION_PROVIDER", mode="before")
    @classmethod
    def _check_provider(cls, v):
        if v is None:
            return "mock"
        if not isinstance(v, str):
            raise ValueError("invalid provider")
        v = v.strip()
        if v == "":
            return "mock"
        if v not in ALLOWED_PROVIDERS:
            raise ValueError("invalid provider")
        return v

    @field_validator("BEDROCK_TIMEOUT_SECONDS", mode="before")
    @classmethod
    def _check_timeout(cls, v):
        # Whole number only: no floats, no signs, no empty string.
        if isinstance(v, bool) or not isinstance(v, (int, str)):
            raise ValueError("invalid timeout")
        if isinstance(v, str):
            v = v.strip()
            if not re.fullmatch(r"[0-9]{1,6}", v):
                raise ValueError("invalid timeout")
            v = int(v)
        if not 1 <= v <= 120:
            raise ValueError("invalid timeout")
        return v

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


class ConfigError(RuntimeError):
    """Invalid configuration. The message names variables, never their values."""


def _is_blank(value) -> bool:
    if value is None:
        return True
    if isinstance(value, SecretStr):
        value = value.get_secret_value()
    return not str(value).strip()


def load_settings() -> Settings:
    """Build Settings, raising MissingSettingsError that names every missing variable."""
    try:
        settings = Settings()  # type: ignore[call-arg]
    except ValidationError as exc:
        errors = exc.errors()
        missing = [str(e["loc"][0]) for e in errors if e["type"] == "missing"]
        if missing:
            raise MissingSettingsError(missing) from None
        bad = {str(e["loc"][0]) for e in errors if e["loc"]}
        messages = []
        if "EXTRACTION_PROVIDER" in bad:
            messages.append(
                "EXTRACTION_PROVIDER must be one of: " + ", ".join(ALLOWED_PROVIDERS)
            )
        if "BEDROCK_TIMEOUT_SECONDS" in bad:
            messages.append(
                "BEDROCK_TIMEOUT_SECONDS must be a whole number from 1 to 120"
            )
        if messages:
            raise ConfigError("; ".join(messages)) from None
        raise
    if settings.EXTRACTION_PROVIDER == "bedrock":
        unset = [n for n in BEDROCK_REQUIRED if _is_blank(getattr(settings, n))]
        if unset:
            raise ConfigError(
                "EXTRACTION_PROVIDER is bedrock but these variable(s) are unset or empty: "
                + ", ".join(unset)
            )
    return settings


@lru_cache
def get_settings() -> Settings:
    try:
        return load_settings()
    except (MissingSettingsError, ConfigError) as exc:
        # Exit non-zero before anything is served; the message names each variable.
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
