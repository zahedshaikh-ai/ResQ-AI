"""
Incident Search Service
"""

import sqlite3

DB = "database/resq.db"


def search_incidents(
    status=None,
    severity=None,
    incident_type=None,
    keyword=None
):
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    query = """
        SELECT *
        FROM incidents
        WHERE 1=1
    """

    params = []

    if status:
        query += " AND status = ?"
        params.append(status)

    if severity:
        query += " AND severity = ?"
        params.append(severity)

    if incident_type:
        query += " AND type = ?"
        params.append(incident_type)

    if keyword:
        query += " AND description LIKE ?"
        params.append(f"%{keyword}%")

    query += " ORDER BY timestamp DESC"

    cursor.execute(query, params)

    incidents = [
        dict(row)
        for row in cursor.fetchall()
    ]

    conn.close()

    return incidents