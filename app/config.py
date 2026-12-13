"""Environment-backed configuration. Secrets stay in the environment."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

DEFAULT_STYLE_PROMPT = (
    "expressive thick impasto, bold dark contour lines around flowers "
    "in the spirit of Toulouse-Lautrec, energetic gestural backgrounds, "
    "saturated complementary color (Fauvist, Vlaminck), controlled deliberate "
    "strokes with a slight hand tremor and imperfection, never slick or AI-looking"
)


def _data_dir() -> Path:
    raw = os.environ.get("DATA_DIR", "").strip()
    if raw:
        return Path(raw).expanduser().resolve()
    return (ROOT / "data").resolve()


_DATA = _data_dir()


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY") or "local-dev-only"
    DATA_DIR = str(_DATA)
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL") or f"sqlite:///{_DATA / 'studio.db'}"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SCHEDULER_ENABLED = True
    JSON_SORT_KEYS = False
