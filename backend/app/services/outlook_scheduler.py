import os
import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.database import SessionLocal

from app.services.outlook_ics_service import (
    sync_outlook_calendar
)

log = logging.getLogger(__name__)

scheduler = AsyncIOScheduler()


async def run_outlook_sync():

    db = SessionLocal()

    try:

        result = await sync_outlook_calendar(db)

        log.info(
            "Outlook sync successful: %s",
            result
        )

    except Exception:

        db.rollback()

        log.exception("Outlook sync failed")

    finally:

        db.close()


def start_outlook_scheduler():

    interval = int(
        os.getenv("OUTLOOK_SYNC_INTERVAL", "300")
    )

    if not scheduler.running:

        scheduler.add_job(
            run_outlook_sync,
            trigger="interval",
            seconds=interval,
            id="outlook_calendar_sync",
            replace_existing=True,
            max_instances=1,
            coalesce=True
        )

        scheduler.start()


def stop_outlook_scheduler():

    if scheduler.running:
        scheduler.shutdown(wait=False)