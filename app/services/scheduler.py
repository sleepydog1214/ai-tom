"""APScheduler cron for the daily check-in. It runs only while the app process is up."""

from __future__ import annotations

import logging
import os

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from app.services.checkin import record_checkins
from app.services.settings_store import checkin_schedule

logger = logging.getLogger(__name__)
scheduler = BackgroundScheduler(daemon=True)
_started = False


def start_scheduler(app) -> None:
    global _started
    if not app.config.get("SCHEDULER_ENABLED", True):
        return
    # The Flask reloader imports the app twice. Start the clock in the worker only.
    if app.debug and os.environ.get("WERKZEUG_RUN_MAIN") != "true":
        return
    install_checkin_job(app)
    if not _started:
        scheduler.start()
        _started = True
        logger.info("Daily check-in scheduler started.")


def install_checkin_job(app) -> None:
    if not app.config.get("SCHEDULER_ENABLED", True):
        return
    with app.app_context():
        hour, minute, timezone_name = checkin_schedule()

    def job() -> None:
        with app.app_context():
            notes = record_checkins()
            app.logger.info("Daily check-in wrote %s note(s).", len(notes))

    scheduler.add_job(
        job,
        CronTrigger(hour=hour, minute=minute, timezone=timezone_name),
        id="daily_checkin",
        replace_existing=True,
        misfire_grace_time=60 * 60,
    )
