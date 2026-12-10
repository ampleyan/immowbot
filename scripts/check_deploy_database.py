"""Verify the production database from the application container before replacing it."""

import psycopg
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from src.buyer.database import DATABASE_NAME, DATABASE_USER, load_database_settings
from src.buyer.runtime_settings import read_runtime_settings, write_runtime_settings

LEGACY_LAN_HOST = "192.168.129.39"
PRODUCTION_DATABASE_HOST = "postgres-postgres-1"


def check_connection(dsn):
    with psycopg.connect(dsn, connect_timeout=5) as connection:
        connection.execute("SELECT id FROM users LIMIT 1").fetchone()
        connection.execute("SELECT id FROM searches LIMIT 1").fetchone()


def main():
    settings = load_database_settings()
    try:
        check_connection(settings.dsn)
    except psycopg.OperationalError:
        fields = conninfo_to_dict(settings.dsn)
        if settings.mode != "local" or (
            fields.get("host"), fields.get("dbname"), fields.get("user")
        ) != (LEGACY_LAN_HOST, DATABASE_NAME, DATABASE_USER):
            raise

        # Production shares a Docker network with PostgreSQL. The LAN DSN
        # shipped in the development checkout is unreachable on that network.
        dsn = make_conninfo(settings.dsn, host=PRODUCTION_DATABASE_HOST)
        check_connection(dsn)
        runtime = read_runtime_settings()
        runtime["database"] = {"mode": settings.mode, "dsn": dsn}
        write_runtime_settings(runtime)
        print("Updated the legacy database address to the verified PostgreSQL container address.")

    print("Production database connection and schema verified.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        # Logs are public. Avoid printing DSNs or values from runtime settings.
        raise SystemExit(f"Production database preflight failed: {type(error).__name__}") from None
