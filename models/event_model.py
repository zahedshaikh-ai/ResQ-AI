"""
Event Model

Handles database operations for incident events.
"""

from database.init_db import get_db_connection


def save_event(data):
    """
    Save an event for an incident.
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()

        cursor.execute("""
            INSERT INTO incident_events (
                incident_id,
                event_type,
                description,
                severity,
                created_by
            )
            VALUES (?, ?, ?, ?, ?)
        """, (
            data["incident_id"],
            data["event_type"],
            data["description"],
            data.get("severity"),
            data.get("created_by", "AI")
        ))

        conn.commit()


def fetch_events(incident_id):
    """
    Return all events for an incident.
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()

        cursor.execute("""
            SELECT
                id,
                incident_id,
                event_type,
                description,
                severity,
                created_by,
                timestamp
            FROM incident_events
            WHERE incident_id = ?
            ORDER BY timestamp ASC
        """, (incident_id,))

        return cursor.fetchall()
