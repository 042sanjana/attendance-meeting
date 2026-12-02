import os
import logging
import hashlib

import httpx

from datetime import datetime, date, timezone, timedelta

from icalendar import Calendar

from sqlalchemy.orm import Session

from app.models.outlook_event import OutlookEvent

log = logging.getLogger(__name__)


ICS_URL = os.getenv("OUTLOOK_ICS_URL")


def to_datetime(value):

    if isinstance(value, datetime):
        return value.replace(tzinfo=None) if value.tzinfo else value

    if isinstance(value, date):
        return datetime.combine(value, datetime.min.time())

    raise ValueError("Unsupported ICS date value")


def make_event_key(uid, start_time):

    raw = f"{uid}|{start_time.isoformat()}"

    return hashlib.sha256(
        raw.encode("utf-8")
    ).hexdigest()


async def sync_outlook_calendar(db: Session):

    if not ICS_URL:
        raise ValueError("OUTLOOK_ICS_URL is not configured")

    async with httpx.AsyncClient(timeout=30) as client:

        response = await client.get(ICS_URL)

        response.raise_for_status()

    calendar = Calendar.from_ical(response.content)

    now = datetime.now(timezone.utc).replace(tzinfo=None)

    window_start = now - timedelta(days=365)

    window_end = now + timedelta(days=730)

    # Expand recurring meetings in the selected time window.
    from recurring_ical_events import of

    components = of(calendar).between(
        window_start,
        window_end
    )

    seen_keys = set()

    inserted = 0
    updated = 0

    for component in components:

        if component.name != "VEVENT":
            continue

        uid = str(component.get("uid", ""))

        if not uid:
            continue

        status = str(
            component.get("status", "CONFIRMED")
        ).upper()

        if status == "CANCELLED":
            continue

        start_property = component.get("dtstart")
        end_property = component.get("dtend")

        if not start_property or not end_property:
            continue

        start_value = start_property.dt
        end_value = end_property.dt

        is_all_day = isinstance(start_value, date) and not isinstance(
            start_value, datetime
        )

        start_time = to_datetime(start_value)
        end_time = to_datetime(end_value)

        if not (window_start <= start_time <= window_end):
            continue

        event_key = make_event_key(uid, start_time)

        seen_keys.add(event_key)

        existing = db.query(OutlookEvent).filter(
            OutlookEvent.event_key == event_key
        ).first()

        last_modified = component.get("last-modified")

        if last_modified:
            last_modified = to_datetime(last_modified.dt)

        event_data = {
            "uid": uid,
            "title": str(component.get("summary", "Untitled")),
            "description": str(component.get("description", "")),
            "location": str(component.get("location", "")),
            "start_time": start_time,
            "end_time": end_time,
            "status": status,
            "is_all_day": is_all_day,
            "last_modified": last_modified,
            "source": "outlook"
        }

        if existing:

            for key, value in event_data.items():
                setattr(existing, key, value)

            updated += 1

        else:

            event = OutlookEvent(
                event_key=event_key,
                **event_data
            )

            db.add(event)

            inserted += 1

    # Only remove stale events after a successful complete fetch and parse.
    existing_events = db.query(OutlookEvent).filter(
        OutlookEvent.start_time >= window_start,
        OutlookEvent.start_time <= window_end
    ).all()

    deleted = 0

    for event in existing_events:

        if event.event_key not in seen_keys:

            db.delete(event)
            deleted += 1

    db.commit()

    return {
        "inserted": inserted,
        "updated": updated,
        "deleted": deleted,
        "total": len(seen_keys),
        "last_sync": datetime.now().isoformat()
    }