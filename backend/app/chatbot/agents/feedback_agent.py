import sqlite3
from pathlib import Path

from app.chatbot.config import ATTENDANCE_DB


def _connect():
    path = Path(ATTENDANCE_DB)
    if not path.is_file():
        return None
    conn = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def run_feedback_agent(question: str, employee_ids=None, employee_names=None) -> dict:
    """Retrieve all stored monthly feedback records without inferring or rewriting them."""
    conn = _connect()
    if conn is None:
        return {
            "module": "feedback",
            "sql": "employee feedback lookup",
            "data": None,
            "error": "database_unavailable",
        }

    try:
        table_exists = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='employee_feedback_tasks'"
        ).fetchone()
        if not table_exists:
            return {
                "module": "feedback",
                "sql": "employee feedback lookup",
                "data": {"columns": ["emp_id", "employee_name", "month", "mentor_name", "feedback", "status", "due_date"], "rows": [], "row_count": 0, "truncated": False},
                "error": None,
            }

        params = []
        clauses = []
        for emp_id in employee_ids or []:
            clauses.append("LOWER(TRIM(CAST(f.emp_id AS TEXT))) = LOWER(TRIM(?))")
            params.append(str(emp_id).strip())

        detected_names = list(employee_names or [])
        if not detected_names:
            employee_rows = conn.execute(
                "SELECT DISTINCT TRIM(name) FROM employees WHERE name IS NOT NULL AND TRIM(name) <> ''"
            ).fetchall()
            lowered_question = str(question).casefold()
            detected_names = [
                str(row[0]).strip()
                for row in employee_rows
                if str(row[0]).strip() and str(row[0]).strip().casefold() in lowered_question
            ]

        for name in detected_names:
            clauses.append("LOWER(TRIM(e.name)) LIKE LOWER(?)")
            params.append(f"%{str(name).strip()}%")

        where = f"WHERE ({' OR '.join(clauses)})" if clauses else ""
        rows = conn.execute(
            f"""
            SELECT f.emp_id, e.name AS employee_name, f.month, f.mentor_name,
                   f.feedback, f.status, f.due_date
            FROM employee_feedback_tasks f
            JOIN employees e ON e.emp_id = f.emp_id
            {where}
            ORDER BY f.month DESC, e.name ASC, f.id DESC
            """,
            params,
        ).fetchall()

        columns = ["emp_id", "employee_name", "month", "mentor_name", "feedback", "status", "due_date"]
        data_rows = [[row[column] for column in columns] for row in rows]
        return {
            "module": "feedback",
            "sql": "employee feedback lookup",
            "data": {
                "columns": columns,
                "rows": data_rows,
                "row_count": len(data_rows),
                "truncated": False,
            },
            "error": None,
        }
    except sqlite3.Error:
        return {
            "module": "feedback",
            "sql": "employee feedback lookup",
            "data": None,
            "error": "database_unavailable",
        }
    finally:
        conn.close()
