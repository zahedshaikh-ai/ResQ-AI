"""
Incident Analytics Service
"""

import sqlite3

DB = "database/resq.db"


def get_incident_statistics():
    conn = sqlite3.connect(DB)
    cursor = conn.cursor()

    stats = {}

    # Total incidents
    cursor.execute("SELECT COUNT(*) FROM incidents")
    stats["total_incidents"] = cursor.fetchone()[0]

    # Active incidents
    cursor.execute(
        "SELECT COUNT(*) FROM incidents WHERE status='ACTIVE'"
    )
    stats["active_incidents"] = cursor.fetchone()[0]

    # Resolved incidents
    cursor.execute(
        "SELECT COUNT(*) FROM incidents WHERE status='RESOLVED'"
    )
    stats["resolved_incidents"] = cursor.fetchone()[0]

    # Closed incidents
    cursor.execute(
        "SELECT COUNT(*) FROM incidents WHERE status='CLOSED'"
    )
    stats["closed_incidents"] = cursor.fetchone()[0]

    # Archived incidents
    cursor.execute(
        "SELECT COUNT(*) FROM incident_archive"
    )
    stats["archived_incidents"] = cursor.fetchone()[0]

    # Severity distribution
    cursor.execute("""
        SELECT severity, COUNT(*)
        FROM incidents
        GROUP BY severity
    """)

    stats["severity_distribution"] = {
        row[0]: row[1]
        for row in cursor.fetchall()
    }

    # Status distribution
    cursor.execute("""
        SELECT status, COUNT(*)
        FROM incidents
        GROUP BY status
    """)

    stats["status_distribution"] = {
        row[0]: row[1]
        for row in cursor.fetchall()
    }

    # Total incident events
    cursor.execute("""
        SELECT COUNT(*)
        FROM incident_events
    """)

    total_events = cursor.fetchone()[0]
    stats["total_events"] = total_events

    # Average events per incident
    if stats["total_incidents"] > 0:
        stats["average_events_per_incident"] = round(
            total_events / stats["total_incidents"], 2
        )
    else:
        stats["average_events_per_incident"] = 0

    conn.close()

    return stats