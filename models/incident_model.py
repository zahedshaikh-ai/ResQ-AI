from typing import Any, Dict, List, Optional, Tuple

from database.init_db import get_db_connection, get_table_columns, insert_returning_id


def get_connection():
    return get_db_connection(row_factory=False)


def _get_incident_columns(conn) -> set:
    return set(get_table_columns(conn, "incidents"))


def save_incident(data: Dict[str, Any]) -> int:
    with get_connection() as conn:
        cols = _get_incident_columns(conn)
        cursor = conn.cursor()

        fields = ["type", "severity", "description", "latitude", "longitude", "status"]
        values: List[Any] = [
            data.get("type", "UNKNOWN"),
            data.get("severity", "LOW"),
            data.get("description", ""),
            data.get("latitude"),
            data.get("longitude"),
            data.get("status", "ACTIVE"),
        ]

        for opt in ("incident_uid", "location_description", "verification_status", "source"):
            if opt in cols and opt in data:
                fields.append(opt)
                values.append(data[opt])

        placeholders = ", ".join("?" for _ in fields)
        col_sql = ", ".join(fields)
        new_id = insert_returning_id(
            cursor,
            conn,
            f"INSERT INTO incidents ({col_sql}) VALUES ({placeholders})",
            tuple(values),
        )
        conn.commit()
        return new_id


def find_recent_duplicate(
    inc_type: str,
    description: str,
    latitude: Optional[float],
    longitude: Optional[float],
    window_seconds: int = 60,
) -> Optional[int]:
    """Detect identical recent submissions to avoid accidental duplicate reports."""
    secs = int(window_seconds)
    with get_connection() as conn:
        cursor = conn.cursor()
        is_pg = getattr(conn, "backend", "sqlite") == "postgresql"
        time_clause = (
            "AND timestamp >= CURRENT_TIMESTAMP - (? * INTERVAL '1 second')"
            if is_pg
            else "AND timestamp >= datetime('now', ?)"
        )
        time_param: Any = secs if is_pg else f"-{secs} seconds"

        if latitude is not None and longitude is not None:
            coord_clause = (
                "AND ROUND(CAST(latitude AS NUMERIC), 4) = ROUND(CAST(? AS NUMERIC), 4) "
                "AND ROUND(CAST(longitude AS NUMERIC), 4) = ROUND(CAST(? AS NUMERIC), 4)"
                if is_pg
                else "AND ROUND(latitude, 4) = ROUND(?, 4) AND ROUND(longitude, 4) = ROUND(?, 4)"
            )
            cursor.execute(
                f"""
                SELECT id FROM incidents
                WHERE UPPER(type) = UPPER(?)
                  AND LOWER(TRIM(description)) = LOWER(TRIM(?))
                  {coord_clause}
                  {time_clause}
                ORDER BY id DESC
                LIMIT 1
                """,
                (inc_type, description, latitude, longitude, time_param),
            )
        else:
            cursor.execute(
                f"""
                SELECT id FROM incidents
                WHERE UPPER(type) = UPPER(?)
                  AND LOWER(TRIM(description)) = LOWER(TRIM(?))
                  AND latitude IS NULL
                  AND longitude IS NULL
                  {time_clause}
                ORDER BY id DESC
                LIMIT 1
                """,
                (inc_type, description, time_param),
            )
        row = cursor.fetchone()
        return row[0] if row else None


def get_incidents() -> List[Tuple]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM incidents ORDER BY id DESC")
        return cursor.fetchall()


def get_incident_column_names() -> List[str]:
    with get_connection() as conn:
        return get_table_columns(conn, "incidents")


def get_incident_by_id(incident_id: int) -> Optional[Tuple]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM incidents WHERE id = ?", (incident_id,))
        return cursor.fetchone()


def get_latest_incident() -> Optional[Tuple]:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT *
            FROM incidents
            ORDER BY id DESC
            LIMIT 1
        """)
        return cursor.fetchone()


def update_incident(incident_id: int, data: Dict[str, Any]) -> None:
    with get_connection() as conn:
        cols = _get_incident_columns(conn)
        cursor = conn.cursor()
        assignments = [
            "type = ?",
            "severity = ?",
            "description = ?",
            "latitude = ?",
            "longitude = ?",
        ]
        params: List[Any] = [
            data["type"],
            data["severity"],
            data["description"],
            data["latitude"],
            data["longitude"],
        ]
        if "location_description" in cols and "location_description" in data:
            assignments.append("location_description = ?")
            params.append(data["location_description"])
        if "verification_status" in cols and "verification_status" in data:
            assignments.append("verification_status = ?")
            params.append(data["verification_status"])

        params.append(incident_id)
        cursor.execute(f"UPDATE incidents SET {', '.join(assignments)} WHERE id = ?", tuple(params))
        conn.commit()


def update_incident_status(incident_id: int, status: str) -> None:
    with get_connection() as conn:
        cols = _get_incident_columns(conn)
        cursor = conn.cursor()
        if status == "VERIFIED" and "verification_status" in cols:
            cursor.execute(
                "UPDATE incidents SET status = ?, verification_status = 'VERIFIED' WHERE id = ?",
                (status, incident_id),
            )
        elif status == "REJECTED" and "verification_status" in cols:
            cursor.execute(
                "UPDATE incidents SET status = ?, verification_status = 'REJECTED' WHERE id = ?",
                (status, incident_id),
            )
        else:
            cursor.execute("UPDATE incidents SET status = ? WHERE id = ?", (status, incident_id))
        conn.commit()


def delete_incident(incident_id: int) -> bool:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM incidents WHERE id = ?", (incident_id,))
        conn.commit()
        return cursor.rowcount > 0
