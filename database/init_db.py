"""
database/init_db.py
-------------------
Unified Dual-Backend Database Layer (PostgreSQL via psycopg 3 & SQLite 3).

Backend resolution precedence:
  1. Explicit `db_path` pointing to a SQLite file path -> SQLite
  2. Flask `current_app.config["DATABASE_URL"]` (when key is set in app context)
  3. `Config.DATABASE_URL` (PostgreSQL URL from environment, e.g. Supabase Session Pooler)
  4. SQLite fallback (`current_app.config["DB_PATH"]` or `Config.DB_PATH`)

All existing app queries continue to run safely on both backends via parameterized
execution (`?` auto-translated to `%s` on PostgreSQL outside quoted string literals).
"""

import atexit
from datetime import datetime
import logging
import os
import re
import sqlite3
import threading
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from config import Config

try:
    import psycopg
    from psycopg import errors as pg_errors
    from psycopg import pq
    HAS_PSYCOPG = True
except ImportError:
    psycopg = None  # type: ignore[assignment]
    pg_errors = None  # type: ignore[assignment]
    pq = None  # type: ignore[assignment]
    HAS_PSYCOPG = False

try:
    from psycopg_pool import ConnectionPool
    HAS_PSYCOPG_POOL = True
except ImportError:
    ConnectionPool = None  # type: ignore[assignment]
    HAS_PSYCOPG_POOL = False

_POOL_LOCK = threading.Lock()
_PG_POOLS: Dict[str, Any] = {}


def _pool_enabled() -> bool:
    return HAS_PSYCOPG_POOL and os.getenv("DB_POOL_ENABLED", "true").strip().lower() in ("1", "true", "yes", "on")


def _get_or_create_pool(target_url: str):
    with _POOL_LOCK:
        pool = _PG_POOLS.get(target_url)
        if pool is not None and not pool.closed:
            return pool
        max_size = max(1, min(int(os.getenv("DB_POOL_MAX_SIZE", "5")), 15))
        pool = ConnectionPool(
            conninfo=target_url,
            min_size=1,
            max_size=max_size,
            timeout=15.0,
            max_idle=120.0,
            max_lifetime=1800.0,
            open=True,
            kwargs={"connect_timeout": 20},
            check=ConnectionPool.check_connection,
        )
        _PG_POOLS[target_url] = pool
        logger.info("Initialized bounded PostgreSQL ConnectionPool (min=1, max=%d)", max_size)
        return pool


def close_pg_pools() -> None:
    """Gracefully close all open PostgreSQL connection pools."""
    with _POOL_LOCK:
        for pool in list(_PG_POOLS.values()):
            try:
                pool.close()
            except Exception:
                pass
        _PG_POOLS.clear()


atexit.register(close_pg_pools)

logger = logging.getLogger(__name__)

BASE_DIR = os.path.abspath(os.path.dirname(os.path.dirname(__file__)))
DB_PATH = Config.DB_PATH

INTEGRITY_ERRORS: Tuple[type, ...] = (
    (sqlite3.IntegrityError, psycopg.IntegrityError)
    if HAS_PSYCOPG
    else (sqlite3.IntegrityError,)
)
DB_ERRORS: Tuple[type, ...] = (
    (sqlite3.Error, psycopg.Error)
    if HAS_PSYCOPG
    else (sqlite3.Error,)
)


def redact_db_url(url: str) -> str:
    """Redact credentials from a PostgreSQL connection URL before logging."""
    if not url:
        return ""
    return re.sub(
        r"(postgres(?:ql)?://[^:\s/@]+:)([^@\s]+)(@)",
        r"\1***\3",
        url,
        flags=re.IGNORECASE,
    )


def get_database_url() -> str:
    """Resolve active PostgreSQL DATABASE_URL dynamically (test-isolation aware)."""
    try:
        from flask import current_app, has_app_context
        if has_app_context() and "DATABASE_URL" in current_app.config:
            val = (current_app.config.get("DATABASE_URL") or "").strip()
            if val.startswith("postgres://"):
                val = "postgresql://" + val[len("postgres://"):]
            return val
    except Exception:
        pass
    val = (Config.DATABASE_URL or "").strip()
    if val.startswith("postgres://"):
        val = "postgresql://" + val[len("postgres://"):]
    return val


def get_db_path() -> str:
    """Resolve the active SQLite database path dynamically (test-isolation aware)."""
    try:
        from flask import current_app, has_app_context
        if has_app_context():
            return current_app.config.get("DB_PATH", Config.DB_PATH)
    except Exception:
        pass
    return Config.DB_PATH


def is_postgres(db_path: Optional[str] = None) -> bool:
    """Return True when the resolved active database backend is PostgreSQL."""
    if db_path:
        return db_path.startswith(("postgres://", "postgresql://"))
    return get_database_url().startswith(("postgres://", "postgresql://"))


def get_backend_name(db_path: Optional[str] = None) -> str:
    """Return non-sensitive backend identifier ('postgresql' or 'sqlite')."""
    return "postgresql" if is_postgres(db_path) else "sqlite"


def _translate_placeholders(sql: str) -> str:
    """Convert SQLite '?' placeholders to psycopg '%s' while ignoring quoted literals and escaping '%'."""
    out: List[str] = []
    in_single = False
    in_double = False
    i = 0
    length = len(sql)
    while i < length:
        ch = sql[i]
        if ch == "'" and not in_double:
            if in_single and i + 1 < length and sql[i + 1] == "'":
                out.append("''")
                i += 2
                continue
            in_single = not in_single
            out.append(ch)
        elif ch == '"' and not in_single:
            in_double = not in_double
            out.append(ch)
        elif ch == "?" and not in_single and not in_double:
            out.append("%s")
        elif ch == "%" and not in_single and not in_double:
            out.append("%%")
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def _normalize_cell(val: Any) -> Any:
    if isinstance(val, datetime):
        return val.isoformat()
    return val


class CompatRow(dict):
    """Row mapping compatible with both sqlite3.Row (row[0], row['col'], dict(row)) and psycopg."""

    def __init__(self, columns: Sequence[str], values: Sequence[Any]):
        normalized = tuple(_normalize_cell(v) for v in values)
        super().__init__(zip(columns, normalized))
        self._values = normalized

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._values[key]
        return super().__getitem__(key)

    def __iter__(self):
        return iter(self._values)

    def keys(self):
        return super().keys()


class _CompatCursor:
    """Thin psycopg cursor wrapper mimicking the sqlite3.Cursor interface used across ResQ AI."""

    def __init__(self, raw_cursor, row_factory: bool = False):
        self._cur = raw_cursor
        self._row_factory = row_factory
        self._last_id: Optional[int] = None

    @property
    def rowcount(self) -> int:
        return self._cur.rowcount

    @property
    def lastrowid(self) -> Optional[int]:
        return self._last_id

    @property
    def description(self):
        return self._cur.description

    def execute(self, sql: str, params: Sequence[Any] = ()):
        pg_sql = _translate_placeholders(sql)
        self._last_id = None
        if params:
            self._cur.execute(pg_sql, tuple(params))
        else:
            self._cur.execute(pg_sql)
        return self

    def executemany(self, sql: str, seq_of_params: Iterable[Sequence[Any]]):
        pg_sql = _translate_placeholders(sql)
        self._cur.executemany(pg_sql, [tuple(p) for p in seq_of_params])
        return self

    def _wrap_row(self, row):
        if row is None:
            return None
        if self._row_factory and self._cur.description:
            cols = [desc.name for desc in self._cur.description]
            return CompatRow(cols, row)
        return tuple(_normalize_cell(v) for v in row)

    def fetchone(self):
        return self._wrap_row(self._cur.fetchone())

    def fetchall(self):
        rows = self._cur.fetchall()
        if not rows:
            return []
        if self._row_factory and self._cur.description:
            cols = [desc.name for desc in self._cur.description]
            return [CompatRow(cols, r) for r in rows]
        return [tuple(_normalize_cell(v) for v in r) for r in rows]

    def close(self) -> None:
        self._cur.close()


class _CompatPGConnection:
    """Thin psycopg connection wrapper with pool-safe transaction cleanup and close."""

    backend = "postgresql"

    def __init__(self, raw_conn, row_factory: bool = False, pool=None):
        self._conn = raw_conn
        self._row_factory = row_factory
        self._pool = pool
        self._closed = False

    def cursor(self) -> _CompatCursor:
        return _CompatCursor(self._conn.cursor(), row_factory=self._row_factory)

    def execute(self, sql: str, params: Sequence[Any] = ()) -> _CompatCursor:
        cur = self.cursor()
        cur.execute(sql, params)
        return cur

    def executemany(self, sql: str, seq_of_params: Iterable[Sequence[Any]]) -> _CompatCursor:
        cur = self.cursor()
        cur.executemany(sql, seq_of_params)
        return cur

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self._pool is not None:
            try:
                if pq is not None and not self._conn.closed:
                    if self._conn.info.transaction_status != pq.TransactionStatus.IDLE:
                        self._conn.rollback()
            except Exception:
                pass
            self._pool.putconn(self._conn)
        else:
            self._conn.close()

    def __enter__(self) -> "_CompatPGConnection":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> bool:
        try:
            if exc_type is not None:
                self._conn.rollback()
        finally:
            self.close()
        return False


def get_db_connection(row_factory: bool = False, db_path: Optional[str] = None):
    """
    Create a production-safe database connection (pooled PostgreSQL if DATABASE_URL
    is active, otherwise SQLite with busy timeout and foreign key enforcement).
    """
    if is_postgres(db_path):
        if not HAS_PSYCOPG:
            raise RuntimeError(
                "DATABASE_URL is configured for PostgreSQL, but psycopg is not installed."
            )
        target_url = db_path if (db_path and db_path.startswith(("postgres://", "postgresql://"))) else get_database_url()
        if _pool_enabled():
            pool = _get_or_create_pool(target_url)
            raw_conn = pool.getconn()
            return _CompatPGConnection(raw_conn, row_factory=row_factory, pool=pool)
        raw_conn = psycopg.connect(target_url, connect_timeout=20)
        return _CompatPGConnection(raw_conn, row_factory=row_factory)

    target = db_path or get_db_path()
    conn = sqlite3.connect(target, timeout=15.0)
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    if row_factory:
        conn.row_factory = sqlite3.Row
    return conn


def get_table_columns(conn, table: str) -> List[str]:
    """Return ordered column names for `table` on either PostgreSQL or SQLite."""
    cur = conn.cursor()
    if getattr(conn, "backend", "sqlite") == "postgresql":
        cur.execute(
            """
            SELECT column_name
            FROM information_schema.columns
            WHERE table_schema = current_schema() AND table_name = ?
            ORDER BY ordinal_position
            """,
            (table,),
        )
        return [row[0] for row in cur.fetchall()]
    cur.execute(f"PRAGMA table_info({table});")
    return [col[1] for col in cur.fetchall()]


def insert_returning_id(cursor, conn, sql: str, params: Sequence[Any], id_column: str = "id") -> int:
    """Execute an INSERT statement and return the generated primary key on both backends."""
    if getattr(conn, "backend", "sqlite") == "postgresql":
        sql_clean = sql.rstrip().rstrip(";")
        if "returning " not in sql_clean.lower():
            sql_clean = f"{sql_clean} RETURNING {id_column}"
        cursor.execute(sql_clean, params)
        row = cursor.fetchone()
        return int(row[0])
    cursor.execute(sql, params)
    return int(cursor.lastrowid)


def _ensure_sqlite_column(cursor: sqlite3.Cursor, table: str, column: str, definition: str) -> None:
    """Safely add a column on SQLite if it does not already exist (idempotent migration)."""
    cursor.execute(f"PRAGMA table_info({table});")
    existing = {col[1] for col in cursor.fetchall()}
    if column not in existing:
        cursor.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition};")


def _init_postgres_schema(target_url: str) -> str:
    if not HAS_PSYCOPG:
        raise RuntimeError("psycopg is required to initialize PostgreSQL schema.")

    with psycopg.connect(target_url, connect_timeout=10) as conn:
        with conn.cursor() as cursor:
            # 1. Incidents
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS incidents (
                id INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                type TEXT,
                severity TEXT,
                description TEXT,
                latitude DOUBLE PRECISION,
                longitude DOUBLE PRECISION,
                timestamp TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
                status TEXT DEFAULT 'ACTIVE',
                incident_uid TEXT,
                location_description TEXT,
                verification_status TEXT DEFAULT 'UNVERIFIED',
                source TEXT DEFAULT 'MANUAL'
            );
            """)
            cursor.execute("ALTER TABLE incidents ADD COLUMN IF NOT EXISTS status TEXT DEFAULT 'ACTIVE';")
            cursor.execute("ALTER TABLE incidents ADD COLUMN IF NOT EXISTS incident_uid TEXT;")
            cursor.execute("ALTER TABLE incidents ADD COLUMN IF NOT EXISTS location_description TEXT;")
            cursor.execute("ALTER TABLE incidents ADD COLUMN IF NOT EXISTS verification_status TEXT DEFAULT 'UNVERIFIED';")
            cursor.execute("ALTER TABLE incidents ADD COLUMN IF NOT EXISTS source TEXT DEFAULT 'MANUAL';")

            # 2. Incident Events
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS incident_events (
                id INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                incident_id INTEGER NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
                event_type TEXT NOT NULL,
                description TEXT NOT NULL,
                severity TEXT,
                created_by TEXT DEFAULT 'AI',
                timestamp TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
            );
            """)

            # 3. Incident Archive
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS incident_archive (
                id INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                original_incident_id INTEGER,
                incident_type TEXT,
                severity TEXT,
                status TEXT,
                description TEXT,
                archived_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
            );
            """)

            # 4. Emergency Shelters
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS shelters (
                id INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                name TEXT NOT NULL,
                latitude DOUBLE PRECISION NOT NULL,
                longitude DOUBLE PRECISION NOT NULL,
                address TEXT,
                capacity INTEGER NOT NULL,
                occupied INTEGER DEFAULT 0,
                available INTEGER DEFAULT 0,
                medical INTEGER DEFAULT 0,
                food INTEGER DEFAULT 0,
                water INTEGER DEFAULT 0,
                electricity INTEGER DEFAULT 0,
                internet INTEGER DEFAULT 0,
                status TEXT DEFAULT 'OPEN',
                phone TEXT,
                created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
            );
            """)

            # 5. Chat Sessions
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS chat_sessions (
                session_id TEXT PRIMARY KEY,
                state_json TEXT NOT NULL,
                history_json TEXT NOT NULL DEFAULT '[]',
                updated_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
            );
            """)

            # 6. Users
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                username TEXT UNIQUE NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'PUBLIC_USER',
                created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
            );
            """)

            # 7. Performance Indexes
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_incidents_status ON incidents(status);")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_incidents_severity ON incidents(severity);")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_incidents_type ON incidents(type);")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_incidents_timestamp ON incidents(timestamp);")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_incidents_uid ON incidents(incident_uid);")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_events_incident_id ON incident_events(incident_id);")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_shelters_status ON shelters(status);")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_archive_orig_id ON incident_archive(original_incident_id);")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_users_username ON users(username);")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_chat_sessions_updated ON chat_sessions(updated_at);")
        conn.commit()

    safe_label = redact_db_url(target_url)
    print("PostgreSQL Database Initialized & Synchronized Successfully at:", safe_label)
    return safe_label


def _init_sqlite_schema(target_path: str) -> str:
    parent_dir = os.path.dirname(target_path)
    if parent_dir:
        os.makedirs(parent_dir, exist_ok=True)

    conn = sqlite3.connect(target_path, timeout=15.0)
    try:
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA busy_timeout = 5000;")
        cursor = conn.cursor()

        # 1. Incidents Table
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS incidents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            type TEXT,
            severity TEXT,
            description TEXT,
            latitude REAL,
            longitude REAL,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
            status TEXT DEFAULT 'ACTIVE'
        );
        """)

        # Non-destructive safe migrations preserving all existing rows
        _ensure_sqlite_column(cursor, "incidents", "status", "TEXT DEFAULT 'ACTIVE'")
        _ensure_sqlite_column(cursor, "incidents", "incident_uid", "TEXT")
        _ensure_sqlite_column(cursor, "incidents", "location_description", "TEXT")
        _ensure_sqlite_column(cursor, "incidents", "verification_status", "TEXT DEFAULT 'UNVERIFIED'")
        _ensure_sqlite_column(cursor, "incidents", "source", "TEXT DEFAULT 'MANUAL'")

        # 2. Incident Events Table
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS incident_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            incident_id INTEGER NOT NULL,
            event_type TEXT NOT NULL,
            description TEXT NOT NULL,
            severity TEXT,
            created_by TEXT DEFAULT 'AI',
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (incident_id) REFERENCES incidents(id) ON DELETE CASCADE
        );
        """)

        # 3. Incident Archive Table
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS incident_archive (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            original_incident_id INTEGER,
            incident_type TEXT,
            severity TEXT,
            status TEXT,
            description TEXT,
            archived_at DATETIME DEFAULT CURRENT_TIMESTAMP
        );
        """)

        # 4. Emergency Shelters Table
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS shelters (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            latitude REAL NOT NULL,
            longitude REAL NOT NULL,
            address TEXT,
            capacity INTEGER NOT NULL,
            occupied INTEGER DEFAULT 0,
            available INTEGER DEFAULT 0,
            medical INTEGER DEFAULT 0,
            food INTEGER DEFAULT 0,
            water INTEGER DEFAULT 0,
            electricity INTEGER DEFAULT 0,
            internet INTEGER DEFAULT 0,
            status TEXT DEFAULT 'OPEN',
            phone TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """)

        # 5. Persistent Chat Sessions Table
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS chat_sessions (
            session_id TEXT PRIMARY KEY,
            state_json TEXT NOT NULL,
            history_json TEXT NOT NULL DEFAULT '[]',
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """)

        # 6. Users Table
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'PUBLIC_USER',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """)

        # 7. Performance Indexes
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_incidents_status ON incidents(status);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_incidents_severity ON incidents(severity);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_incidents_type ON incidents(type);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_incidents_timestamp ON incidents(timestamp);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_incidents_uid ON incidents(incident_uid);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_events_incident_id ON incident_events(incident_id);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_shelters_status ON shelters(status);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_archive_orig_id ON incident_archive(original_incident_id);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_users_username ON users(username);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_chat_sessions_updated ON chat_sessions(updated_at);")

        conn.commit()
    finally:
        conn.close()

    print("Database Initialized & Synchronized Successfully at:", target_path)
    return target_path


def init_database(db_path: Optional[str] = None) -> str:
    """Initialize schema idempotently on PostgreSQL (if configured) or SQLite."""
    if is_postgres(db_path):
        target_url = db_path if (db_path and db_path.startswith(("postgres://", "postgresql://"))) else get_database_url()
        return _init_postgres_schema(target_url)
    target_path = db_path or get_db_path()
    return _init_sqlite_schema(target_path)


if __name__ == "__main__":
    init_database()
