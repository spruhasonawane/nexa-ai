"""
Run this ONCE to migrate your existing nexa.db:
    python migrate_db.py
"""
import sqlite3

DB_PATH = "nexa.db"
conn = sqlite3.connect(DB_PATH)
cur = conn.cursor()

for col, definition in [
    ("completed", "INTEGER DEFAULT 0"),
    ("reminder_time", "TEXT DEFAULT NULL")
]:
    try:
        cur.execute(f"ALTER TABLE tasks ADD COLUMN {col} {definition}")
        print(f"✅ Added column: {col}")
    except sqlite3.OperationalError:
        print(f"⚠️  Column already exists (skipped): {col}")

conn.commit()
conn.close()
print("\nDone! Your database is now up to date.")