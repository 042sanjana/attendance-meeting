import sqlite3
from pathlib import Path
import bcrypt

MEETING_DB = Path(__file__).resolve().parent.parent / "meeting.db"

conn = sqlite3.connect(str(MEETING_DB), check_same_thread=False)
conn.row_factory = sqlite3.Row
cursor = conn.cursor()

try:
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS meetings(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            file_name TEXT,
            summary TEXT,
            tasks TEXT,
            created_at TEXT
        )
    """)

    meeting_columns = {row[1] for row in cursor.execute("PRAGMA table_info(meetings)").fetchall()}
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

    user_columns = {row[1] for row in cursor.execute("PRAGMA table_info(users)").fetchall()}
    if "password_hash" not in user_columns:
        cursor.execute("ALTER TABLE users ADD COLUMN password_hash TEXT")

    for user_id, plaintext_password, password_hash in cursor.execute(
        "SELECT id, password, password_hash FROM users"
    ).fetchall():
        if password_hash:
            continue
        if plaintext_password:
            if plaintext_password.startswith(("$2a$", "$2b$", "$2y$")):
                cursor.execute(
                    "UPDATE users SET password_hash=?, password=NULL WHERE id=?",
                    (plaintext_password, user_id),
                )
            else:
                hashed = bcrypt.hashpw(plaintext_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
                cursor.execute(
                    "UPDATE users SET password_hash=?, password=NULL WHERE id=?",
                    (hashed, user_id),
                )

    conn.commit()
except sqlite3.Error as exc:
    conn.rollback()
    print(f"Database error: {exc}")
finally:
    cursor.close()
    conn.close()


