import os, sqlite3, json, secrets, re
from datetime import date, datetime, timedelta, time, timezone
from pathlib import Path
from urllib.parse import urlencode

from dotenv import load_dotenv
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from icalendar import Calendar
import recurring_ical_events

import requests
from requests.exceptions import SSLError
import urllib3
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse, RedirectResponse
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from .database import engine, get_db
from . import models
from .organization_hierarchy import get_employee_hierarchy_details

router = APIRouter()

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env", override=False)

OUTLOOK_ICS_CACHE = {
    "expires_at": 0.0,
    "events": [],
    "last_synced": None,
    "error": None,
}

WINDOWS_TIMEZONES = {
    "Eastern Standard Time": "America/New_York",
    "Central Standard Time": "America/Chicago",
    "Mountain Standard Time": "America/Denver",
    "Pacific Standard Time": "America/Los_Angeles",
    "GMT Standard Time": "Europe/London",
    "W. Europe Standard Time": "Europe/Berlin",
    "Central Europe Standard Time": "Europe/Budapest",
    "India Standard Time": "Asia/Kolkata",
    "China Standard Time": "Asia/Shanghai",
    "Tokyo Standard Time": "Asia/Tokyo",
    "AUS Eastern Standard Time": "Australia/Sydney",
}


def ensure_enhancement_schema():
    models.Base.metadata.create_all(bind=engine)
    insp = inspect(engine)
    columns = {c["name"] for c in insp.get_columns("employees")}
    additions = {
        "email": "VARCHAR(255)", "phone": "VARCHAR(50)", "dob": "DATE",
        "gender": "VARCHAR(30)", "department": "VARCHAR(120)",
        "designation": "VARCHAR(120)", "reporting_manager": "VARCHAR(200)",
        "location": "VARCHAR(200)", "joining_date": "DATE", "photo_url": "VARCHAR(500)",
    }
    with engine.begin() as conn:
        for name, kind in additions.items():
            if name not in columns:
                conn.execute(text(f"ALTER TABLE employees ADD COLUMN {name} {kind}"))


def _account_key(account_key: str | None, request: Request = None):
    return (account_key or (request.query_params.get("account_key") if request else None) or "default").strip()


def _display(value):
    return value if value not in (None, "", []) else "Not provided"


@router.get("/api/profile")
def get_profile(account_key: str = Query("default"), db: Session = Depends(get_db)):
    profile = db.get(models.UserProfile, account_key)
    if not profile:
        profile = models.UserProfile(account_key=account_key)
        db.add(profile)
        db.commit()
        db.refresh(profile)
    prefs = {}
    if profile.notification_preferences:
        try:
            prefs = json.loads(profile.notification_preferences)
        except Exception:
            prefs = {}
    return {
        "account_key": profile.account_key,
        "full_name": profile.full_name,
        "employee_id": profile.employee_id,
        "email": profile.email,
        "phone": profile.phone,
        "dob": profile.dob.isoformat() if profile.dob else None,
        "age": _calculate_age(profile.dob) if profile.dob else None,
        "gender": profile.gender,
        "department": profile.department,
        "designation": profile.designation,
        "reporting_manager": profile.reporting_manager,
        "location": profile.location,
        "joining_date": profile.joining_date.isoformat() if profile.joining_date else None,
        "photo_url": profile.photo_url,
        "notification_preferences": prefs,
    }


def _calculate_age(dob):
    today = date.today()
    return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))


@router.put("/api/profile")
def update_profile(payload: dict, account_key: str = Query("default"), db: Session = Depends(get_db)):
    email = (payload.get("email") or "").strip()
    phone = re.sub(r"[^0-9+]", "", payload.get("phone") or "")
    if email and not re.match(r"^[^\s@]+@[^\s@]+\.[^\s@]+$", email):
        raise HTTPException(status_code=422, detail="Invalid email address")
    if phone and not re.match(r"^[+]?[0-9]{7,15}$", phone):
        raise HTTPException(status_code=422, detail="Invalid phone number")

    def parse_date(name):
        value = payload.get(name)
        if not value:
            return None
        try:
            return date.fromisoformat(str(value)[:10])
        except ValueError:
            raise HTTPException(status_code=422, detail=f"Invalid {name}")

    profile = db.get(models.UserProfile, account_key)
    if not profile:
        profile = models.UserProfile(account_key=account_key)
        db.add(profile)

    fields = ("full_name", "employee_id", "gender", "department", "designation",
              "reporting_manager", "location", "photo_url")
    for field in fields:
        if field in payload:
            setattr(profile, field, (payload[field].strip() if isinstance(payload[field], str) else payload[field]) or None)
    if "email" in payload:
        profile.email = email or None
    if "phone" in payload:
        profile.phone = phone or None
    if "dob" in payload:
        profile.dob = parse_date("dob")
    if "joining_date" in payload:
        profile.joining_date = parse_date("joining_date")
    if "notification_preferences" in payload:
        profile.notification_preferences = json.dumps(payload["notification_preferences"])

    db.commit()
    db.refresh(profile)
    return get_profile(account_key, db)


@router.get("/api/notifications")
def list_notifications(account_key: str = Query("default"), unread_only: bool = False,
                       db: Session = Depends(get_db)):
    q = db.query(models.ActivityNotification).filter(
        models.ActivityNotification.is_dismissed == 0,
        ((models.ActivityNotification.account_key == account_key) | (models.ActivityNotification.account_key.is_(None)))
    )
    if unread_only:
        q = q.filter(models.ActivityNotification.is_read == 0)
    rows = q.order_by(models.ActivityNotification.created_at.desc()).all()
    return {"items": [{
        "id": r.id, "source_key": r.source_key, "title": r.title, "description": r.description,
        "activity_type": r.activity_type, "owner": r.owner, "priority": r.priority,
        "status": r.status, "due_at": r.due_at.isoformat() if r.due_at else None,
        "meeting_id": r.meeting_id, "related_path": r.related_path,
        "is_read": bool(r.is_read), "created_at": r.created_at.isoformat() if r.created_at else None,
    } for r in rows], "unread_count": len([r for r in rows if not r.is_read])}


@router.post("/api/notifications/sync")
def sync_notifications(account_key: str = Query("default"), db: Session = Depends(get_db)):
    created = 0

    # Monthly employee feedback reminders are independent of meeting data.
    for task in db.query(models.EmployeeFeedbackTask).all():
        if str(task.status).lower() in ("completed", "done"):
            continue
        employee = db.query(models.Employee).filter(models.Employee.emp_id == task.emp_id).first()
        employee_name = employee.name if employee else task.emp_id
        key = f"feedback-{task.month}-{task.emp_id}-{task.id}"
        due = datetime.combine(task.due_date, time.min) if task.due_date else None
        title = "Monthly employee feedback reminder"
        description = f"Update {task.month} feedback for {employee_name} ({task.emp_id})."
        if task.feedback:
            description += f" Current note: {task.feedback[:180]}"
        existing = db.query(models.ActivityNotification).filter(models.ActivityNotification.source_key == key).first()
        if existing:
            existing.account_key = account_key
            existing.title = title
            existing.description = description
            existing.activity_type = "feedback_reminder"
            existing.owner = task.mentor_name or "Mentor"
            existing.priority = "High" if due and due < datetime.now() else "Medium"
            existing.status = task.status
            existing.due_at = due
            existing.related_path = "/activity"
            existing.is_dismissed = 0
            continue
        db.add(models.ActivityNotification(
            source_key=key,
            account_key=account_key,
            title=title,
            description=description,
            activity_type="feedback_reminder",
            owner=task.mentor_name or "Mentor",
            priority="High" if due and due < datetime.now() else "Medium",
            status=task.status,
            due_at=due,
            related_path="/activity",
        ))
        created += 1

    meeting_db = os.environ.get("MEETING_DB_PATH")
    if not meeting_db:
        meeting_db = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "meeting-backend", "meeting.db"))
    if not os.path.exists(meeting_db):
        db.commit()
        result = list_notifications(account_key, False, db)
        return {"synced": created, "unread_count": result["unread_count"]}

    now = datetime.now()
    conn = sqlite3.connect(meeting_db)
    conn.row_factory = sqlite3.Row
    try:
        user_id = None
        if account_key and account_key != "default":
            try:
                if "@" in account_key:
                    account = conn.execute("SELECT id FROM users WHERE email = ?", (account_key.strip(),)).fetchone()
                    user_id = account["id"] if account else None
                else:
                    user_id = int(account_key)
            except (TypeError, ValueError):
                user_id = None

        if user_id is None:
            rows = conn.execute("SELECT t.*, m.file_name AS meeting_name FROM tasks t LEFT JOIN meetings m ON m.id=t.meeting_id").fetchall()
        else:
            rows = conn.execute("SELECT t.*, m.file_name AS meeting_name FROM tasks t INNER JOIN meetings m ON m.id=t.meeting_id WHERE m.user_id = ?", (user_id,)).fetchall()

        for row in rows:
            task_id = row["id"]
            key = f"meeting-task-{task_id}"
            status = (row["status"] or "Pending").strip()
            status_lower = status.lower()
            if status_lower in ("completed", "complete", "done"):
                title = "Task completed"
                activity_type = "task_completed"
                is_dismissed = 0
            else:
                due = _parse_task_deadline(row["deadline_date"])
                overdue = bool(due and due < now)
                title = "Overdue task" if overdue else "Pending task"
                activity_type = "overdue_task" if overdue else "task"
                is_dismissed = 0

            due = _parse_task_deadline(row["deadline_date"])
            existing = db.query(models.ActivityNotification).filter(models.ActivityNotification.source_key == key).first()
            if existing:
                existing.account_key = account_key
                existing.title = title
                existing.description = row["task"] or "Meeting task"
                existing.activity_type = activity_type
                existing.owner = row["owner"]
                existing.priority = row["priority"]
                existing.status = status or "Pending"
                existing.due_at = due
                existing.meeting_id = str(row["meeting_id"] or "")
                existing.related_path = "/meeting-tasks"
                existing.is_dismissed = is_dismissed
                continue

            db.add(models.ActivityNotification(
                source_key=key,
                account_key=account_key,
                title=title,
                description=row["task"] or "Meeting task",
                activity_type=activity_type,
                owner=row["owner"],
                priority=row["priority"],
                status=status or "Pending",
                due_at=due,
                meeting_id=str(row["meeting_id"] or ""),
                related_path="/meeting-tasks",
            ))
            created += 1

        try:
            meetings = conn.execute("SELECT id, file_name, summary, created_at FROM meetings").fetchall()
        except sqlite3.Error:
            meetings = []
        for meeting in meetings:
            if not meeting["summary"]:
                continue
            key = f"meeting-summary-{meeting['id']}"
            if not db.query(models.ActivityNotification).filter(models.ActivityNotification.source_key == key).first():
                db.add(models.ActivityNotification(
                    source_key=key, account_key=account_key, title="New meeting summary",
                    description=meeting["summary"][:500], activity_type="meeting_summary",
                    status="Available", meeting_id=str(meeting["id"]), related_path=f"/meeting/{meeting['id']}"
                ))
                created += 1
    finally:
        conn.close()
        db.commit()
    result = list_notifications(account_key, False, db)
    return {"synced": created, "unread_count": result["unread_count"]}


@router.post("/api/notifications/{notification_id}/read")
def mark_notification_read(notification_id: int, db: Session = Depends(get_db)):
    row = db.get(models.ActivityNotification, notification_id)
    if not row:
        raise HTTPException(status_code=404, detail="Notification not found")
    row.is_read = 1
    db.commit()
    return {"ok": True}


@router.post("/api/notifications/read-all")
def mark_all_read(account_key: str = Query("default"), db: Session = Depends(get_db)):
    db.query(models.ActivityNotification).filter(
        ((models.ActivityNotification.account_key == account_key) | (models.ActivityNotification.account_key.is_(None)))
    ).update({"is_read": 1}, synchronize_session=False)
    db.commit()
    return {"ok": True}


@router.post("/api/notifications/{notification_id}/dismiss")
def dismiss_notification(notification_id: int, db: Session = Depends(get_db)):
    row = db.get(models.ActivityNotification, notification_id)
    if not row:
        raise HTTPException(status_code=404, detail="Notification not found")
    row.is_dismissed = 1
    db.commit()
    return {"ok": True}


def _parse_api_datetime(value: str):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _timezone_for_name(name):
    if not name:
        return timezone.utc
    if isinstance(name, str):
        mapped = WINDOWS_TIMEZONES.get(name)
        if mapped:
            name = mapped
    try:
        return ZoneInfo(str(name))
    except (ZoneInfoNotFoundError, Exception):
        return timezone.utc


def _datetime_with_timezone(value):
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day, tzinfo=timezone.utc)
    return None


def _event_datetime(value, timezone_name=None):
    dt = _datetime_with_timezone(value)
    if dt is None:
        return None
    if dt.tzinfo is timezone.utc and timezone_name:
        tz = _timezone_for_name(timezone_name)
        try:
            dt = dt.astimezone(tz)
        except Exception:
            pass
    return dt.isoformat()


def _parse_outlook_ics():
    url = _outlook_ics_url()
    if not url:
        return [], "OUTLOOK_ICS_URL is not configured"

    try:
        response = requests.get(
            url,
            timeout=30,
            allow_redirects=True,
            headers={"User-Agent": "Attendance-Meeting-Outlook-Sync/1.0"},
            verify=True,
        )
        response.raise_for_status()
    except SSLError:
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
        response = requests.get(
            url,
            timeout=30,
            allow_redirects=True,
            headers={"User-Agent": "Attendance-Meeting-Outlook-Sync/1.0"},
            verify=False,
        )
        response.raise_for_status()

    calendar = Calendar.from_ical(response.content)
    now = datetime.now(timezone.utc)
    range_start = now - timedelta(days=365)
    range_end = now + timedelta(days=730)

    try:
        occurrences = recurring_ical_events.of(calendar).between(range_start, range_end)
    except Exception:
        occurrences = calendar.walk("VEVENT")

    events = []
    for component in occurrences:
        status = str(component.get("STATUS") or "").upper()
        if status in ("CANCELLED", "CANCELED"):
            continue

        start_value = component.decoded("DTSTART") if component.has_key("DTSTART") else None
        end_value = component.decoded("DTEND") if component.has_key("DTEND") else None
        if start_value is None:
            continue

        all_day = isinstance(start_value, date) and not isinstance(start_value, datetime)
        if all_day:
            start_iso = start_value.isoformat()
            end_iso = (end_value.isoformat() if isinstance(end_value, date) and not isinstance(end_value, datetime)
                       else start_value.isoformat())
        else:
            timezone_name = None
            start_prop = component.get("DTSTART")
            if getattr(start_prop, "params", None):
                timezone_name = str(start_prop.params.get("TZID") or "")
            start_iso = _event_datetime(start_value, timezone_name)
            end_iso = _event_datetime(end_value, timezone_name) if end_value is not None else start_iso

        uid = str(component.get("UID") or "")
        title = str(component.get("SUMMARY") or "Untitled event")
        location = str(component.get("LOCATION") or "") or None
        base_id = uid or f"{title}-{start_iso or ''}"
        unique_id = f"{base_id}-{start_iso or ''}"

        events.append({
            "id": unique_id,
            "title": title,
            "start": start_iso,
            "end": end_iso,
            "location": location,
            "allDay": all_day,
            "source": "outlook",
        })

    events.sort(key=lambda item: item.get("start") or "")
    return events, None


def _sync_outlook_ics(force=False):
    now = datetime.now(timezone.utc).timestamp()
    if not force and now < OUTLOOK_ICS_CACHE["expires_at"]:
        return {
            "connected": bool(_outlook_ics_url()),
            "events": OUTLOOK_ICS_CACHE["events"],
            "last_synced": OUTLOOK_ICS_CACHE["last_synced"],
            "error": OUTLOOK_ICS_CACHE["error"],
        }

    try:
        events, parse_error = _parse_outlook_ics()
        if parse_error:
            OUTLOOK_ICS_CACHE["error"] = parse_error
            OUTLOOK_ICS_CACHE["expires_at"] = now + 60
        else:
            OUTLOOK_ICS_CACHE["events"] = events
            OUTLOOK_ICS_CACHE["last_synced"] = datetime.now(timezone.utc).isoformat()
            OUTLOOK_ICS_CACHE["error"] = None
            OUTLOOK_ICS_CACHE["expires_at"] = now + 60
    except requests.RequestException:
        OUTLOOK_ICS_CACHE["error"] = "Unable to fetch the Outlook calendar"
        OUTLOOK_ICS_CACHE["expires_at"] = now + 60
    except Exception:
        OUTLOOK_ICS_CACHE["error"] = "Unable to parse the Outlook calendar"
        OUTLOOK_ICS_CACHE["expires_at"] = now + 60

    return {
        "connected": bool(_outlook_ics_url()),
        "events": OUTLOOK_ICS_CACHE["events"],
        "last_synced": OUTLOOK_ICS_CACHE["last_synced"],
        "error": OUTLOOK_ICS_CACHE["error"],
    }


def _filter_ics_events(events, start=None, end=None):
    start_dt = _parse_api_datetime(start)
    end_dt = _parse_api_datetime(end)
    if not start_dt or not end_dt:
        return events

    filtered = []
    for event in events:
        try:
            event_dt = _parse_api_datetime(event["start"])
        except Exception:
            event_dt = None
        if event["allDay"]:
            event_date = str(event["start"])
            try:
                event_dt = datetime.combine(date.fromisoformat(event_date), time.min, tzinfo=timezone.utc)
            except ValueError:
                event_dt = None
        if event_dt and start_dt <= event_dt < end_dt:
            filtered.append(event)
    return filtered


@router.get("/api/outlook/status")
def outlook_status(account_key: str = Query("default")):
    result = _sync_outlook_ics()
    return result


@router.get("/api/outlook/events")
def outlook_events(start: str = Query(None), end: str = Query(None), refresh: bool = Query(False), account_key: str = Query("default")):
    result = _sync_outlook_ics(force=refresh)
    result = dict(result)
    result["events"] = _filter_ics_events(result["events"], start, end)
    return result


@router.post("/api/outlook/disconnect")
def outlook_disconnect(account_key: str = Query("default")):
    return {"ok": True}


@router.post("/api/outlook/create-event")
def outlook_create_event(payload: dict, account_key: str = Query("default")):
    raise HTTPException(status_code=404, detail="Creating Outlook events is disabled for read-only calendar sync")


def _working_hours(record):
    if not record.check_in or not record.check_out:
        return None
    start = (record.check_in.hour * 60 + record.check_in.minute)
    end = (record.check_out.hour * 60 + record.check_out.minute)
    if end < start:
        end += 24 * 60
    minutes = end - start
    if minutes < 0 or minutes > 24 * 60:
        return None
    return round(minutes / 60, 2)


@router.get("/api/employees/{emp_id}/report/pdf")
def employee_pdf_report(emp_id: str, start_date: str | None = Query(None), end_date: str | None = Query(None), db: Session = Depends(get_db)):
    emp = db.get(models.Employee, emp_id)
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")

    hierarchy = get_employee_hierarchy_details(emp_id)
    hierarchy_name = hierarchy.get("employee_name") or emp.name
    hierarchy_email = hierarchy.get("email_address")
    hierarchy_department = hierarchy.get("department")
    hierarchy_location = hierarchy.get("location")
    hierarchy_manager = hierarchy.get("manager_name")

    q = db.query(models.Attendance).filter(models.Attendance.emp_id == emp_id)
    try:
        start = date.fromisoformat(start_date) if start_date else None
        end = date.fromisoformat(end_date) if end_date else None
    except ValueError:
        raise HTTPException(status_code=422, detail="Dates must use YYYY-MM-DD format")
    if start:
        q = q.filter(models.Attendance.date >= start)
    if end:
        q = q.filter(models.Attendance.date <= end)
    records = q.order_by(models.Attendance.date.asc()).all()

    try:
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_CENTER
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import mm
        from reportlab.pdfgen import canvas
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
        from reportlab.graphics.shapes import Drawing, String, Rect, Circle
        from reportlab.graphics.charts.piecharts import Pie
        from reportlab.graphics.charts.barcharts import VerticalBarChart
        from io import BytesIO
    except ImportError:
        raise HTTPException(status_code=500, detail="ReportLab is not installed")

    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=14*mm, leftMargin=14*mm, topMargin=14*mm, bottomMargin=16*mm,
                            title=f"Attendance Report - {emp.name}")
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="ReportTitle", parent=styles["Title"], alignment=TA_CENTER, textColor=colors.HexColor("#4f46e5")))
    story = [Paragraph("Attendance Report", styles["ReportTitle"]), Spacer(1, 4*mm)]

    period_start = start.isoformat() if start else (records[0].date.isoformat() if records else "Not specified")
    period_end = end.isoformat() if end else (records[-1].date.isoformat() if records else "Not specified")
    info = [["Employee", hierarchy_name, "Employee ID", emp.emp_id],
            ["Email", _display(hierarchy_email), "Department", _display(hierarchy_department)],
            ["Location", _display(hierarchy_location), "Reporting Manager", _display(hierarchy_manager)],
            ["Reporting Period", f"{period_start} to {period_end}", "Generated", datetime.now().strftime("%d %b %Y %I:%M %p")]]
    table = Table(info, colWidths=[28*mm, 52*mm, 32*mm, 52*mm])
    table.setStyle(TableStyle([("GRID", (0,0), (-1,-1), 0.25, colors.HexColor("#d8dce6")), ("BACKGROUND", (0,0), (-1,-1), colors.white), ("FONTNAME", (0,0), (0,-1), "Helvetica-Bold"), ("FONTNAME", (2,0), (2,-1), "Helvetica-Bold"), ("FONTSIZE", (0,0), (-1,-1), 8)]))
    story += [table, Spacer(1, 5*mm), Paragraph("Attendance Summary", styles["Heading2"])]

    status_counts = {}
    hours = []
    missing_in = missing_out = both_missing = invalid = 0
    for r in records:
        status_counts[r.status] = status_counts.get(r.status, 0) + 1
        h = _working_hours(r)
        if h is None:
            if not r.check_in and not r.check_out:
                both_missing += 1
            elif not r.check_in:
                missing_in += 1
            elif not r.check_out:
                missing_out += 1
            elif r.check_in and r.check_out:
                invalid += 1
        else:
            hours.append(h)
    present = status_counts.get("Present", 0)
    absent = status_counts.get("Absent", 0)
    wfh = status_counts.get("WFH", 0)
    summary_rows = [["Total records", str(len(records)), "Present", str(present)], ["WFH", str(wfh), "Absent", str(absent)],
                    ["Total working hours", f"{sum(hours):.2f}", "Average hours", f"{sum(hours)/len(hours):.2f}" if hours else "0.00"],
                    ["Missing check-in", str(missing_in), "Missing check-out", str(missing_out)], ["Both timings missing", str(both_missing), "Invalid timing records", str(invalid)]]
    for status, count in sorted(status_counts.items(), key=lambda x: x[0]):
        if status not in ("Present", "Absent", "WFH"):
            summary_rows.append([status, str(count), "", ""])
    summary_table = Table(summary_rows, colWidths=[38*mm, 42*mm, 42*mm, 42*mm])
    summary_table.setStyle(TableStyle([("GRID", (0,0), (-1,-1), 0.25, colors.HexColor("#d8dce6")), ("FONTNAME", (0,0), (0,-1), "Helvetica-Bold"), ("FONTNAME", (2,0), (2,-1), "Helvetica-Bold"), ("FONTSIZE", (0,0), (-1,-1), 8)]))
    story += [summary_table, Spacer(1, 5*mm), Paragraph("Daily Attendance Details", styles["Heading2"])]

    rows = [["Date", "Status", "Check-in", "Check-out", "Hours", "Remarks"]]
    for r in records:
        h = _working_hours(r)
        rows.append([r.date.isoformat(), r.status, r.check_in.strftime("%H:%M") if r.check_in else "—", r.check_out.strftime("%H:%M") if r.check_out else "—", f"{h:.2f}" if h is not None else "—", (r.comments or "—")[:55]])
    if len(rows) == 1:
        rows.append(["No records", "—", "—", "—", "—", "No attendance records in selected period"])
    daily = Table(rows, repeatRows=1, colWidths=[22*mm, 28*mm, 20*mm, 20*mm, 18*mm, 56*mm])
    daily.setStyle(TableStyle([("BACKGROUND", (0,0), (-1,0), colors.HexColor("#4f46e5")), ("TEXTCOLOR", (0,0), (-1,0), colors.white), ("GRID", (0,0), (-1,-1), 0.25, colors.HexColor("#d8dce6")), ("FONTSIZE", (0,0), (-1,-1), 7), ("VALIGN", (0,0), (-1,-1), "TOP")]))
    story.append(daily)

    if status_counts:
        chart = Drawing(470, 230)
        chart.add(String(0, 215, "Attendance Status Distribution", fontName="Helvetica-Bold", fontSize=10, fillColor=colors.HexColor("#1e2434")))

        status_palette = {
            "Present": colors.HexColor("#22c55e"),
            "Absent": colors.HexColor("#ef4444"),
            "WFH": colors.HexColor("#3b82f6"),
            "Leave": colors.HexColor("#f59e0b"),
            "Half Day": colors.HexColor("#8b5cf6"),
            "Casual/Sick Leave": colors.HexColor("#ec4899"),
            "Public Holiday": colors.HexColor("#06b6d4"),
            "Weekly Holiday": colors.HexColor("#64748b"),
        }
        labels_with_counts = [(status, status_counts[status]) for status in sorted(status_counts) if status_counts[status] > 0]

        legend_x = 8
        legend_y = 190
        legend_column_width = 112
        for index, (status, count) in enumerate(labels_with_counts):
            column = index % 4
            row = index // 4
            x = legend_x + (column * legend_column_width)
            y = legend_y - (row * 15)
            color = status_palette.get(status, colors.HexColor("#94a3b8"))
            chart.add(Rect(x, y - 2, 9, 9, fillColor=color, strokeColor=color))
            chart.add(String(x + 13, y, f"{status}: {count}", fontName="Helvetica", fontSize=7, fillColor=colors.HexColor("#374151")))

        pie = Pie()
        pie.x = 35
        pie.y = 18
        pie.width = 145
        pie.height = 145
        pie.data = [count for _, count in labels_with_counts]
        pie.labels = None
        pie.slices.strokeWidth = 1
        pie.slices.strokeColor = colors.white
        for index, (status, _) in enumerate(labels_with_counts):
            setattr(pie.slices[index], "fillColor", status_palette.get(status, colors.HexColor("#94a3b8")))
        chart.add(pie)

        monthly = {}
        for r in records:
            month_key = r.date.strftime("%b %Y")
            monthly.setdefault(month_key, {"records": 0, "present": 0, "hours": 0.0})
            monthly[month_key]["records"] += 1
            if r.status == "Present":
                monthly[month_key]["present"] += 1
            worked = _working_hours(r)
            if worked is not None:
                monthly[month_key]["hours"] += worked

        if monthly:
            labels = list(monthly.keys())
            bar = VerticalBarChart()
            bar.x = 205
            bar.y = 30
            bar.height = 130
            bar.width = 240
            bar.data = [[monthly[label]["hours"] for label in labels]]
            bar.categoryAxis.categoryNames = labels
            bar.categoryAxis.labels.angle = 30
            bar.categoryAxis.labels.fontSize = 7
            bar.valueAxis.labels.fontSize = 7
            bar.bars[0].fillColor = colors.HexColor("#4f46e5")
            chart.add(bar)
            chart.add(String(205, 168, "Monthly Working Hours", fontName="Helvetica-Bold", fontSize=9, fillColor=colors.HexColor("#1e2434")))
        story += [Spacer(1, 4*mm), chart]

    def footer(c, doc_obj):
        c.saveState()
        c.setFont("Helvetica", 8)
        c.setFillColor(colors.HexColor("#6b7280"))
        c.drawString(14*mm, 8*mm, f"HR Attendance Report - {emp.name}")
        c.drawRightString(A4[0]-14*mm, 8*mm, f"Page {doc_obj.page}")
        c.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    buffer.seek(0)
    safe_name = re.sub(r"[^A-Za-z0-9_-]+", "_", emp.name).strip("_")
    month_name = (start.strftime("%B_%Y") if start else (records[-1].date.strftime("%B_%Y") if records else "Report"))
    filename = f"{safe_name}_Attendance_Report_{month_name}.pdf"
    return StreamingResponse(buffer, media_type="application/pdf", headers={"Content-Disposition": f"attachment; filename=\"{filename}\""})


def _parse_task_deadline(value):
    if not value:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except Exception:
        pass
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d %H:%M", "%d-%m-%Y %H:%M"):
        try:
            return datetime.strptime(text, fmt)
        except Exception:
            continue
    return None


def _outlook_ics_url():
    return (os.environ.get("OUTLOOK_ICS_URL") or "").strip()


# ============================================================
# MONTHLY EMPLOYEE FEEDBACK TO-DO
# ============================================================

@router.get("/api/feedback/employees")
def list_feedback_employees(db: Session = Depends(get_db)):
    employees = db.query(models.Employee.emp_id, models.Employee.name, models.Employee.department).order_by(models.Employee.name.asc()).all()
    return [{"emp_id": emp.emp_id, "name": emp.name, "department": emp.department} for emp in employees]


def _feedback_task_out(task, db: Session):
    employee = db.query(models.Employee).filter(models.Employee.emp_id == task.emp_id).first()
    return {
        "id": task.id,
        "emp_id": task.emp_id,
        "employee_name": employee.name if employee else "Unknown employee",
        "department": employee.department if employee else None,
        "mentor_name": task.mentor_name,
        "month": task.month,
        "feedback": task.feedback,
        "status": task.status,
        "due_date": task.due_date.isoformat() if task.due_date else None,
        "created_at": task.created_at.isoformat() if task.created_at else None,
    }


@router.get("/api/feedback/tasks")
def list_feedback_tasks(month: str = Query(...), db: Session = Depends(get_db)):
    if not re.fullmatch(r"\d{4}-\d{2}", month):
        raise HTTPException(status_code=400, detail="Month must use YYYY-MM")
    tasks = db.query(models.EmployeeFeedbackTask).filter(models.EmployeeFeedbackTask.month == month).order_by(models.EmployeeFeedbackTask.status.asc(), models.EmployeeFeedbackTask.created_at.desc()).all()
    return [_feedback_task_out(task, db) for task in tasks]


@router.post("/api/feedback/tasks")
def create_feedback_task(payload: dict, db: Session = Depends(get_db)):
    emp_id = str(payload.get("emp_id") or "").strip()
    month = str(payload.get("month") or "").strip()
    if not emp_id:
        raise HTTPException(status_code=400, detail="Employee is required")
    if not re.fullmatch(r"\d{4}-\d{2}", month):
        raise HTTPException(status_code=400, detail="Month must use YYYY-MM")
    employee = db.query(models.Employee).filter(models.Employee.emp_id == emp_id).first()
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")
    existing = db.query(models.EmployeeFeedbackTask).filter(models.EmployeeFeedbackTask.emp_id == emp_id, models.EmployeeFeedbackTask.month == month).first()
    if existing:
        raise HTTPException(status_code=409, detail="Feedback task already exists for this employee and month")

    due_date = None
    if payload.get("due_date"):
        try:
            due_date = date.fromisoformat(str(payload["due_date"]))
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid due date")

    task = models.EmployeeFeedbackTask(
        emp_id=emp_id,
        month=month,
        mentor_name=str(payload.get("mentor_name") or "").strip() or None,
        feedback=str(payload.get("feedback") or "").strip() or None,
        status=str(payload.get("status") or "Pending").strip() or "Pending",
        due_date=due_date,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return _feedback_task_out(task, db)


@router.put("/api/feedback/tasks/{task_id}")
def update_feedback_task(task_id: int, payload: dict, db: Session = Depends(get_db)):
    task = db.get(models.EmployeeFeedbackTask, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Feedback task not found")

    if "mentor_name" in payload:
        task.mentor_name = str(payload.get("mentor_name") or "").strip() or None
    if "feedback" in payload:
        task.feedback = str(payload.get("feedback") or "").strip() or None
    if "status" in payload:
        task.status = str(payload.get("status") or "Pending").strip() or "Pending"
    if "due_date" in payload:
        if payload.get("due_date"):
            try:
                task.due_date = date.fromisoformat(str(payload["due_date"]))
            except ValueError:
                raise HTTPException(status_code=400, detail="Invalid due date")
        else:
            task.due_date = None

    db.commit()
    db.refresh(task)
    return _feedback_task_out(task, db)


@router.delete("/api/feedback/tasks/{task_id}")
def delete_feedback_task(task_id: int, db: Session = Depends(get_db)):
    task = db.get(models.EmployeeFeedbackTask, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Feedback task not found")
    db.delete(task)
    db.commit()
    return {"ok": True}
