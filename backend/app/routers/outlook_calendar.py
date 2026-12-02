from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from datetime import datetime

from app.database import get_db

from app.models.outlook_event import OutlookEvent

from app.services.outlook_ics_service import (
    sync_outlook_calendar
)

router = APIRouter(
    prefix="/api/outlook",
    tags=["Outlook Calendar"]
)


@router.get("/events")
def get_outlook_events(
    db: Session = Depends(get_db)
):

    events = db.query(OutlookEvent).order_by(
        OutlookEvent.start_time
    ).all()

    return [
        {
            "id": event.event_key,
            "uid": event.uid,
            "title": event.title,
            "description": event.description,
            "location": event.location,
            "start": event.start_time.isoformat(),
            "end": event.end_time.isoformat(),
            "allDay": event.is_all_day,
            "source": "outlook",
            "status": event.status
        }
        for event in events
    ]


@router.post("/sync")
async def manual_sync(
    db: Session = Depends(get_db)
):

    try:

        return await sync_outlook_calendar(db)

    except Exception as exc:

        db.rollback()

        raise HTTPException(
            status_code=500,
            detail=f"Outlook synchronization failed: {str(exc)}"
        )