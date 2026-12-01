import sqlite3
from pathlib import Path

MEETING_DB = Path(__file__).resolve().parent.parent / "meeting.db"

conn = sqlite3.connect(str(MEETING_DB))

cursor = conn.cursor()

cursor.execute("""
ALTER TABLE meetings
ADD COLUMN user_id INTEGER
""")

conn.commit()
conn.close()

print("user_id added successfully")