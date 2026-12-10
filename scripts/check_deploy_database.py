"""Verify the production database from the application container before replacing it."""

import ipaddress
import os
import time

import psycopg
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from src.buyer.database import DATABASE_NAME, DATABASE_USER, load_database_settings
from src.buyer.postgres_migrations import apply_migrations
from src.buyer.runtime_settings import read_runtime_settings, write_runtime_settings

LEGACY_HOSTS = {"192.168.129.39", "172.20.0.2", "postgres-postgres-1"}
PRODUCTION_DATABASE_HOST = "postgres-postgres-1"


def check_connection(dsn):
    with psycopg.connect(dsn, connect_timeout=5) as connection:
        connection.execute("SELECT id FROM users LIMIT 1").fetchone()
        connection.execute("SELECT id FROM searches LIMIT 1").fetchone()


def wait_for_active_search(dsn):
    deadline = time.monotonic() + 1800
    with psycopg.connect(dsn, connect_timeout=5, autocommit=True) as connection:
        active_query = """
            SELECT EXISTS (
                SELECT 1 FROM runs
                WHERE status = 'running' AND started_at > now() - interval '1 day'
            )
        """
        while connection.execute(active_query).fetchone()[0]:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise SystemExit("Deployment deferred because a search is still running.")
            print("Waiting for the active search before applying migrations.", flush=True)
            time.sleep(min(30, remaining))


def connection_error(error):
    reason = str(error).lower()
    for phrase in ("no pg_hba.conf entry", "password authentication failed", "connection refused",
                   "timeout expired", "could not translate host name", "no route to host",
                   "network is unreachable", "server closed the connection", "no such file or directory",
                   "name or service not known", "temporary failure in name resolution", "connection timed out"):
        if phrase in reason:
            return phrase
    return type(error).__name__


def main():
    settings = load_database_settings()
    dsn = settings.dsn
    try:
        check_connection(dsn)
    except psycopg.OperationalError as original:
        fields = conninfo_to_dict(settings.dsn)
        print(f"Configured PostgreSQL endpoint: {connection_error(original)}.")
        if settings.mode != "local" or (
            fields.get("dbname"), fields.get("user")
        ) != (DATABASE_NAME, DATABASE_USER):
            raise

        # Use the shared Docker network for the known production database.
        # Its IP can change when the PostgreSQL container is recreated.
        address = os.getenv("IMMOWBOT_DATABASE_CONTAINER_ADDRESS")
        current_host = fields.get("host")
        if current_host not in LEGACY_HOSTS and not address:
            raise

        if address:
            address = str(ipaddress.IPv4Address(address))
        hosts = [PRODUCTION_DATABASE_HOST, address]
        for host in hosts:
            if not host or host == fields.get("host"):
                continue
            dsn = make_conninfo(settings.dsn, host=host)
            try:
                check_connection(dsn)
            except psycopg.OperationalError as error:
                print(f"PostgreSQL candidate {host}: {connection_error(error)}")
                continue
            runtime = read_runtime_settings()
            runtime["database"] = {"mode": settings.mode, "dsn": dsn}
            write_runtime_settings(runtime)
            print("Updated the database address after verifying PostgreSQL on the shared network.")
            break
        else:
            raise original

    wait_for_active_search(dsn)
    applied = apply_migrations(dsn, owner_role=None)
    if applied:
        print("Applied migrations: " + ", ".join(applied))
    print("Production database connection and schema verified.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        # Logs are public. Avoid printing DSNs or values from runtime settings.
        raise SystemExit(f"Production database preflight failed: {connection_error(error)}") from None
