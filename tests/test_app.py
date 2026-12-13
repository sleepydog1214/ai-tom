"""The studio runs on the dummy providers: weeks, drafts, pipelines, critique, check-in."""

from __future__ import annotations

import pytest

from app import create_app
from app.extensions import db
from app.models import Attempt


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("IMAGE_PROVIDER", "dummy")
    monkeypatch.setenv("CHAT_PROVIDER", "dummy")
    monkeypatch.delenv("IMAGE_API_KEY", raising=False)
    monkeypatch.delenv("CHAT_API_KEY", raising=False)
    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test",
            "DATA_DIR": str(tmp_path / "data"),
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'studio.db'}",
            "SCHEDULER_ENABLED": False,
        }
    )
    return app.test_client()


def test_week_keeps_every_draft_and_attempt(client):
    home = client.get("/")
    assert home.status_code == 200
    assert b"Start week 1" in home.data

    opened = client.post("/weeks", data={"flower_name": "Iris"}, follow_redirects=True)
    assert opened.status_code == 200
    assert b"Week 1" in opened.data
    assert b"Iris" in opened.data
    assert b"Draft 1" in opened.data
    assert b"Generated painting" in opened.data

    preview = client.post("/attempts/1/preview", follow_redirects=True)
    assert b"2:3 preview" in preview.data
    assert b"768" in preview.data

    contour = client.post(
        "/attempts/1/contour",
        data={"palette": "prussian", "weight": "1.2", "density": "0.65"},
        follow_redirects=True,
    )
    assert b"Contour lines" in contour.data
    assert b"Prussian" in contour.data or b"prussian" in contour.data

    contrast = client.post(
        "/attempts/1/contrast",
        data={"strength": "0.75"},
        follow_redirects=True,
    )
    assert b"Contrast" in contrast.data

    draft = client.post(
        "/attempts/1/draft",
        data={"change": "add bold dark contour lines"},
        follow_redirects=True,
    )
    assert b"Draft 2" in draft.data
    assert b"add bold dark contour lines" in draft.data
    assert b"Draft 1" in draft.data

    retry = client.post("/attempts/1/retry", follow_redirects=True)
    assert retry.data.count(b"Generated painting") >= 2

    chat = client.post(
        "/weeks/1/chat",
        data={"question": "Does the flower separate from the ground?"},
        follow_redirects=True,
    )
    assert b"Dummy critique" in chat.data
    assert b"Does the flower separate from the ground?" in chat.data

    thumb = client.get("/attempts/1/thumb")
    assert thumb.status_code == 200
    assert thumb.mimetype == "image/jpeg"
    download = client.get("/attempts/1/file")
    assert download.status_code == 200

    checkin = client.post("/checkin", follow_redirects=True)
    assert b"Week 1" in checkin.data
    assert b"Iris" in checkin.data
    assert b"Still in progress." in checkin.data

    approved = client.post("/attempts/1/approve", follow_redirects=True)
    assert b"not a native 300 dpi capture" in approved.data
    assert b"7200" in approved.data
    assert b"1440" in approved.data
    assert b"Nothing is cropped" in approved.data

    done = client.post("/checkin", follow_redirects=True)
    assert b"Approved as final." in done.data

    with client.application.app_context():
        roles = [row.role for row in db.session.query(Attempt).order_by(Attempt.id)]
    assert roles[0] == "source"
    assert "preview" in roles
    assert "contour" in roles
    assert "contrast" in roles
    assert "print" in roles
    assert "frame" in roles
    assert roles.count("source") >= 2


def test_settings_style_prompt_is_saved(client):
    saved = client.post(
        "/settings",
        data={
            "style_prompt": "TESTSTYLETOKEN thick impasto",
            "checkin_hour": "18",
            "checkin_minute": "0",
            "checkin_timezone": "America/Chicago",
        },
        follow_redirects=True,
    )
    assert b"Settings saved." in saved.data
    assert b"TESTSTYLETOKEN" in saved.data
    page = client.get("/settings")
    assert b"dummy" in page.data

    bad = client.post(
        "/settings",
        data={
            "style_prompt": "still a prompt",
            "checkin_hour": "99",
            "checkin_minute": "0",
            "checkin_timezone": "America/Chicago",
        },
        follow_redirects=True,
    )
    assert b"hour from 0 to 23" in bad.data
