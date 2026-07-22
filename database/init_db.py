import sqlite3

conn = sqlite3.connect("database/resq.db")

cursor = conn.cursor()

cursor.execute("""
CREATE TABLE IF NOT EXISTS incidents (

    id INTEGER PRIMARY KEY AUTOINCREMENT,

    type TEXT,

    severity TEXT,

    description TEXT,

    latitude REAL,

    longitude REAL,

    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP

)
""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS incident_events (

    id INTEGER PRIMARY KEY AUTOINCREMENT,

    incident_id INTEGER NOT NULL,

    event_type TEXT NOT NULL,

    description TEXT NOT NULL,

    severity TEXT,

    created_by TEXT DEFAULT 'AI',

    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (incident_id) REFERENCES incidents(id)
)
""")

conn.commit()
conn.close()

print("Database Created Successfully!")