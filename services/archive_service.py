"""
Archive Service

Moves closed incidents into the archive.
"""

import sqlite3

DB = "database/resq.db"


def archive_incident(incident_id):
    """
    Archive a closed incident.
    """

    conn = sqlite3.connect(DB)
    cursor = conn.cursor()

    # Fetch the incident
    cursor.execute("""
        SELECT
            id,
            type,
            severity,
            status,
            description
        FROM incidents
        WHERE id = ?
    """, (incident_id,))

    row = cursor.fetchone()

    if row is None:
        conn.close()
        return False

    # Save into archive
    cursor.execute("""
        INSERT INTO incident_archive (
            original_incident_id,
            incident_type,
            severity,
            status,
            description
        )
        VALUES (?, ?, ?, ?, ?)
    """, (
        row[0],
        row[1],
        row[2],
        row[3],
        row[4]
    ))

    conn.commit()

    print("=" * 60)
    print(f"📦 Incident #{incident_id} archived.")
    print("=" * 60)

    conn.close()

    return True