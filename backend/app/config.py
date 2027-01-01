"""Validated configuration loaded from the backend's own .env file."""

from pathlib import Path

from psycopg.conninfo import conninfo_to_dict
from pydantic import AnyHttpUrl, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="CCRI_",
        env_file=Path(__file__).resolve().parents[1] / ".env",
        env_file_encoding="utf-8",
        extra="forbid",
        hide_input_in_errors=True,
    )

    cors_origins: list[AnyHttpUrl] = Field(
        default=["http://localhost:3000", "http://127.0.0.1:3000"],
        min_length=1,
    )
    database_url: SecretStr | None = Field(default=None, repr=False)
    extraction_preview_enabled: bool = False

    @field_validator("database_url", mode="before")
    @classmethod
    def validate_database_url(cls, value):
        if value in (None, ""):
            return None
        raw = value.get_secret_value() if isinstance(value, SecretStr) else value
        try:
            if not isinstance(raw, str) or not raw.startswith(("postgresql://", "postgres://")):
                raise ValueError
            parameters = conninfo_to_dict(raw)
            if not all(parameters.get(key) for key in ("host", "user", "dbname")):
                raise ValueError
            local = parameters["host"] in {"localhost", "127.0.0.1", "::1"}
            if not local and parameters.get("sslmode") not in {
                "require",
                "verify-ca",
                "verify-full",
            }:
                raise ValueError
        except Exception:
            raise ValueError(
                "Database URL must be a PostgreSQL URI with host, user and database; "
                "remote connections require sslmode=require or stronger"
            ) from None
        return value

    @field_validator("cors_origins")
    @classmethod
    def validate_origins(cls, values: list[AnyHttpUrl]) -> list[AnyHttpUrl]:
        for value in values:
            if (
                value.path not in (None, "/")
                or value.query is not None
                or value.fragment is not None
                or value.username is not None
                or value.password is not None
            ):
                raise ValueError(
                    "CORS origins must contain only a scheme, hostname and optional port"
                )
        return values
