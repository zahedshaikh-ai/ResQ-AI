"""
database/migrate_sqlite_to_postgres.py
--------------------------------------
Safe, strict, atomic migration tool from SQLite (database/resq.db)
to PostgreSQL (Supabase via DATABASE_URL).

Modes:
  --dry-run      (Default) Validates SQLite integrity, schema compatibility,
                 FK integrity, and row counts WITHOUT writing to PostgreSQL.
  --schema-only  Initializes empty PostgreSQL tables, constraints, and indexes
                 without transferring any existing records.
  --apply        Pre-checks destination tables are EMPTY, creates a fresh WAL-safe
                 SQLite backup (unless --skip-backup), initializes schema,
                 inserts ALL records inside ONE atomic transaction (strict INSERT;
                 zero silent conflict skipping), resets identity sequences,
                 verifies exact counts + normalized field-by-field content + PKs +
                 FKs + incident_uids BEFORE committing (rolls back on any mismatch),
                 and re-verifies persistence on a fresh second connection.

Never prints credentials or connection secrets.
"""

import argparse
from datetime import datetime, timezone
import os
import sqlite3
import sys
from typing import Any, Dict, List, Optional, Tuple

PROJECT_ROOT = os.path.abspath(os.path.dirname(os.path.dirname(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from config import Config
from database.init_db import (
    HAS_PSYCOPG,
    _init_postgres_schema,
    get_database_url,
    redact_db_url,
)

if HAS_PSYCOPG:
    import psycopg

# Tables ordered to satisfy foreign-key dependencies
MIGRATION_TABLES: List[Tuple[str, str, List[str]]] = [
    (
        "incidents",
        "id",
        [
            "id",
            "type",
            "severity",
            "description",
            "latitude",
            "longitude",
            "timestamp",
            "status",
            "incident_uid",
            "location_description",
            "verification_status",
            "source",
        ],
    ),
    (
        "incident_events",
        "id",
        [
            "id",
            "incident_id",
            "event_type",
            "description",
            "severity",
            "created_by",
            "timestamp",
        ],
    ),
    (
        "incident_archive",
        "id",
        [
            "id",
            "original_incident_id",
            "incident_type",
            "severity",
            "status",
            "description",
            "archived_at",
        ],
    ),
    (
        "shelters",
        "id",
        [
            "id",
            "name",
            "latitude",
            "longitude",
            "address",
            "capacity",
            "occupied",
            "available",
            "medical",
            "food",
            "water",
            "electricity",
            "internet",
            "status",
            "phone",
            "created_at",
        ],
    ),
    (
        "chat_sessions",
        "session_id",
        ["session_id", "state_json", "history_json", "updated_at"],
    ),
    (
        "users",
        "id",
        ["id", "username", "email", "password_hash", "role", "created_at"],
    ),
]


def _normalize_value(val: Any) -> Any:
    """Normalize timestamps & floats for strict cross-backend content comparison."""
    if val is None:
        return None
    if isinstance(val, datetime):
        if val.tzinfo is None:
            val = val.replace(tzinfo=timezone.utc)
        return val.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(val, float):
        return round(val, 6)
    if isinstance(val, str):
        # Attempt normalizing SQLite 'YYYY-MM-DD HH:MM:SS' or ISO strings consistently
        s = val.strip()
        if len(s) >= 19 and s[4] == "-" and s[7] == "-" and s[10] in (" ", "T"):
            try:
                dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                return dt.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
            except ValueError:
                pass
        return val
    return val


def create_sqlite_backup(sqlite_path: str, backup_dir: str) -> str:
    """Create a WAL-safe online backup of SQLite and verify PRAGMA integrity_check."""
    os.makedirs(backup_dir, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    dst = os.path.join(backup_dir, f"resq_backup_{ts}.db")
    src_conn = sqlite3.connect(sqlite_path, timeout=15.0)
    dst_conn = sqlite3.connect(dst, timeout=15.0)
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()

    with sqlite3.connect(dst) as chk:
        integrity = chk.execute("PRAGMA integrity_check;").fetchone()[0]
    if integrity != "ok":
        raise RuntimeError(f"Backup integrity check failed: {integrity}")
    return dst


def inspect_sqlite_source(sqlite_path: str) -> Dict[str, Any]:
    """Read-only inspection of SQLite source database, row counts, and orphan FK checks."""
    if not os.path.exists(sqlite_path):
        raise FileNotFoundError(f"SQLite source database not found: {sqlite_path}")

    conn = sqlite3.connect(sqlite_path)
    conn.row_factory = sqlite3.Row
    try:
        integrity = conn.execute("PRAGMA integrity_check;").fetchone()[0]
        existing_tables = {
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
        }

        table_reports: Dict[str, Dict[str, Any]] = {}
        payloads: Dict[str, List[Tuple[Any, ...]]] = {}

        for table, pk_col, target_cols in MIGRATION_TABLES:
            if table not in existing_tables:
                table_reports[table] = {
                    "exists": False,
                    "rows": 0,
                    "present_cols": [],
                    "defaulted_cols": list(target_cols),
                }
                payloads[table] = []
                continue

            src_cols = [r[1] for r in conn.execute(f"PRAGMA table_info({table});").fetchall()]
            present = [c for c in target_cols if c in src_cols]
            defaulted = [c for c in target_cols if c not in src_cols]

            select_sql = ", ".join(present)
            raw_rows = conn.execute(f"SELECT {select_sql} FROM {table} ORDER BY {pk_col} ASC").fetchall()

            normalized_rows: List[Tuple[Any, ...]] = []
            for row in raw_rows:
                row_map = dict(zip(present, tuple(row)))
                out_row = []
                for col in target_cols:
                    if col in row_map:
                        out_row.append(row_map[col])
                    elif col == "verification_status":
                        out_row.append("UNVERIFIED")
                    elif col == "source":
                        out_row.append("MANUAL")
                    else:
                        out_row.append(None)
                normalized_rows.append(tuple(out_row))

            table_reports[table] = {
                "exists": True,
                "rows": len(normalized_rows),
                "present_cols": present,
                "defaulted_cols": defaulted,
            }
            payloads[table] = normalized_rows

        orphan_events = 0
        if "incidents" in existing_tables and "incident_events" in existing_tables:
            orphan_events = conn.execute(
                """
                SELECT COUNT(*) FROM incident_events e
                LEFT JOIN incidents i ON e.incident_id = i.id
                WHERE i.id IS NULL
                """
            ).fetchone()[0]

        return {
            "sqlite_path": sqlite_path,
            "integrity": integrity,
            "tables": table_reports,
            "orphan_events": orphan_events,
            "total_rows": sum(r["rows"] for r in table_reports.values()),
            "payloads": payloads,
        }
    finally:
        conn.close()


def _reset_pg_sequences(cursor) -> Dict[str, int]:
    """Advance PostgreSQL identity sequences to MAX(id) so future inserts never collide."""
    seq_state: Dict[str, int] = {}
    for table, pk_col, _ in MIGRATION_TABLES:
        if pk_col != "id":
            continue
        cursor.execute(f"SELECT COALESCE(MAX(id), 0) FROM {table}")
        max_id = int(cursor.fetchone()[0])
        if max_id > 0:
            cursor.execute(
                "SELECT setval(pg_get_serial_sequence(%s, %s), %s, true)",
                (table, pk_col, max_id),
            )
            seq_state[table] = max_id
        else:
            cursor.execute(
                "SELECT setval(pg_get_serial_sequence(%s, %s), 1, false)",
                (table, pk_col),
            )
            seq_state[table] = 0
    return seq_state


def _verify_on_cursor(cursor, source_payloads: Dict[str, List[Tuple[Any, ...]]]) -> Dict[str, Any]:
    """Strictly verify row counts, PK uniqueness, FK integrity, incident_uids, and normalized cell contents."""
    table_checks: Dict[str, Any] = {}
    mismatches: List[str] = []

    for table, pk_col, target_cols in MIGRATION_TABLES:
        src_rows = source_payloads[table]
        col_sql = ", ".join(target_cols)
        cursor.execute(f"SELECT {col_sql} FROM {table} ORDER BY {pk_col} ASC")
        pg_rows = cursor.fetchall()

        count_ok = len(pg_rows) == len(src_rows)
        pk_idx = target_cols.index(pk_col)
        src_pks = [r[pk_idx] for r in src_rows]
        pg_pks = [r[pk_idx] for r in pg_rows]
        pks_ok = src_pks == pg_pks and len(pg_pks) == len(set(pg_pks))

        norm_src = [tuple(_normalize_value(c) for c in r) for r in src_rows]
        norm_pg = [tuple(_normalize_value(c) for c in r) for r in pg_rows]
        content_ok = norm_src == norm_pg

        if not (count_ok and pks_ok and content_ok):
            detail = f"{table}: count_ok={count_ok} (src={len(src_rows)}, pg={len(pg_rows)}), pks_ok={pks_ok}, content_ok={content_ok}"
            if count_ok and not content_ok:
                for idx, (sr, pr) in enumerate(zip(norm_src, norm_pg)):
                    if sr != pr:
                        diff_cols = [
                            (target_cols[ci], sr[ci], pr[ci])
                            for ci in range(len(target_cols))
                            if sr[ci] != pr[ci]
                        ]
                        detail += f" first_diff_row={idx} cols={diff_cols[:3]}"
                        break
            mismatches.append(detail)

        table_checks[table] = {
            "expected": len(src_rows),
            "actual": len(pg_rows),
            "count_match": count_ok,
            "pks_match": pks_ok,
            "content_match": content_ok,
        }

    # Check FK integrity
    cursor.execute(
        """
        SELECT COUNT(*) FROM incident_events e
        LEFT JOIN incidents i ON e.incident_id = i.id
        WHERE i.id IS NULL
        """
    )
    orphan_events = int(cursor.fetchone()[0])

    # Check incident_uid preservation
    inc_uid_idx = MIGRATION_TABLES[0][2].index("incident_uid")
    src_uids = [r[inc_uid_idx] for r in source_payloads["incidents"]]
    cursor.execute("SELECT incident_uid FROM incidents ORDER BY id ASC")
    pg_uids = [r[0] for r in cursor.fetchall()]
    uids_match = src_uids == pg_uids

    # Check sequence states match MAX(id)
    sequences: Dict[str, Dict[str, Any]] = {}
    seq_ok = True
    for table, pk_col, _ in MIGRATION_TABLES:
        if pk_col != "id":
            continue
        cursor.execute(f"SELECT COALESCE(MAX(id), 0) FROM {table}")
        max_id = int(cursor.fetchone()[0])
        cursor.execute("SELECT pg_get_serial_sequence(%s, %s)", (table, pk_col))
        seq_name = cursor.fetchone()[0]
        cursor.execute(f"SELECT last_value, is_called FROM {seq_name}")
        last_val, is_called = cursor.fetchone()
        ok = (max_id == 0 and not is_called) or (max_id > 0 and is_called and int(last_val) >= max_id)
        if not ok:
            seq_ok = False
        sequences[table] = {"max_id": max_id, "last_value": int(last_val), "is_called": bool(is_called), "ok": ok}

    all_ok = (not mismatches) and orphan_events == 0 and uids_match and seq_ok
    return {
        "tables": table_checks,
        "orphan_events": orphan_events,
        "incident_uids_match": uids_match,
        "sequences": sequences,
        "sequences_ok": seq_ok,
        "mismatches": mismatches,
        "all_match": all_ok,
    }


def apply_migration(sqlite_path: str, pg_url: str, skip_backup: bool = False) -> Dict[str, Any]:
    """Execute strict atomic SQLite -> PostgreSQL transfer (aborts if target not empty or any conflict/mismatch)."""
    if not HAS_PSYCOPG:
        raise RuntimeError("psycopg is required for PostgreSQL migration.")

    inspection = inspect_sqlite_source(sqlite_path)
    if inspection["integrity"] != "ok":
        raise RuntimeError(f"Source SQLite failed integrity_check: {inspection['integrity']}")
    if inspection["orphan_events"] > 0:
        raise RuntimeError(
            f"Aborting migration: found {inspection['orphan_events']} orphan incident_events rows."
        )

    backup_path = None
    if not skip_backup:
        backup_dir = os.path.join(os.path.dirname(sqlite_path), "backups")
        backup_path = create_sqlite_backup(sqlite_path, backup_dir)

    _init_postgres_schema(pg_url)

    # Atomic transaction: check target empty -> strict INSERT (no silent skip) -> reset sequences -> verify BEFORE commit
    inserted_counts: Dict[str, int] = {}
    with psycopg.connect(pg_url, connect_timeout=25) as conn:
        try:
            with conn.cursor() as cur:
                # 1. Abort immediately if ANY destination table is non-empty
                non_empty: Dict[str, int] = {}
                for table, _, _ in MIGRATION_TABLES:
                    cur.execute(f"SELECT COUNT(*) FROM {table}")
                    existing_cnt = int(cur.fetchone()[0])
                    if existing_cnt > 0:
                        non_empty[table] = existing_cnt
                if non_empty:
                    raise RuntimeError(
                        f"Aborting migration: destination PostgreSQL tables are not empty: {non_empty}"
                    )

                # 2. Strict INSERT preserving original PKs (zero silent conflict skipping)
                for table, _pk_col, target_cols in MIGRATION_TABLES:
                    rows = inspection["payloads"][table]
                    if not rows:
                        inserted_counts[table] = 0
                        continue
                    col_sql = ", ".join(target_cols)
                    placeholders = ", ".join("%s" for _ in target_cols)
                    cur.execute(f"SELECT 1")  # keep session warm
                    cur.executemany(f"INSERT INTO {table} ({col_sql}) VALUES ({placeholders})", rows)
                    inserted_counts[table] = len(rows)

                # 3. Reset identity sequences
                _reset_pg_sequences(cur)

                # 4. Verify EVERYTHING inside the transaction before committing
                pre_commit_verify = _verify_on_cursor(cur, inspection["payloads"])
                if not pre_commit_verify["all_match"]:
                    raise RuntimeError(
                        f"Pre-commit verification failed; rolling back transaction: {pre_commit_verify['mismatches']}"
                    )
            conn.commit()
        except Exception:
            conn.rollback()
            raise

    # 5. Re-verify persistence on a brand-new connection
    with psycopg.connect(pg_url, connect_timeout=25) as verify_conn:
        with verify_conn.cursor() as verify_cur:
            post_commit_verify = _verify_on_cursor(verify_cur, inspection["payloads"])

    if not post_commit_verify["all_match"]:
        raise RuntimeError(f"Post-commit reconnect verification failed: {post_commit_verify['mismatches']}")

    return {
        "backup_path": backup_path,
        "target": redact_db_url(pg_url),
        "processed_rows": inserted_counts,
        "verification": post_commit_verify,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Strict SQLite -> PostgreSQL migration tool for ResQ AI")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--dry-run", action="store_true", help="Validate source SQLite & migration plan (no writes)")
    group.add_argument("--schema-only", action="store_true", help="Create empty PostgreSQL tables & indexes only")
    group.add_argument("--apply", action="store_true", help="Transfer all SQLite records atomically to empty PostgreSQL")
    parser.add_argument("--sqlite-path", default=Config.DB_PATH, help="Path to source SQLite database")
    parser.add_argument("--skip-backup", action="store_true", help="Skip creating an extra backup before --apply")
    args = parser.parse_args(argv)

    mode = "apply" if args.apply else ("schema-only" if args.schema_only else "dry-run")

    if mode == "dry-run":
        report = inspect_sqlite_source(args.sqlite_path)
        print("=== RESQ AI MIGRATION DRY-RUN (NO DATA WRITTEN) ===")
        print(f"Source SQLite: {report['sqlite_path']}")
        print(f"Integrity: {report['integrity']} | Orphan Events: {report['orphan_events']} | Total Rows: {report['total_rows']}")
        for table, info in report["tables"].items():
            defaulted = f" (defaulted cols: {', '.join(info['defaulted_cols'])})" if info["defaulted_cols"] else ""
            print(f"  - {table:<18}: {info['rows']:>4} rows{defaulted}")
        return 0 if report["integrity"] == "ok" and report["orphan_events"] == 0 else 1

    pg_url = get_database_url()
    if not pg_url.startswith(("postgres://", "postgresql://")):
        print("ERROR: DATABASE_URL is not configured for PostgreSQL.", file=sys.stderr)
        return 1

    if mode == "schema-only":
        _init_postgres_schema(pg_url)
        with psycopg.connect(pg_url, connect_timeout=25) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema = current_schema() ORDER BY table_name"
                )
                tables = [r[0] for r in cur.fetchall()]
        print("Verified PostgreSQL tables (0 rows transferred):", tables)
        return 0

    result = apply_migration(args.sqlite_path, pg_url, skip_backup=args.skip_backup)
    v = result["verification"]
    print("=== RESQ AI MIGRATION APPLY & RECONNECT VERIFICATION COMPLETE ===")
    print(f"Target: {result['target']}")
    print(f"Backup: {result['backup_path']}")
    print(f"All Match: {v['all_match']} | Orphan Events: {v['orphan_events']} | UIDs Match: {v['incident_uids_match']} | Sequences OK: {v['sequences_ok']}")
    for table, stats in v["tables"].items():
        print(
            f"  - {table:<18}: expected={stats['expected']} actual={stats['actual']} "
            f"count={stats['count_match']} pks={stats['pks_match']} content={stats['content_match']}"
        )
    print("Sequences:", v["sequences"])
    return 0 if v["all_match"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
