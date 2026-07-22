import sqlite3

conn = sqlite3.connect("database/resq.db")
cursor = conn.cursor()

cursor.execute("SELECT * FROM incident_archive")

rows = cursor.fetchall()

print("=" * 60)
print("INCIDENT ARCHIVE")
print("=" * 60)

for row in rows:
    print(row)

conn.close()