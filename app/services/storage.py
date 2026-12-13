"""Image files under data/. Paths are relative and cannot escape that folder."""

from __future__ import annotations

from pathlib import Path

from flask import current_app
from PIL import Image

from app.pipelines.jpeg_io import save_frame_jpeg, save_preview_jpeg, save_print_jpeg


def data_root() -> Path:
    return Path(current_app.config["DATA_DIR"]).resolve()


def safe_path(relpath: str) -> Path:
    root = data_root()
    path = (root / relpath).resolve()
    if not path.is_relative_to(root):
        raise ValueError("unsafe path")
    return path


def attempt_relpaths(week_id: int, draft_number: int, attempt_number: int, suffix: str) -> tuple[str, str]:
    folder = f"images/week_{week_id}/draft_{draft_number}"
    full = f"{folder}/attempt_{attempt_number}.{suffix}"
    thumb = f"{folder}/attempt_{attempt_number}_thumb.jpg"
    return full, thumb


def write_attempt_image(image: Image.Image, relpath: str, role: str) -> None:
    path = safe_path(relpath)
    path.parent.mkdir(parents=True, exist_ok=True)
    rgb = image.convert("RGB")
    if role == "preview":
        save_preview_jpeg(rgb, path)
    elif role == "print":
        save_print_jpeg(rgb, path)
    elif role == "frame":
        save_frame_jpeg(rgb, path)
    else:
        rgb.save(path, format="PNG", optimize=True)


def write_thumb(image: Image.Image, relpath: str, max_side: int = 480) -> None:
    thumb = image.convert("RGB")
    thumb.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
    path = safe_path(relpath)
    path.parent.mkdir(parents=True, exist_ok=True)
    thumb.save(path, format="JPEG", quality=80, optimize=True)


def load_image(relpath: str) -> Image.Image:
    path = safe_path(relpath)
    with Image.open(path) as image:
        return image.convert("RGB")


def download_name(flower: str, week_number: int, draft_number: int, attempt_number: int, role: str, suffix: str) -> str:
    stem = "".join(ch if ch.isalnum() else "-" for ch in flower.lower()).strip("-")
    stem = "-".join(part for part in stem.split("-") if part)[:40] or "flower"
    return f"week-{week_number}-{stem}-draft-{draft_number}-attempt-{attempt_number}-{role}.{suffix}"
