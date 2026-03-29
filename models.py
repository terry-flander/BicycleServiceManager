"""
Database layer using Python's built-in sqlite3 module.
No external dependencies required beyond Flask.
"""
import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(__file__), 'field_service.db')


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    with get_db() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS regions (
                id        INTEGER PRIMARY KEY AUTOINCREMENT,
                name      TEXT NOT NULL UNIQUE,
                visit_day TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS suburbs (
                id        INTEGER PRIMARY KEY AUTOINCREMENT,
                region_id INTEGER NOT NULL REFERENCES regions(id) ON DELETE CASCADE,
                name      TEXT NOT NULL UNIQUE
            );

            CREATE TABLE IF NOT EXISTS region_dates (
                id        INTEGER PRIMARY KEY AUTOINCREMENT,
                region_id INTEGER NOT NULL REFERENCES regions(id) ON DELETE CASCADE,
                date      TEXT NOT NULL,
                status    TEXT NOT NULL DEFAULT 'open',
                UNIQUE(region_id, date)
            );

            CREATE TABLE IF NOT EXISTS parts (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                name        TEXT NOT NULL,
                part_number TEXT UNIQUE,
                unit_cost   REAL NOT NULL DEFAULT 0.0,
                unit        TEXT DEFAULT 'each',
                active      INTEGER DEFAULT 1
            );

            CREATE TABLE IF NOT EXISTS customers (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                email      TEXT NOT NULL UNIQUE,
                name       TEXT NOT NULL,
                phone      TEXT,
                suburb     TEXT,
                address    TEXT,
                created_at TEXT DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS jobs (
                id             INTEGER PRIMARY KEY AUTOINCREMENT,
                reference      TEXT NOT NULL UNIQUE,
                customer_id    INTEGER REFERENCES customers(id),
                customer_name  TEXT NOT NULL,
                customer_email TEXT,
                customer_phone TEXT,
                address        TEXT,
                description    TEXT,
                region_id      INTEGER NOT NULL REFERENCES regions(id),
                suburb         TEXT,
                job_type       TEXT NOT NULL DEFAULT 'booking',
                tax_inclusive  INTEGER NOT NULL DEFAULT 1,
                scheduled_date TEXT,
                scheduled_time TEXT,
                status         TEXT DEFAULT 'pending',
                created_at     TEXT DEFAULT (datetime('now')),
                notes          TEXT
            );

            CREATE TABLE IF NOT EXISTS job_parts (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id      INTEGER NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
                part_id     INTEGER REFERENCES parts(id),
                description TEXT NOT NULL,
                part_number TEXT,
                quantity    REAL NOT NULL DEFAULT 1,
                unit_cost   REAL NOT NULL DEFAULT 0.0
            );
        """)

        # Migration: populate customers from existing jobs if customers table is empty
        # but jobs table already has data (upgrading from previous schema version)
        cust_count = conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
        job_count  = conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
        if cust_count == 0 and job_count > 0:
            conn.execute("""
                INSERT OR IGNORE INTO customers (email, name, phone, suburb)
                SELECT DISTINCT
                    COALESCE(NULLIF(customer_email,''), 'unknown_' || id || '@migrated.local'),
                    customer_name,
                    customer_phone,
                    suburb
                FROM jobs
                WHERE customer_name IS NOT NULL
            """)
            conn.execute("""
                UPDATE jobs SET customer_id = (
                    SELECT c.id FROM customers c
                    WHERE c.email = jobs.customer_email
                       OR c.name  = jobs.customer_name
                    LIMIT 1
                )
                WHERE customer_id IS NULL
            """)
            conn.commit()
