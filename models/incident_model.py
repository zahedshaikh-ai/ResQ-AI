import sqlite3

DB = "database/resq.db"


def save_incident(data):

    conn = sqlite3.connect(DB)

    cursor = conn.cursor()

    cursor.execute("""

        INSERT INTO incidents
        (type,severity,description,latitude,longitude)

        VALUES(?,?,?,?,?)

    """, (

        data["type"],
        data["severity"],
        data["description"],
        data["latitude"],
        data["longitude"]

    ))

    conn.commit()
    
    incident_id = cursor.lastrowid
    
    print("✅ Incident saved successfully.")
    print("Database:", DB)
    print("Rows affected:", cursor.rowcount)
    
    conn.close()
    
    return incident_id

def get_incidents():

    conn = sqlite3.connect(DB)

    cursor = conn.cursor()

    cursor.execute("SELECT * FROM incidents")

    rows = cursor.fetchall()

    print("\n" + "=" * 60)
    print("DATABASE CONTENT")
    print("=" * 60)

    for row in rows:
        print(row)

    print("=" * 60 + "\n")

    conn.close()

    return rows

def get_latest_incident():
    """
    Return the most recently created incident.
    """

    conn = sqlite3.connect(DB)

    cursor = conn.cursor()

    cursor.execute("""
        SELECT *
        FROM incidents
        ORDER BY id DESC
        LIMIT 1
    """)

    row = cursor.fetchone()

    conn.close()

    return row

def update_incident(incident_id, data):
    """
    Update an existing incident.
    """

    conn = sqlite3.connect(DB)

    cursor = conn.cursor()

    cursor.execute("""
        UPDATE incidents
        SET
            type = ?,
            severity = ?,
            description = ?,
            latitude = ?,
            longitude = ?
        WHERE id = ?
    """, (
        data["type"],
        data["severity"],
        data["description"],
        data["latitude"],
        data["longitude"],
        incident_id
    ))

    conn.commit()

    print(f"✅ Incident #{incident_id} updated.")

    conn.close()

def update_incident_status(incident_id, status):
    """
    Update only the status of an incident.
    """

    conn = sqlite3.connect(DB)

    cursor = conn.cursor()

    cursor.execute("""
        UPDATE incidents
        SET status = ?
        WHERE id = ?
    """, (
        status,
        incident_id
    ))

    conn.commit()

    print(f"✅ Incident #{incident_id} status changed to {status}")

    conn.close()