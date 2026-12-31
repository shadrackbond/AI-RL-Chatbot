"""An explicit, read-only connection check; migrations never run at API startup."""

import json

import psycopg

from app.config import Settings

TABLES = (
    "sources",
    "source_versions",
    "passages",
    "ingestion_runs",
    "embedding_models",
    "passage_embeddings",
)


def check_database(settings: Settings) -> dict[str, str]:
    if settings.database_url is None:
        return {"status": "not_configured"}
    try:
        with psycopg.connect(
            settings.database_url.get_secret_value(),
            connect_timeout=5,
            prepare_threshold=None,
            application_name="ccri-database-check",
        ) as connection:
            connection.execute("set transaction read only")
            connection.execute("set local statement_timeout = '3s'")
            extension = connection.execute(
                "select e.extversion from pg_extension e join pg_namespace n "
                "on n.oid=e.extnamespace where e.extname='vector' and n.nspname='extensions'"
            ).fetchone()
            tables = connection.execute(
                "select tablename, rowsecurity from pg_tables where schemaname='ccri'"
            ).fetchall()
            actual = {name: secured for name, secured in tables}
            if extension is None or not all(actual.get(name) for name in TABLES):
                return {"status": "schema_not_ready"}
            # Verify actual read permission without retrieving corpus contents.
            connection.execute(
                "select 1 from ccri.sources, ccri.source_versions, ccri.passages, "
                "ccri.ingestion_runs, ccri.embedding_models, ccri.passage_embeddings limit 0"
            )
            return {"status": "ready", "vector_version": extension[0]}
    except psycopg.Error:
        # Exceptions can contain connection identifiers and credentials. Do not print them.
        return {"status": "unavailable"}


def main() -> None:
    result = check_database(Settings())
    print(json.dumps(result))
    raise SystemExit(0 if result["status"] == "ready" else 1)


if __name__ == "__main__":
    main()
