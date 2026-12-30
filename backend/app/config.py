"""Validated configuration loaded from the backend's own .env file."""

from pathlib import Path

from pydantic import AnyHttpUrl, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="CCRI_",
        env_file=Path(__file__).resolve().parents[1] / ".env",
        env_file_encoding="utf-8",
        extra="forbid",
    )

    cors_origins: list[AnyHttpUrl] = Field(
        default=["http://localhost:3000", "http://127.0.0.1:3000"],
        min_length=1,
    )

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
