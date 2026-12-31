"""Check optional configuration, secret handling and connection-check outcomes."""

from unittest.mock import MagicMock, patch

import psycopg
import pytest
from pydantic import ValidationError

from app.config import Settings
from app.database import TABLES, check_database


def test_database_is_optional():
    settings = Settings(_env_file=None)
    assert check_database(settings) == {"status": "not_configured"}
    assert Settings(_env_file=None, database_url="").database_url is None


@pytest.mark.parametrize(
    "uri",
    [
        "https://example.com",
        "postgresql://user:secret@example.com/db",
        "postgresql://user:secret@example.com/db?sslmode=disable",
        "postgresql://user:secret@/db",
        "postgresql://example.com/db?sslmode=require",
    ],
)
def test_invalid_or_unencrypted_remote_uri_is_rejected(uri):
    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None, database_url=uri)
    assert "secret" not in str(error.value)


def test_valid_uri_is_hidden_in_settings():
    settings = Settings(
        _env_file=None, database_url=("postgresql://user:secret@example.com/db?sslmode=require")
    )
    assert "secret" not in repr(settings)
    assert "secret" not in settings.model_dump_json()


def test_failed_connection_does_not_disclose_details():
    settings = Settings(_env_file=None, database_url="postgresql://user:secret@localhost/db")
    with patch("app.database.psycopg.connect", side_effect=psycopg.OperationalError("secret")):
        assert check_database(settings) == {"status": "unavailable"}


@pytest.mark.parametrize("missing", [None, "vector", "passages"])
def test_connection_verifies_extension_and_schema(missing):
    settings = Settings(_env_file=None, database_url="postgresql://postgres@localhost/postgres")
    connection = MagicMock()
    connection.execute.return_value.fetchone.return_value = (
        None if missing == "vector" else ("0.8.2",)
    )
    connection.execute.return_value.fetchall.return_value = [
        (name, True) for name in TABLES if name != missing
    ]
    with patch("app.database.psycopg.connect") as connect:
        connect.return_value.__enter__.return_value = connection
        result = check_database(settings)
        assert result["status"] == ("ready" if missing is None else "schema_not_ready")
        assert connect.call_args.kwargs["prepare_threshold"] is None
