import sqlite3
conn = sqlite3.connect('field_service.db')
conn.execute("""CREATE TABLE IF NOT EXISTS suburbs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    region_id INTEGER NOT NULL REFERENCES regions(id) ON DELETE CASCADE,
    name TEXT NOT NULL UNIQUE)""")
conn.execute("""CREATE TABLE IF NOT EXISTS region_dates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    region_id INTEGER NOT NULL REFERENCES regions(id) ON DELETE CASCADE,
    date TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'open',
    UNIQUE(region_id, date))""")
conn.commit()