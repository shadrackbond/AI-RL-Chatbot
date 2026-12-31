"""Run rollback-only SQL checks against a local development/test database."""

import argparse
import os
import subprocess
import sys
from pathlib import Path

import psycopg
from psycopg.conninfo import conninfo_to_dict

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--initialize-empty-local",
        action="store_true",
        help="Create Supabase-like roles and apply migrations to an empty local test DB",
    )
    args = parser.parse_args()
    uri = os.environ.get("CCRI_TEST_DATABASE_URL", "")
    if not uri or conninfo_to_dict(uri).get("host") not in {
        "127.0.0.1",
        "localhost",
        "::1",
    }:
        raise SystemExit(
            "Set CCRI_TEST_DATABASE_URL to a local PostgreSQL test database URI"
        )
    with psycopg.connect(uri, autocommit=True, prepare_threshold=None) as connection:
        if args.initialize_empty_local:
            if connection.execute(
                "select to_regnamespace('ccri') is not null"
            ).fetchone()[0]:
                raise SystemExit(
                    "Refusing to initialise a database that already has a ccri schema"
                )
            with connection.transaction():
                connection.execute("""
                    do $$ begin
                      if not exists (select 1 from pg_roles where rolname='anon') then
                        create role anon nologin;
                      end if;
                      if not exists (select 1 from pg_roles where rolname='authenticated') then
                        create role authenticated nologin;
                      end if;
                      if not exists (select 1 from pg_roles where rolname='service_role') then
                        create role service_role nologin bypassrls;
                      end if;
                    end $$;
                """)
                for migration in sorted((ROOT / "migrations").glob("*.sql")):
                    connection.execute(migration.read_text())
                    print(f"Applied {migration.name}")
        with connection.cursor() as cursor:
            cursor.execute((ROOT / "tests" / "foundation.sql").read_text())
            while cursor.nextset():
                pass
            print(cursor.fetchone()[0])
        environment = os.environ.copy()
        environment["CCRI_DATABASE_URL"] = uri
        subprocess.run(
            [sys.executable, "-m", "app.database"],
            cwd=ROOT.parent / "backend",
            env=environment,
            check=True,
        )


if __name__ == "__main__":
    try:
        main()
    except psycopg.Error:
        # Connection exceptions may disclose database credentials. CI uses disposable
        # fixtures; diagnose local SQL failures with psql's ON_ERROR_STOP, not public logs.
        raise SystemExit(
            "Database integration checks failed; inspect the local test database"
        ) from None
