import sqlite3
from pathlib import Path

MEETING_DB = Path(__file__).resolve().parent.parent / "meeting.db"

conn = sqlite3.connect(
    str(MEETING_DB),
    check_same_thread=False
)

cursor = conn.cursor()

try:
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS meetings(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            file_name TEXT,
            transcript TEXT,
            summary TEXT,
            tasks TEXT,
            created_at TEXT
        )
    """)
    
    meeting_columns = {
        row[1] for row in cursor.execute("PRAGMA table_info(meetings)").fetchall()
    }
    if "user_id" not in meeting_columns:
        cursor.execute("ALTER TABLE meetings ADD COLUMN user_id INTEGER")

    cursor.execute("""
CREATE TABLE IF NOT EXISTS tasks(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    meeting_id INTEGER,
    owner TEXT,
    task TEXT,
    deadline_text TEXT,
    deadline_date TEXT,
    priority TEXT,
    status TEXT DEFAULT 'Pending',
    created_at TEXT
)
""")  
    cursor.execute("""
CREATE TABLE IF NOT EXISTS users(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT,
    email TEXT UNIQUE,
    password TEXT
)
""")
    
    conn.commit()
except sqlite3.Error as e:
    print(f"Database error: {e}")
    conn.rollback()
finally:
    cursor.close()
    conn.close()


