"""SQLite metadata. Image files live under data/ and are never overwritten."""

from __future__ import annotations

from datetime import datetime, timezone

from app.extensions import db


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Week(db.Model):
    __tablename__ = "weeks"

    id = db.Column(db.Integer, primary_key=True)
    number = db.Column(db.Integer, unique=True, nullable=False)
    flower_name = db.Column(db.String(120), nullable=False)
    # active weeks receive the daily check-in. resting weeks are kept in full.
    status = db.Column(db.String(32), nullable=False, default="active")
    approved_attempt_id = db.Column(db.Integer, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    approved_at = db.Column(db.DateTime(timezone=True), nullable=True)

    drafts = db.relationship(
        "Draft",
        back_populates="week",
        order_by="Draft.number",
        cascade="all, delete-orphan",
    )
    messages = db.relationship(
        "ChatMessage",
        back_populates="week",
        order_by="ChatMessage.created_at",
        cascade="all, delete-orphan",
    )
    notifications = db.relationship(
        "Notification",
        back_populates="week",
        cascade="all, delete-orphan",
    )

    @property
    def approved(self) -> bool:
        return self.approved_attempt_id is not None

    @property
    def phase_label(self) -> str:
        if self.status == "resting":
            return "Resting"
        if self.approved:
            return "Approved"
        return "In progress"


class Draft(db.Model):
    __tablename__ = "drafts"

    id = db.Column(db.Integer, primary_key=True)
    week_id = db.Column(db.Integer, db.ForeignKey("weeks.id"), nullable=False, index=True)
    number = db.Column(db.Integer, nullable=False)
    change_text = db.Column(db.Text, nullable=False, default="")
    # The painting the change was applied to. Empty for draft 1.
    parent_attempt_id = db.Column(db.Integer, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    week = db.relationship("Week", back_populates="drafts")
    attempts = db.relationship(
        "Attempt",
        back_populates="draft",
        order_by="Attempt.number",
        cascade="all, delete-orphan",
    )

    __table_args__ = (db.UniqueConstraint("week_id", "number", name="uq_draft_week_number"),)


class Attempt(db.Model):
    __tablename__ = "attempts"

    id = db.Column(db.Integer, primary_key=True)
    draft_id = db.Column(db.Integer, db.ForeignKey("drafts.id"), nullable=False, index=True)
    number = db.Column(db.Integer, nullable=False)
    # source, preview, contour, contrast, print, frame
    role = db.Column(db.String(32), nullable=False)
    parent_attempt_id = db.Column(db.Integer, nullable=True)
    relpath = db.Column(db.String(300), nullable=False)
    thumb_relpath = db.Column(db.String(300), nullable=False)
    width = db.Column(db.Integer, nullable=False)
    height = db.Column(db.Integer, nullable=False)
    params_json = db.Column(db.Text, nullable=False, default="{}")
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    draft = db.relationship("Draft", back_populates="attempts")

    __table_args__ = (db.UniqueConstraint("draft_id", "number", name="uq_attempt_draft_number"),)

    @property
    def suffix(self) -> str:
        return self.relpath.rsplit(".", 1)[-1]


class ChatMessage(db.Model):
    __tablename__ = "chat_messages"

    id = db.Column(db.Integer, primary_key=True)
    week_id = db.Column(db.Integer, db.ForeignKey("weeks.id"), nullable=False, index=True)
    role = db.Column(db.String(16), nullable=False)  # user, assistant
    content = db.Column(db.Text, nullable=False)
    attempt_id = db.Column(db.Integer, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    week = db.relationship("Week", back_populates="messages")


class Notification(db.Model):
    __tablename__ = "notifications"

    id = db.Column(db.Integer, primary_key=True)
    week_id = db.Column(db.Integer, db.ForeignKey("weeks.id"), nullable=True, index=True)
    body = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    week = db.relationship("Week", back_populates="notifications")


class Setting(db.Model):
    __tablename__ = "settings"

    key = db.Column(db.String(80), primary_key=True)
    value = db.Column(db.Text, nullable=False)
