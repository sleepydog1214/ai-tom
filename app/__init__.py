"""Weekly flower-painting studio."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from flask import Flask

from app.config import Config
from app.extensions import db
from app.services.scheduler import start_scheduler
from app.services.settings_store import seed_settings


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)
    Path(app.config["DATA_DIR"]).mkdir(parents=True, exist_ok=True)
    db.init_app(app)
    from app.routes import register

    register(app)
    app.add_template_filter(format_chicago, "chicago")
    with app.app_context():
        db.create_all()
        seed_settings()
    start_scheduler(app)
    return app


def format_chicago(value: datetime | None) -> str:
    if value is None:
        return ""
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    local = value.astimezone(ZoneInfo("America/Chicago"))
    hour = local.strftime("%I").lstrip("0")
    return f"{local.strftime('%b')} {local.day}, {hour}:{local.strftime('%M %p')} CT"
