"""Daily status notes. They stay in the database; nothing is emailed."""

from __future__ import annotations

from sqlalchemy import select

from app.extensions import db
from app.models import Notification, Week, utcnow


def status_note(week: Week) -> str:
    drafts = list(week.drafts)
    draft_count = len(drafts)
    attempt_count = sum(len(draft.attempts) for draft in drafts)
    latest = max((draft.number for draft in drafts), default=0)
    draft_word = "draft" if draft_count == 1 else "drafts"
    attempt_word = "attempt" if attempt_count == 1 else "attempts"
    if week.approved:
        state = "Approved as final."
    else:
        state = "Still in progress."
    return (
        f"Week {week.number} — {week.flower_name}: "
        f"{draft_count} {draft_word}, {attempt_count} {attempt_word}, "
        f"latest is draft {latest}. {state}"
    )


def record_checkins() -> list[Notification]:
    """Write one note per active week. If none are active, write a single studio note."""
    weeks = db.session.scalars(select(Week).where(Week.status == "active").order_by(Week.number)).all()
    notes: list[Notification] = []
    now = utcnow()
    if not weeks:
        note = Notification(
            week_id=None,
            body="Daily check-in: no active week. Start one when you are ready.",
            created_at=now,
        )
        db.session.add(note)
        notes.append(note)
    else:
        for week in weeks:
            note = Notification(week_id=week.id, body=status_note(week), created_at=now)
            db.session.add(note)
            notes.append(note)
    db.session.commit()
    return notes
