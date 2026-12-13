"""HTTP routes for the studio."""

from __future__ import annotations

from flask import (
    Blueprint,
    Response,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)
from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app.extensions import db
from app.models import Attempt, Draft, Notification, Week
from app.options import (
    CONTRAST_STRENGTHS,
    CONTOUR_DENSITIES,
    CONTOUR_PALETTES,
    CONTOUR_WEIGHTS,
    PAINTING_ROLES,
    ROLE_LABELS,
)
from app.providers import provider_labels
from app.providers.base import StudioError
from app.services.checkin import record_checkins
from app.services.scheduler import install_checkin_job
from app.services.settings_store import checkin_schedule, save_studio_settings, style_prompt
from app.services.storage import download_name, safe_path
from app.services import workflow

bp = Blueprint("main", __name__)


def register(app) -> None:
    app.register_blueprint(bp)

    @app.context_processor
    def studio_context():
        return {
            "role_labels": ROLE_LABELS,
            "painting_roles": PAINTING_ROLES,
            "contour_palettes": CONTOUR_PALETTES,
            "contour_weights": CONTOUR_WEIGHTS,
            "contour_densities": CONTOUR_DENSITIES,
            "contrast_strengths": CONTRAST_STRENGTHS,
        }


@bp.get("/")
def index():
    weeks = db.session.scalars(
        select(Week)
        .order_by(Week.number.desc())
        .options(joinedload(Week.drafts).joinedload(Draft.attempts))
    ).unique().all()
    notes = db.session.scalars(
        select(Notification).order_by(Notification.created_at.desc()).limit(30)
    ).all()
    hour, minute, zone = checkin_schedule()
    return render_template(
        "index.html",
        weeks=weeks,
        notes=notes,
        thumbs={week.id: workflow.latest_thumb_attempt(week) for week in weeks},
        next_number=(max(week.number for week in weeks) + 1) if weeks else 1,
        checkin_label=_clock_label(hour, minute, zone),
    )


@bp.post("/weeks")
def create_week():
    try:
        week = workflow.create_week(request.form.get("flower_name", ""))
    except StudioError as exc:
        db.session.rollback()
        flash(str(exc))
        return redirect(url_for("main.index"))
    return redirect(url_for("main.week_detail", week_id=week.id))


@bp.get("/weeks/<int:week_id>")
def week_detail(week_id: int):
    week = _week(week_id)
    return render_template(
        "week.html",
        week=week,
        critique_target=workflow.critique_target(week),
    )


@bp.post("/attempts/<int:attempt_id>/draft")
def new_draft(attempt_id: int):
    attempt = _load_attempt(attempt_id)
    try:
        workflow.new_draft(attempt_id, request.form.get("change", ""))
    except StudioError as exc:
        db.session.rollback()
        flash(str(exc))
    return redirect(url_for("main.week_detail", week_id=attempt.draft.week_id))


@bp.post("/attempts/<int:attempt_id>/retry")
def retry_attempt(attempt_id: int):
    attempt = _load_attempt(attempt_id)
    try:
        workflow.retry_attempt(attempt_id)
    except StudioError as exc:
        db.session.rollback()
        flash(str(exc))
    return redirect(url_for("main.week_detail", week_id=attempt.draft.week_id))


@bp.post("/attempts/<int:attempt_id>/preview")
def make_preview(attempt_id: int):
    return _act(attempt_id, lambda: workflow.make_preview_attempt(attempt_id))


@bp.post("/attempts/<int:attempt_id>/contour")
def add_contour(attempt_id: int):
    return _act(
        attempt_id,
        lambda: workflow.add_contour_attempt(
            attempt_id,
            weight=request.form.get("weight", ""),
            density=request.form.get("density", ""),
            palette=request.form.get("palette", ""),
        ),
    )


@bp.post("/attempts/<int:attempt_id>/contrast")
def add_contrast(attempt_id: int):
    return _act(
        attempt_id,
        lambda: workflow.add_contrast_attempt(attempt_id, strength=request.form.get("strength", "")),
    )


@bp.post("/attempts/<int:attempt_id>/approve")
def approve(attempt_id: int):
    attempt = _load_attempt(attempt_id)
    try:
        workflow.approve(attempt_id)
        flash(
            "Final files are ready. The 24×36 JPEG is an upscale to print size, "
            "not a native 300 dpi capture. The frame copy is 1440×2560 with no crop."
        )
    except StudioError as exc:
        db.session.rollback()
        flash(str(exc))
    return redirect(url_for("main.week_detail", week_id=attempt.draft.week_id))


@bp.get("/attempts/<int:attempt_id>/thumb")
def attempt_thumb(attempt_id: int):
    attempt = db.session.get(Attempt, attempt_id)
    if attempt is None:
        abort(404)
    return _send(attempt.thumb_relpath, download=False)


@bp.get("/attempts/<int:attempt_id>/file")
def attempt_file(attempt_id: int):
    attempt = db.session.get(Attempt, attempt_id)
    if attempt is None:
        abort(404)
    draft = attempt.draft
    week = draft.week
    name = download_name(
        week.flower_name,
        week.number,
        draft.number,
        attempt.number,
        attempt.role,
        attempt.suffix,
    )
    return _send(attempt.relpath, download=True, download_name=name)


@bp.post("/weeks/<int:week_id>/chat")
def chat(week_id: int):
    _week(week_id)
    try:
        workflow.critique(week_id, request.form.get("question", ""))
    except StudioError as exc:
        db.session.rollback()
        flash(str(exc))
    return redirect(url_for("main.week_detail", week_id=week_id))


@bp.post("/checkin")
def run_checkin():
    record_checkins()
    flash("Check-in notes are on this page.")
    return redirect(url_for("main.index"))


@bp.get("/settings")
def settings():
    hour, minute, zone = checkin_schedule()
    return render_template(
        "settings.html",
        style_prompt=style_prompt(),
        checkin_hour=hour,
        checkin_minute=minute,
        checkin_timezone=zone,
        providers=provider_labels(),
    )


@bp.post("/settings")
def save_settings():
    try:
        save_studio_settings(
            style=request.form.get("style_prompt", ""),
            hour=request.form.get("checkin_hour", ""),
            minute=request.form.get("checkin_minute", ""),
            timezone_name=request.form.get("checkin_timezone", ""),
        )
        install_checkin_job(current_app._get_current_object())
    except StudioError as exc:
        db.session.rollback()
        flash(str(exc))
        return redirect(url_for("main.settings"))
    flash("Settings saved.")
    return redirect(url_for("main.settings"))


@bp.get("/favicon.ico")
def favicon():
    return Response(status=204)


def _act(attempt_id: int, action):
    attempt = _load_attempt(attempt_id)
    try:
        action()
    except StudioError as exc:
        db.session.rollback()
        flash(str(exc))
    return redirect(url_for("main.week_detail", week_id=attempt.draft.week_id))


def _week(week_id: int) -> Week:
    week = db.session.execute(
        select(Week)
        .where(Week.id == week_id)
        .options(
            joinedload(Week.drafts).joinedload(Draft.attempts),
            joinedload(Week.messages),
        )
    ).unique().scalar_one_or_none()
    if week is None:
        abort(404)
    return week


def _load_attempt(attempt_id: int) -> Attempt:
    attempt = db.session.scalar(
        select(Attempt)
        .where(Attempt.id == attempt_id)
        .options(joinedload(Attempt.draft))
    )
    if attempt is None:
        abort(404)
    return attempt


def _send(relpath: str, *, download: bool, download_name: str | None = None):
    try:
        path = safe_path(relpath)
    except ValueError:
        abort(404)
    if not path.is_file():
        abort(404)
    return send_file(path, as_attachment=download, download_name=download_name)


def _clock_label(hour: int, minute: int, zone: str) -> str:
    suffix = "AM" if hour < 12 else "PM"
    hour12 = hour % 12 or 12
    return f"{hour12}:{minute:02d} {suffix} {zone}"
