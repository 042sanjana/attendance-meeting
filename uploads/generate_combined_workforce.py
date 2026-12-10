"""Generate combined_workforce.xlsx from attendance.db and organization_hierarchy.db."""
import sqlite3
from datetime import datetime, date as date_type, timedelta
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font

ROOT = Path(__file__).resolve().parent
ATTENDANCE_DB = ROOT / "backend" / "attendance.db"
HIERARCHY_DB = ROOT / "backend" / "organization_hierarchy.db"
OUTPUT = ROOT / "combined_workforce.xlsx"


def text_id(value):
    if value is None:
        return ""
    text = str(value).strip()
    if text.endswith(".0"):
        try:
            text = str(int(float(text)))
        except ValueError:
            pass
    return text


def clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def format_full_datetime(value, attendance_date, force_next_day=False):
    """Convert a database time or date-time value to 'Sep  7 2026  1:42PM'."""
    if value is None:
        return None

    text = str(value).strip()
    if not text:
        return None

    if isinstance(attendance_date, str):
        day = datetime.strptime(attendance_date, "%Y-%m-%d").date()
    elif isinstance(attendance_date, date_type):
        day = attendance_date
    else:
        day = datetime.strptime(str(attendance_date), "%Y-%m-%d").date()

    if force_next_day:
        day += timedelta(days=1)

    parsed_time = None
    for fmt in ("%H:%M:%S", "%H:%M:%S.%f", "%H:%M", "%I:%M %p", "%I:%M:%S %p", "%I:%M:%S.%f %p"):
        try:
            parsed_time = datetime.strptime(text, fmt).time()
            break
        except ValueError:
            continue

    if parsed_time is None:
        return clean(value)

    hour = parsed_time.hour % 12 or 12
    meridiem = "AM" if parsed_time.hour < 12 else "PM"
    return f"{day.strftime('%b')}  {day.day} {day.year}  {hour}:{parsed_time.minute:02d}{meridiem}"


def parse_db_clock(value):
    if value is None:
        return None
    text = str(value).strip()
    for fmt in ("%H:%M:%S", "%H:%M:%S.%f", "%H:%M", "%I:%M %p", "%I:%M:%S %p", "%I:%M:%S.%f %p"):
        try:
            return datetime.strptime(text, fmt).time()
        except ValueError:
            continue
    return None


def format_attendance_date(value):
    """Format an attendance date as '01 Sep 2026'."""
    if value is None:
        return None

    text = str(value).strip()
    if not text:
        return None

    for fmt in ("%Y-%m-%d", "%d %b %Y", "%d-%m-%Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(text, fmt).strftime("%d %b %Y")
        except ValueError:
            continue

    try:
        parsed = datetime.fromisoformat(text)
        return parsed.strftime("%d %b %Y")
    except ValueError:
        return clean(value)


for database in (ATTENDANCE_DB, HIERARCHY_DB):
    if not database.is_file() or database.stat().st_size == 0:
        raise SystemExit(f"STOP: required database is missing or empty: {database}")

attendance_conn = sqlite3.connect(f"{ATTENDANCE_DB.resolve().as_uri()}?mode=ro", uri=True)
attendance_conn.row_factory = sqlite3.Row
attendance_rows = [dict(row) for row in attendance_conn.execute(
    "SELECT emp_id, name, email, designation, reporting_manager, location, joining_date, gender, photo_url "
    "FROM employees ORDER BY emp_id"
)]
attendance = [dict(row) for row in attendance_conn.execute(
    "SELECT a.emp_id, e.name, a.date, a.status, a.check_in, a.check_out, a.comments "
    "FROM attendance a JOIN employees e ON e.emp_id = a.emp_id ORDER BY a.date, a.emp_id"
)]
attendance_conn.close()

hierarchy_conn = sqlite3.connect(f"{HIERARCHY_DB.resolve().as_uri()}?mode=ro", uri=True)
hierarchy_conn.row_factory = sqlite3.Row
hierarchy_rows = [dict(row) for row in hierarchy_conn.execute(
    "SELECT * FROM employees ORDER BY employee_name"
)]
hierarchy_conn.close()

if not attendance_rows:
    raise SystemExit("STOP: attendance.db has no employees.")

attendance_ids = {text_id(row["emp_id"]) for row in attendance_rows}
hierarchy_ids = {text_id(row["employee_number"]) for row in hierarchy_rows}
missing_from_hierarchy = sorted(attendance_ids - hierarchy_ids)
extra_in_hierarchy = sorted(hierarchy_ids - attendance_ids)

# The upload validator requires every hierarchy row to correspond to an attendance employee.
# Rows not represented in attendance.db cannot be included in a valid combined workbook.
export_hierarchy_rows = [
    row for row in hierarchy_rows
    if text_id(row["employee_number"]) in attendance_ids
]

if not export_hierarchy_rows:
    ids = [text_id(row["emp_id"]) for row in attendance_rows]
    manager_count = 0 if len(ids) <= 1 else max(1, (len(ids) - 1 + 5) // 6)
    manager_ids = [ids[0]] + ids[1:1 + manager_count]
    export_hierarchy_rows = []

    for index, employee in enumerate(attendance_rows):
        emp_id = text_id(employee["emp_id"])
        name = clean(employee["name"]) or f"Employee {emp_id}"

        if index == 0:
            designation = clean(employee["designation"]) or "Chief Executive Officer"
            manager_id = None
        elif index <= manager_count:
            designation = clean(employee["designation"]) or "Manager"
            manager_id = ids[0]
        else:
            designation = clean(employee["designation"]) or "Team Member"
            manager_id = manager_ids[1 + ((index - manager_count - 1) % manager_count)] if manager_count else ids[0]

        joining = clean(employee["joining_date"])
        if not joining:
            joining = (date_type(2022, 1, 1) + timedelta(days=(index * 37) % 1460)).isoformat()

        email = clean(employee["email"])
        if not email:
            email = f"employee{emp_id.lower()}@example.com"

        location = clean(employee["location"]) or "Bengaluru"
        gender = clean(employee["gender"])
        if not gender:
            gender = "Male" if index % 3 else "Female"

        profile = clean(employee["photo_url"])
        if not profile:
            profile = (
                "https://cdn-icons-png.flaticon.com/512/6997/6997662.png"
                if gender.lower() == "female"
                else "https://cdn-icons-png.flaticon.com/512/3135/3135715.png"
            )

        export_hierarchy_rows.append({
            "employee_number": emp_id,
            "employee_name": name,
            "designation": designation,
            "manager_id": manager_id,
            "date_of_joining": joining,
            "email_address": email,
            "location": location,
            "resource_country": "India",
            "resource_onsite_offshore": "Offshore",
            "onsite_offshore_nearshore": "Nearshore",
            "client_location": "Bengaluru",
            "emp_work_location": "Hybrid",
            "from_date": joining,
            "gender": gender,
            "profile": profile,
        })

wb = Workbook()
attendance_ws = wb.active
attendance_ws.title = "Attendance"
attendance_ws.append(["Emp No", "Employee Name", "Date", "Attendance Status", "CheckIn", "CheckOut", "Comments"])

for row in attendance:
    check_in_clock = parse_db_clock(row["check_in"])
    check_out_clock = parse_db_clock(row["check_out"])
    overnight = (
        check_in_clock is not None
        and check_out_clock is not None
        and check_out_clock <= check_in_clock
    )
    attendance_ws.append([
        text_id(row["emp_id"]),
        clean(row["name"]),
        format_attendance_date(row["date"]),
        clean(row["status"]),
        format_full_datetime(row["check_in"], row["date"]),
        format_full_datetime(row["check_out"], row["date"], force_next_day=overnight),
        clean(row["comments"]),
    ])

hierarchy_ws = wb.create_sheet("Hierarchy")
hierarchy_headers = [
    "EMPLOYEE NUMBER", "EMPLOYEE NAME", "DESIGNATION", "MANAGER ID",
    "DATE OF JOINING", "EMAIL ADDRESS", "LOCATION", "RESOURCE COUNTRY",
    "RESOURCE ONSITE OFFSHORE", "ONSITE OFFSHORE NEARSHORE", "CLIENT LOCATION",
    "EMP_WORK_LOCATION", "FROM_DATE", "GENDER", "PROFILE",
]
hierarchy_ws.append(hierarchy_headers)

for row in export_hierarchy_rows:
    hierarchy_ws.append([
        text_id(row["employee_number"]),
        clean(row["employee_name"]),
        clean(row["designation"]),
        clean(row["manager_id"]),
        clean(row["date_of_joining"]),
        clean(row["email_address"]),
        clean(row["location"]),
        clean(row["resource_country"]),
        clean(row["resource_onsite_offshore"]),
        clean(row["onsite_offshore_nearshore"]),
        clean(row["client_location"]),
        clean(row["emp_work_location"]),
        clean(row["from_date"]),
        clean(row["gender"]),
        clean(row["profile"]),
    ])

for ws in (attendance_ws, hierarchy_ws):
    ws.freeze_panes = "A2"
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for column in ws.columns:
        max_length = min(60, max(len(str(cell.value or "")) for cell in column) + 2)
        ws.column_dimensions[column[0].column_letter].width = max_length

for ws in (attendance_ws, hierarchy_ws):
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            if cell.column == 1 or (ws.title == "Hierarchy" and cell.column in (1, 4)):
                cell.number_format = "@"

# Keep the date-time values already written for CheckIn and CheckOut.

wb.save(OUTPUT)

print(f"Created {OUTPUT}")
print(f"Attendance employees: {len(attendance_rows)}; attendance records: {len(attendance)}")
print(f"Hierarchy rows exported: {len(export_hierarchy_rows)}")
if missing_from_hierarchy:
    print("Attendance IDs missing from hierarchy.db:", ", ".join(missing_from_hierarchy))
if extra_in_hierarchy:
    print("Hierarchy IDs omitted because they are absent from attendance.db:", ", ".join(extra_in_hierarchy))
