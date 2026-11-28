"""Database access with a psycopg connection pool.

Every query in the app goes through these helpers and passes values as
parameters (%s placeholders). psycopg sends values separately from the SQL
text, so user input can never change the structure of a query. That is the
app's defence against SQL injection.
"""
import atexit
from contextlib import contextmanager

from flask import current_app
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

_pool = None


def init_pool(app):
    """Create one pool per process. Called from create_app()."""
    global _pool
    url = app.config.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not set. Copy .env.example to .env and fill it in.")
    if _pool is not None:
        _pool.close()
    _pool = ConnectionPool(
        conninfo=url,
        min_size=app.config["DB_POOL_MIN"],
        max_size=app.config["DB_POOL_MAX"],
        # connect_timeout: fail fast instead of hanging if the DB is unreachable
        kwargs={"row_factory": dict_row, "connect_timeout": 10},
        timeout=10,  # max wait for a free connection before raising PoolTimeout
        # Check a connection is alive before handing it out. Free-tier
        # databases close idle connections, so this avoids stale ones.
        check=ConnectionPool.check_connection,
        open=True,
    )
    atexit.register(close_pool)


def close_pool():
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


def get_pool():
    if _pool is None:
        raise RuntimeError("Database pool not initialised")
    return _pool


def query_all(sql, params=None):
    with get_pool().connection() as conn:
        return conn.execute(sql, params).fetchall()


def query_one(sql, params=None):
    with get_pool().connection() as conn:
        return conn.execute(sql, params).fetchone()


def execute(sql, params=None):
    """Run INSERT/UPDATE/DELETE. Returns the first row if the SQL has RETURNING."""
    with get_pool().connection() as conn:
        cur = conn.execute(sql, params)
        return cur.fetchone() if cur.description else None


@contextmanager
def transaction():
    """Run several statements atomically: all commit, or all roll back.

    Usage:
        with transaction() as conn:
            conn.execute("SELECT ... FOR UPDATE", (...))
            conn.execute("INSERT ...", (...))
    """
    with get_pool().connection() as conn:
        with conn.transaction():
            yield conn


def run_sql_file(path):
    """Execute a whole .sql file (used by the init-db command)."""
    with open(path, encoding="utf-8") as f:
        sql = f.read()
    with get_pool().connection() as conn:
        conn.execute(sql)
    current_app.logger.info("Ran %s", path)
