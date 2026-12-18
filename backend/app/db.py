"""Small DB-API boundary. Production uses PostgreSQL. Tests use isolated SQLite files."""
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from app.core.config import get_settings

MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"


class Store:
    def __init__(self, conn, sqlite):
        self.conn = conn
        self.sqlite = sqlite

    def run(self, sql, args=()):
        return self.conn.execute(sql if self.sqlite else sql.replace("?", "%s"), args)

    def one(self, sql, args=()):
        row = self.run(sql, args).fetchone()
        return dict(row) if row is not None else None

    def all(self, sql, args=()):
        return [dict(row) for row in self.run(sql, args)]


@contextmanager
def transaction():
    url = get_settings().database_url
    sqlite = url.startswith("sqlite:///")
    if sqlite:
        conn = sqlite3.connect(url.removeprefix("sqlite:///"), timeout=10, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("BEGIN IMMEDIATE")
    else:
        import psycopg
        from psycopg.rows import dict_row
        # prepare_threshold=None: no server-side prepared statements, so the app also works through
        # transaction-mode poolers (Supabase/PgBouncer port 6543).
        conn = psycopg.connect(url.replace("postgresql+psycopg://", "postgresql://", 1),
                               row_factory=dict_row, connect_timeout=10, prepare_threshold=None)
    try:
        yield Store(conn, sqlite)
        conn.commit()
    finally:
        conn.close()


def database():
    with transaction() as db:
        yield db


def migrate():
    with transaction() as db:
        if not db.sqlite:
            db.run("SELECT pg_advisory_xact_lock(79942036)")
        db.run("CREATE TABLE IF NOT EXISTS schema_versions (name TEXT PRIMARY KEY)")
        for file in sorted(MIGRATIONS.glob("*.sql")):
            if db.one("SELECT name FROM schema_versions WHERE name=?", (file.name,)):
                continue
            for statement in file.read_text().split(";"):
                if statement.strip():
                    db.run(statement)
            db.run("INSERT INTO schema_versions(name) VALUES (?)", (file.name,))


if __name__ == "__main__":
    migrate()
