"""
Event Model

Handles database operations for incident events.
"""

import sqlite3

DB_PATH = "database/resq.db"


def save_event(data):
    """
    Save an event for an incident.
    """

    conn = sqlite3.connect(DB_PATH)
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

    print(f"✅ Event saved for Incident #{data['incident_id']}")

    conn.close()


def fetch_events(incident_id):
    """
    Return all events for an incident.
    """

    conn = sqlite3.connect(DB_PATH)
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

    rows = cursor.fetchall()

    conn.close()

    return rows