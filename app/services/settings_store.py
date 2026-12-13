"""Editable studio settings stored in SQLite. API keys stay in the environment."""

from __future__ import annotations

import os
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.config import DEFAULT_STYLE_PROMPT
from app.extensions import db
from app.models import Setting
from app.providers.base import StudioError


def seed_settings() -> None:
    defaults = {
        "style_prompt": DEFAULT_STYLE_PROMPT,
        "checkin_hour": os.environ.get("CHECKIN_HOUR", "18").strip() or "18",
        "checkin_minute": os.environ.get("CHECKIN_MINUTE", "0").strip() or "0",
        "checkin_timezone": os.environ.get("CHECKIN_TIMEZONE", "America/Chicago").strip()
        or "America/Chicago",
    }
    for key, value in defaults.items():
        if db.session.get(Setting, key) is None:
            db.session.add(Setting(key=key, value=value))
    db.session.commit()


def get_setting(key: str) -> str:
    row = db.session.get(Setting, key)
    if row is None:
        raise KeyError(key)
    return row.value


def style_prompt() -> str:
    return get_setting("style_prompt").strip() or DEFAULT_STYLE_PROMPT


def checkin_schedule() -> tuple[int, int, str]:
    hour = int(get_setting("checkin_hour"))
    minute = int(get_setting("checkin_minute"))
    timezone_name = get_setting("checkin_timezone")
    return hour, minute, timezone_name


def save_studio_settings(*, style: str, hour: str, minute: str, timezone_name: str) -> None:
    text = style.strip()
    if not text:
        raise StudioError("The style prompt needs some text.")
    if len(text) > 2000:
        raise StudioError("Keep the style prompt under 2000 characters.")
    try:
        hour_i = int(hour)
        minute_i = int(minute)
    except ValueError as exc:
        raise StudioError("Use a whole hour and minute for the check-in.") from exc
    if not 0 <= hour_i <= 23 or not 0 <= minute_i <= 59:
        raise StudioError("The check-in time needs an hour from 0 to 23 and a minute from 0 to 59.")
    zone = timezone_name.strip() or "America/Chicago"
    try:
        ZoneInfo(zone)
    except ZoneInfoNotFoundError as exc:
        raise StudioError("That timezone was not recognized. Try America/Chicago.") from exc
    _put("style_prompt", text)
    _put("checkin_hour", str(hour_i))
    _put("checkin_minute", str(minute_i))
    _put("checkin_timezone", zone)
    db.session.commit()


def _put(key: str, value: str) -> None:
    row = db.session.get(Setting, key)
    if row is None:
        db.session.add(Setting(key=key, value=value))
    else:
        row.value = value
