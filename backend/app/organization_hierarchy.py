import os
import sqlite3
from typing import Any, Dict, List
import io

import pandas as pd
from fastapi import APIRouter, File, HTTPException, UploadFile

DB_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DB_PATH = os.path.join(DB_DIR, "organization_hierarchy.db")

router = APIRouter(prefix="/api/org", tags=["organization-hierarchy"])

MALE_PROFILE = "https://cdn-icons-png.flaticon.com/512/3135/3135715.png"
FEMALE_PROFILE = "https://cdn-icons-png.flaticon.com/512/6997/6997662.png"


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def create_tables() -> None:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS employees (
            employee_number TEXT PRIMARY KEY,
            employee_name TEXT,
            designation TEXT,
            department TEXT,
            manager_id TEXT,
            date_of_joining TEXT,
            email_address TEXT,
            location TEXT,
            resource_country TEXT,
            resource_onsite_offshore TEXT,
            onsite_offshore_nearshore TEXT,
            client_location TEXT,
            emp_work_location TEXT,
            from_date TEXT,
            gender TEXT,
            profile TEXT
        )
        """
    )

    columns = {row[1] for row in cursor.execute("PRAGMA table_info(employees)").fetchall()}
    if "department" not in columns:
        cursor.execute("ALTER TABLE employees ADD COLUMN department TEXT")

    conn.commit()
    conn.close()


def normalize(value: Any) -> str | None:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except Exception:
        pass

    if isinstance(value, float):
        if value.is_integer():
            return str(int(value))

    text = str(value).strip()
    if text == "" or text.lower() in ("nan", "none"):
        return None
    if text.endswith(".0"):
        try:
            number = float(text)
            if number.is_integer():
                return str(int(number))
        except ValueError:
            pass
    return text


def profile_for_gender(gender: Any, profile: Any = None) -> str | None:
    """Use a supplied profile URL or the default avatar matching the gender."""
    custom_profile = normalize(profile)
    if custom_profile:
        return custom_profile

    normalized_gender = str(gender or "").strip().casefold()
    if normalized_gender == "female":
        return FEMALE_PROFILE
    if normalized_gender == "male":
        return MALE_PROFILE
    return None


HIERARCHY_COLUMNS = (
    "EMPLOYEE NUMBER", "EMPLOYEE NAME", "DESIGNATION", "DEPARTMENT", "MANAGER ID",
    "DATE OF JOINING", "EMAIL ADDRESS", "LOCATION", "RESOURCE COUNTRY",
    "RESOURCE ONSITE OFFSHORE", "ONSITE OFFSHORE NEARSHORE", "CLIENT LOCATION",
    "EMP_WORK_LOCATION", "FROM_DATE", "GENDER", "PROFILE",
)

HIERARCHY_REQUIRED_COLUMNS = tuple(
    column for column in HIERARCHY_COLUMNS
    if column not in ("DEPARTMENT", "PROFILE")
)


def validate_hierarchy_sheet(file_bytes: bytes, expected_ids: set[str] | None = None) -> dict:
    """Read and validate the named Hierarchy sheet without changing hierarchy.db."""
    try:
        excel = pd.ExcelFile(io.BytesIO(file_bytes), engine="openpyxl")
    except Exception as exc:
        raise ValueError(f"Could not read Excel file: {exc}") from exc

    if "Hierarchy" not in excel.sheet_names:
        return {"present": False, "records": [], "row_count": 0, "errors": []}

    try:
        df = pd.read_excel(excel, sheet_name="Hierarchy", dtype=str)
    except Exception as exc:
        raise ValueError(f"Could not read the Hierarchy sheet: {exc}") from exc

    df.columns = [str(column).strip() for column in df.columns]
    missing = [column for column in HIERARCHY_REQUIRED_COLUMNS if column not in df.columns]
    if missing:
        raise ValueError("Missing required hierarchy columns: " + ", ".join(missing))

    df = df.dropna(how="all")
    records = []
    errors = []
    ids = set()

    for excel_row, (_, row) in enumerate(df.iterrows(), start=2):
        record = {
            column: (None if pd.isna(row[column]) else str(row[column]).strip())
            for column in HIERARCHY_COLUMNS
            if column in df.columns
        }
        emp_id = normalize(record["EMPLOYEE NUMBER"])
        name = (record["EMPLOYEE NAME"] or "").strip()
        manager_id = normalize(record["MANAGER ID"])

        if not emp_id:
            errors.append({"row": excel_row, "reason": "Missing EMPLOYEE NUMBER", "data": None})
            continue
        if emp_id in ids:
            errors.append({"row": excel_row, "reason": f"Duplicate EMPLOYEE NUMBER: {emp_id}", "data": None})
            continue
        if not name:
            errors.append({"row": excel_row, "reason": f"Missing EMPLOYEE NAME for {emp_id}", "data": None})
        if emp_id == manager_id:
            errors.append({"row": excel_row, "reason": f"Employee {emp_id} cannot manage itself", "data": None})

        ids.add(emp_id)
        record["EMPLOYEE NUMBER"] = emp_id
        record["MANAGER ID"] = manager_id
        records.append(record)

    if expected_ids is not None:
        hierarchy_ids = set(normalize(record["EMPLOYEE NUMBER"]) for record in records)
        missing_ids = sorted(expected_ids - hierarchy_ids)
        extra_ids = sorted(hierarchy_ids - expected_ids)
        if missing_ids:
            errors.append({"row": 0, "reason": "Hierarchy is missing Attendance IDs: " + ", ".join(missing_ids), "data": None})
        if extra_ids:
            errors.append({"row": 0, "reason": "Hierarchy has IDs not found in Attendance: " + ", ".join(extra_ids), "data": None})

    for record in records:
        emp_id = record["EMPLOYEE NUMBER"]
        manager_id = record["MANAGER ID"]
        if manager_id and manager_id not in ids:
            errors.append({"row": 0, "reason": f"MANAGER ID {manager_id} for employee {emp_id} does not exist", "data": None})

    roots = [record for record in records if not record["MANAGER ID"]]
    if len(roots) != 1:
        errors.append({"row": 0, "reason": f"Hierarchy must contain exactly one top-level employee; found {len(roots)}", "data": None})

    visiting = set()
    visited = set()

    def has_cycle(emp_id: str) -> bool:
        if emp_id in visiting:
            return True
        if emp_id in visited:
            return False
        visiting.add(emp_id)
        record = next((item for item in records if item["EMPLOYEE NUMBER"] == emp_id), None)
        if record:
            manager_id = record["MANAGER ID"]
            if manager_id and has_cycle(manager_id):
                visiting.remove(emp_id)
                return True
        visiting.remove(emp_id)
        visited.add(emp_id)
        return False

    cyclic = [record["EMPLOYEE NUMBER"] for record in records if has_cycle(record["EMPLOYEE NUMBER"])]
    for emp_id in cyclic:
        errors.append({"row": 0, "reason": f"Cycle detected at employee {emp_id}", "data": None})

    return {"present": True, "records": records, "row_count": len(records), "errors": errors}


def replace_hierarchy_records(records: list[dict]) -> int:
    """Replace hierarchy.db atomically after validation has succeeded."""
    create_tables()
    conn = get_connection()
    try:
        conn.execute("BEGIN")
        conn.execute("DELETE FROM employees")
        for record in records:
            employee_number = normalize(record.get("EMPLOYEE NUMBER") or record.get("employee_number"))
            gender = record.get("GENDER") or record.get("gender")
            profile = profile_for_gender(
                gender,
                record.get("PROFILE") or record.get("profile"),
            )
            conn.execute(
                """INSERT INTO employees (
                    employee_number, employee_name, designation, department, manager_id,
                    date_of_joining, email_address, location, resource_country,
                    resource_onsite_offshore, onsite_offshore_nearshore, client_location,
                    emp_work_location, from_date, gender, profile
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    employee_number,
                    record.get("EMPLOYEE NAME") or record.get("employee_name"),
                    record.get("DESIGNATION") or record.get("designation"),
                    record.get("DEPARTMENT") or record.get("department"),
                    normalize(record.get("MANAGER ID") or record.get("manager_id")),
                    record.get("DATE OF JOINING") or record.get("date_of_joining"),
                    record.get("EMAIL ADDRESS") or record.get("email_address"),
                    record.get("LOCATION") or record.get("location"),
                    record.get("RESOURCE COUNTRY") or record.get("resource_country"),
                    record.get("RESOURCE ONSITE OFFSHORE") or record.get("resource_onsite_offshore"),
                    record.get("ONSITE OFFSHORE NEARSHORE") or record.get("onsite_offshore_nearshore"),
                    record.get("CLIENT LOCATION") or record.get("client_location"),
                    record.get("EMP_WORK_LOCATION") or record.get("emp_work_location"),
                    record.get("FROM_DATE") or record.get("from_date"),
                    record.get("GENDER") or record.get("gender"),
                    profile,
                ),
            )
        conn.commit()
        return len(records)
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def clear_database() -> int:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM employees")
    deleted = cursor.rowcount
    conn.commit()
    conn.close()
    return deleted


def insert_employee(employee: Dict[str, Any]) -> None:
    employee_number = normalize(employee.get("employee_number") or employee.get("EMPLOYEE NUMBER"))
    manager_id = normalize(employee.get("manager_id") or employee.get("MANAGER ID"))
    gender = employee.get("gender") or employee.get("GENDER")
    profile = profile_for_gender(
        gender,
        employee.get("profile") or employee.get("PROFILE"),
    )

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        INSERT OR REPLACE INTO employees (
            employee_number,
            employee_name,
            designation,
            department,
            manager_id,
            date_of_joining,
            email_address,
            location,
            resource_country,
            resource_onsite_offshore,
            onsite_offshore_nearshore,
            client_location,
            emp_work_location,
            from_date,
            gender,
            profile
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            employee_number,
            employee.get("employee_name") or employee.get("EMPLOYEE NAME"),
            employee.get("designation") or employee.get("DESIGNATION"),
            employee.get("department") or employee.get("DEPARTMENT"),
            manager_id,
            employee.get("date_of_joining") or employee.get("DATE OF JOINING"),
            employee.get("email_address") or employee.get("EMAIL ADDRESS"),
            employee.get("location") or employee.get("LOCATION"),
            employee.get("resource_country") or employee.get("RESOURCE COUNTRY"),
            employee.get("resource_onsite_offshore") or employee.get("RESOURCE ONSITE OFFSHORE"),
            employee.get("onsite_offshore_nearshore") or employee.get("ONSITE OFFSHORE NEARSHORE"),
            employee.get("client_location") or employee.get("CLIENT LOCATION"),
            employee.get("emp_work_location") or employee.get("EMP_WORK_LOCATION"),
            employee.get("from_date") or employee.get("FROM_DATE"),
            employee.get("gender") or employee.get("GENDER"),
            profile,
        ),
    )
    conn.commit()
    conn.close()


def get_all_employees() -> List[sqlite3.Row]:
    conn = get_connection()
    rows = conn.execute("SELECT * FROM employees ORDER BY employee_name").fetchall()
    conn.close()
    return rows


def build_hierarchy(data: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    nodes: Dict[str, Dict[str, Any]] = {}
    roots: List[Dict[str, Any]] = []

    for row in data:
        employee = dict(row)
        emp_id = normalize(employee.get("employee_number") or employee.get("EMPLOYEE NUMBER"))
        manager_id = normalize(employee.get("manager_id") or employee.get("MANAGER ID"))
        gender = employee.get("gender") or employee.get("GENDER")
        profile = profile_for_gender(
            gender,
            employee.get("profile") or employee.get("PROFILE"),
        )

        frontend_employee = {
            "EMPLOYEE NUMBER": emp_id,
            "EMPLOYEE NAME": employee.get("employee_name") or employee.get("EMPLOYEE NAME"),
            "DESIGNATION": employee.get("designation") or employee.get("DESIGNATION"),
            "DEPARTMENT": employee.get("department") or employee.get("DEPARTMENT"),
            "MANAGER ID": manager_id,
            "DATE OF JOINING": employee.get("date_of_joining") or employee.get("DATE OF JOINING"),
            "EMAIL ADDRESS": employee.get("email_address") or employee.get("EMAIL ADDRESS"),
            "LOCATION": employee.get("location") or employee.get("LOCATION"),
            "RESOURCE COUNTRY": employee.get("resource_country") or employee.get("RESOURCE COUNTRY"),
            "RESOURCE ONSITE OFFSHORE": employee.get("resource_onsite_offshore") or employee.get("RESOURCE ONSITE OFFSHORE"),
            "ONSITE OFFSHORE NEARSHORE": employee.get("onsite_offshore_nearshore") or employee.get("ONSITE OFFSHORE NEARSHORE"),
            "CLIENT LOCATION": employee.get("client_location") or employee.get("CLIENT LOCATION"),
            "EMP_WORK_LOCATION": employee.get("emp_work_location") or employee.get("EMP_WORK_LOCATION"),
            "FROM_DATE": employee.get("from_date") or employee.get("FROM_DATE"),
            "GENDER": employee.get("gender") or employee.get("GENDER"),
            "PROFILE": profile,
        }

        nodes[emp_id] = {
            "id": emp_id,
            "name": frontend_employee["EMPLOYEE NAME"],
            "designation": frontend_employee["DESIGNATION"],
            "employee": frontend_employee,
            "children": [],
        }

    for row in data:
        employee = dict(row)
        emp_id = normalize(employee.get("employee_number") or employee.get("EMPLOYEE NUMBER"))
        manager_id = normalize(employee.get("manager_id") or employee.get("MANAGER ID"))

        if manager_id is None:
            roots.append(nodes[emp_id])
        elif manager_id in nodes:
            nodes[manager_id]["children"].append(nodes[emp_id])
        else:
            roots.append(nodes[emp_id])

    return roots


def get_hierarchy() -> List[Dict[str, Any]]:
    employees = [dict(emp) for emp in get_all_employees()]
    return build_hierarchy(employees)


def search_employee(search_text: str) -> List[Dict[str, Any]]:
    hierarchy = get_hierarchy()
    results: List[Dict[str, Any]] = []
    stack = hierarchy.copy()
    search = str(search_text).strip().lower()

    while stack:
        node = stack.pop()
        employee = node["employee"]
        emp_name = str(employee.get("EMPLOYEE NAME", "")).lower()
        emp_number = str(employee.get("EMPLOYEE NUMBER", "")).lower()

        if search in emp_name or search in emp_number:
            results.append(employee)

        stack.extend(node["children"])

    return results


def add_employee(employee: Dict[str, Any]) -> List[Dict[str, Any]]:
    normalized = dict(employee)
    normalized["EMPLOYEE NUMBER"] = employee.get("EMPLOYEE NUMBER") or employee.get("employee_number")
    normalized["EMPLOYEE NAME"] = employee.get("EMPLOYEE NAME") or employee.get("employee_name")
    normalized["DESIGNATION"] = employee.get("DESIGNATION") or employee.get("designation")
    normalized["DEPARTMENT"] = employee.get("DEPARTMENT") or employee.get("department")
    normalized["MANAGER ID"] = employee.get("MANAGER ID") or employee.get("manager_id")
    normalized["GENDER"] = employee.get("GENDER") or employee.get("gender")
    insert_employee(normalized)
    return get_hierarchy()


def update_employee(employee_number: str, employee: Dict[str, Any]) -> List[Dict[str, Any]]:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
        UPDATE employees SET
            employee_name = ?,
            designation = ?,
            department = ?,
            manager_id = ?,
            date_of_joining = ?,
            email_address = ?,
            location = ?,
            resource_country = ?,
            resource_onsite_offshore = ?,
            onsite_offshore_nearshore = ?,
            client_location = ?,
            emp_work_location = ?,
            from_date = ?,
            gender = ?,
            profile = ?
        WHERE employee_number = ?
        """,
        (
            employee.get("EMPLOYEE NAME") or employee.get("employee_name"),
            employee.get("DESIGNATION") or employee.get("designation"),
            employee.get("DEPARTMENT") or employee.get("department"),
            normalize(employee.get("MANAGER ID") or employee.get("manager_id")),
            employee.get("DATE OF JOINING") or employee.get("date_of_joining"),
            employee.get("EMAIL ADDRESS") or employee.get("email_address"),
            employee.get("LOCATION") or employee.get("location"),
            employee.get("RESOURCE COUNTRY") or employee.get("resource_country"),
            employee.get("RESOURCE ONSITE OFFSHORE") or employee.get("resource_onsite_offshore"),
            employee.get("ONSITE OFFSHORE NEARSHORE") or employee.get("onsite_offshore_nearshore"),
            employee.get("CLIENT LOCATION") or employee.get("client_location"),
            employee.get("EMP_WORK_LOCATION") or employee.get("emp_work_location"),
            employee.get("FROM_DATE") or employee.get("from_date"),
            employee.get("GENDER") or employee.get("gender"),
            profile_for_gender(
                employee.get("GENDER") or employee.get("gender"),
                employee.get("PROFILE") or employee.get("profile"),
            ),
            employee_number,
        ),
    )
    conn.commit()
    conn.close()
    return get_hierarchy()


def delete_employee(employee_number: str) -> Dict[str, Any]:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM employees WHERE employee_number = ?", (employee_number,))
    conn.commit()
    conn.close()
    return {"status": "success", "deleted_employee_number": employee_number}


@router.post("/upload")
@router.post("/upload-org")
async def upload_org(file: UploadFile = File(...)):
    if not file.filename or not file.filename.lower().endswith((".xlsx", ".xls")):
        raise HTTPException(status_code=400, detail="Only .xlsx or .xls files are allowed.")

    file_content = await file.read()
    if not file_content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    try:
        result = validate_hierarchy_sheet(file_content)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    if not result["present"]:
        raise HTTPException(status_code=422, detail="Hierarchy sheet named 'Hierarchy' was not found.")
    if result["errors"]:
        reasons = "; ".join(error["reason"] for error in result["errors"])
        raise HTTPException(status_code=422, detail="Hierarchy validation failed: " + reasons)

    try:
        replace_hierarchy_records(result["records"])
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Could not replace hierarchy: {exc}") from exc

    try:
        from app.chatbot.tools.schema_discovery import invalidate_cache
        invalidate_cache()
    except Exception:
        pass

    return {"hierarchy": get_hierarchy(), "hierarchy_row_count": result["row_count"]}


@router.get("/hierarchy")
def hierarchy():
    return get_hierarchy()


@router.get("/employees/search/{search_text}")
def search(search_text: str):
    return search_employee(search_text)


@router.post("/employees")
def create_employee(employee: Dict[str, Any]):
    return add_employee(employee)


@router.put("/employees/{employee_number}")
def edit_employee(employee_number: str, employee: Dict[str, Any]):
    return update_employee(employee_number, employee)


@router.delete("/employees/{employee_number}")
def remove_employee(employee_number: str):
    return delete_employee(employee_number)


@router.get("/employees/{employee_number}")
def get_employee(employee_number: str):
    hierarchy = get_hierarchy()
    stack = hierarchy.copy()

    while stack:
        node = stack.pop()
        if str(node["employee"].get("EMPLOYEE NUMBER")) == str(employee_number):
            return node["employee"]
        stack.extend(node["children"])

    raise HTTPException(status_code=404, detail="Employee Not Found")


@router.get("/employees")
def get_all():
    hierarchy = get_hierarchy()
    employees: List[Dict[str, Any]] = []
    stack = hierarchy.copy()

    while stack:
        node = stack.pop()
        employees.append(node["employee"])
        stack.extend(node["children"])

    return employees


def get_employee_hierarchy_details(employee_number: str) -> Dict[str, Any]:
    """Return hierarchy fields used by the attendance PDF report."""
    create_tables()
    conn = get_connection()
    try:
        employee = conn.execute(
            """SELECT employee_number, employee_name, department, manager_id,
                      email_address, location
               FROM employees WHERE employee_number = ?""",
            (normalize(employee_number),),
        ).fetchone()

        if not employee:
            return {
                "employee_name": None,
                "department": None,
                "email_address": None,
                "location": None,
                "manager_id": None,
                "manager_name": None,
            }

        manager = None
        if employee["manager_id"]:
            manager = conn.execute(
                "SELECT employee_name FROM employees WHERE employee_number = ?",
                (normalize(employee["manager_id"]),),
            ).fetchone()

        return {
            "employee_name": employee["employee_name"],
            "department": employee["department"],
            "email_address": employee["email_address"],
            "location": employee["location"],
            "manager_id": employee["manager_id"],
            "manager_name": manager["employee_name"] if manager else employee["manager_id"],
        }
    finally:
        conn.close()


create_tables()
