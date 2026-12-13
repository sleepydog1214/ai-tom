"""Week, draft, and attempt operations. Files are added, never replaced."""

from __future__ import annotations

import json
import random

from PIL import Image
from sqlalchemy import func, select

from app.extensions import db
from app.models import Attempt, ChatMessage, Draft, Week, utcnow
from app.options import (
    CONTRAST_STRENGTHS,
    CONTOUR_DENSITIES,
    CONTOUR_PALETTES,
    CONTOUR_WEIGHTS,
    PAINTING_ROLES,
    choice_map,
)
from app.pipelines.contours import add_contours
from app.pipelines.contrast import adjust_contrast
from app.pipelines.frame import make_frame_copy
from app.pipelines.geometry import crop_to_aspect
from app.pipelines.preview import make_preview
from app.pipelines.print_final import CANVAS_SIZE, make_print_final
from app.providers import build_chat_provider, build_image_provider, image_request_size
from app.providers.base import ProviderError, StudioError
from app.services.prompts import edit_prompt, generation_prompt, outpaint_prompt
from app.services.settings_store import style_prompt
from app.services.storage import attempt_relpaths, load_image, write_attempt_image, write_thumb

_PALETTES = choice_map(CONTOUR_PALETTES)
_WEIGHTS = choice_map(CONTOUR_WEIGHTS)
_DENSITIES = choice_map(CONTOUR_DENSITIES)
_STRENGTHS = choice_map(CONTRAST_STRENGTHS)


def create_week(flower_name: str) -> Week:
    name = _clean_name(flower_name)
    number = (db.session.scalar(select(func.max(Week.number))) or 0) + 1
    week = Week(number=number, flower_name=name, status="active")
    db.session.add(week)
    db.session.flush()
    draft = Draft(week_id=week.id, number=1, change_text="", parent_attempt_id=None)
    db.session.add(draft)
    db.session.flush()
    _rest_approved_predecessors(week)
    style = style_prompt()
    prompt = generation_prompt(name, style)
    width, height = image_request_size()
    try:
        image = build_image_provider().generate(prompt, width=width, height=height)
    except ProviderError:
        db.session.rollback()
        raise
    image = _as_master(image)
    _store_attempt(
        draft,
        role="source",
        image=image,
        parent_attempt_id=None,
        params={"prompt": prompt, "provider": build_image_provider().name, "width": width, "height": height},
    )
    db.session.commit()
    return week


def retry_attempt(attempt_id: int) -> Attempt:
    attempt = _attempt(attempt_id)
    if attempt.role != "source":
        raise StudioError("Another attempt is available on a generated painting.")
    draft = attempt.draft
    week = draft.week
    style = style_prompt()
    width, height = image_request_size()
    provider = build_image_provider()
    try:
        if draft.number == 1 or draft.parent_attempt_id is None:
            prompt = generation_prompt(week.flower_name, style)
            image = provider.generate(prompt, width=width, height=height)
            params = {"prompt": prompt, "provider": provider.name}
        else:
            parent = db.session.get(Attempt, draft.parent_attempt_id)
            if parent is None:
                raise StudioError("The painting this draft started from is missing.")
            prompt = edit_prompt(draft.change_text, style)
            image = provider.edit(load_image(parent.relpath), prompt, width=width, height=height)
            params = {"prompt": prompt, "provider": provider.name, "change": draft.change_text}
    except ProviderError:
        db.session.rollback()
        raise
    stored = _store_attempt(
        draft,
        role="source",
        image=_as_master(image),
        parent_attempt_id=draft.parent_attempt_id,
        params=params,
    )
    db.session.commit()
    return stored


def new_draft(attempt_id: int, change: str) -> Attempt:
    text = change.strip()
    if not text:
        raise StudioError("Describe the one change you want.")
    if len(text) > 500:
        raise StudioError("Keep the change to 500 characters or fewer. One change at a time.")
    parent = _painting(attempt_id)
    week = parent.draft.week
    number = (db.session.scalar(select(func.max(Draft.number)).where(Draft.week_id == week.id)) or 0) + 1
    draft = Draft(
        week_id=week.id,
        number=number,
        change_text=text,
        parent_attempt_id=parent.id,
    )
    db.session.add(draft)
    db.session.flush()
    style = style_prompt()
    prompt = edit_prompt(text, style)
    width, height = image_request_size()
    provider = build_image_provider()
    try:
        image = provider.edit(load_image(parent.relpath), prompt, width=width, height=height)
    except ProviderError:
        db.session.rollback()
        raise
    stored = _store_attempt(
        draft,
        role="source",
        image=_as_master(image),
        parent_attempt_id=parent.id,
        params={"prompt": prompt, "provider": provider.name, "change": text},
    )
    db.session.commit()
    return stored


def make_preview_attempt(attempt_id: int) -> Attempt:
    parent = _painting(attempt_id)
    image = make_preview(load_image(parent.relpath))
    stored = _store_attempt(
        parent.draft,
        role="preview",
        image=image,
        parent_attempt_id=parent.id,
        params={"from": parent.id, "size": list(image.size)},
    )
    db.session.commit()
    return stored


def add_contour_attempt(attempt_id: int, *, weight: str, density: str, palette: str) -> Attempt:
    if weight not in _WEIGHTS or density not in _DENSITIES or palette not in _PALETTES:
        raise StudioError("Choose a weight, a density, and an ink.")
    parent = _painting(attempt_id)
    seed = random.randrange(2**31)
    image = add_contours(
        load_image(parent.relpath),
        weight=float(weight),
        density=float(density),
        palette=palette,
        seed=seed,
    )
    stored = _store_attempt(
        parent.draft,
        role="contour",
        image=image,
        parent_attempt_id=parent.id,
        params={
            "from": parent.id,
            "weight": weight,
            "weight_label": _WEIGHTS[weight],
            "density": density,
            "density_label": _DENSITIES[density],
            "palette": palette,
            "palette_label": _PALETTES[palette],
            "seed": seed,
        },
    )
    db.session.commit()
    return stored


def add_contrast_attempt(attempt_id: int, *, strength: str) -> Attempt:
    if strength not in _STRENGTHS:
        raise StudioError("Choose a contrast strength.")
    parent = _painting(attempt_id)
    image = adjust_contrast(load_image(parent.relpath), float(strength))
    stored = _store_attempt(
        parent.draft,
        role="contrast",
        image=image,
        parent_attempt_id=parent.id,
        params={"from": parent.id, "strength": strength, "strength_label": _STRENGTHS[strength]},
    )
    db.session.commit()
    return stored


def approve(attempt_id: int) -> tuple[Attempt, Attempt]:
    """Make the 24×36 print and the frame copy. Both are new attempts."""
    parent = _painting(attempt_id)
    source = load_image(parent.relpath)
    week = parent.draft.week
    style = style_prompt()
    prompt = outpaint_prompt(week.flower_name, style)
    outpainted = _try_outpaint(source, prompt)
    print_image = make_print_final(source, outpainted)
    frame_image = make_frame_copy(source)
    print_attempt = _store_attempt(
        parent.draft,
        role="print",
        image=print_image,
        parent_attempt_id=parent.id,
        params={
            "from": parent.id,
            "upscale": True,
            "inches": "24x36",
            "dpi": 300,
            "size": [7200, 10800],
            "note": "Upscale to print size, not a native 300 dpi capture.",
            "outpaint": "provider" if outpainted is not None else "edge-extension",
        },
    )
    frame_attempt = _store_attempt(
        parent.draft,
        role="frame",
        image=frame_image,
        parent_attempt_id=parent.id,
        params={
            "from": parent.id,
            "device": "SwitchBot AI Art Frame 2",
            "size": [1440, 2560],
            "crop": False,
        },
    )
    week.approved_attempt_id = parent.id
    week.approved_at = utcnow()
    db.session.commit()
    return print_attempt, frame_attempt


def critique(week_id: int, question: str) -> ChatMessage:
    text = question.strip()
    if not text:
        raise StudioError("Ask a question about the painting.")
    if len(text) > 1000:
        raise StudioError("Keep the question under 1000 characters.")
    week = db.session.get(Week, week_id)
    if week is None:
        raise StudioError("That week is not in the studio.")
    attached = _critique_image(week)
    context = f"Week {week.number}, {week.flower_name}. {len(week.drafts)} drafts."
    reply = build_chat_provider().critique(
        question=text,
        image=None if attached is None else load_image(attached.relpath),
        context=context,
    )
    attempt_id = None if attached is None else attached.id
    db.session.add(ChatMessage(week_id=week.id, role="user", content=text, attempt_id=attempt_id))
    message = ChatMessage(week_id=week.id, role="assistant", content=reply, attempt_id=attempt_id)
    db.session.add(message)
    db.session.commit()
    return message


def latest_thumb_attempt(week: Week) -> Attempt | None:
    portraits = [
        attempt
        for draft in week.drafts
        for attempt in draft.attempts
        if attempt.role in PAINTING_ROLES
    ]
    if portraits:
        return portraits[-1]
    everything = [attempt for draft in week.drafts for attempt in draft.attempts]
    return everything[-1] if everything else None


def critique_target(week: Week) -> Attempt | None:
    return _critique_image(week)


def _critique_image(week: Week) -> Attempt | None:
    previews = [
        attempt
        for draft in week.drafts
        for attempt in draft.attempts
        if attempt.role == "preview"
    ]
    if previews:
        return previews[-1]
    paintings = [
        attempt
        for draft in week.drafts
        for attempt in draft.attempts
        if attempt.role in PAINTING_ROLES
    ]
    return paintings[-1] if paintings else None


def _try_outpaint(source: Image.Image, prompt: str) -> Image.Image | None:
    provider = build_image_provider()
    try:
        result = provider.outpaint(
            source,
            target_width=CANVAS_SIZE[0],
            target_height=CANVAS_SIZE[1],
            prompt=prompt,
        )
    except ProviderError:
        return None
    if result.width / max(result.height, 1) < 0.62:
        # Still near 9:16, so the call did not widen the canvas.
        return None
    return result


def _clean_name(flower_name: str) -> str:
    name = " ".join(flower_name.split())
    if not name:
        raise StudioError("Name the flower for this week.")
    if len(name) > 120:
        raise StudioError("Use a shorter flower name (120 characters or fewer).")
    return name


def _as_master(image: Image.Image) -> Image.Image:
    """Keep a provider result, cropped to 9:16 when the service returned another aspect."""
    return crop_to_aspect(image, 9, 16)


def _rest_approved_predecessors(current: Week) -> None:
    older = db.session.scalars(
        select(Week).where(Week.status == "active", Week.id != current.id)
    ).all()
    for week in older:
        if week.approved_attempt_id is not None:
            week.status = "resting"


def _attempt(attempt_id: int) -> Attempt:
    attempt = db.session.get(Attempt, attempt_id)
    if attempt is None:
        raise StudioError("That attempt is not in the studio.")
    return attempt


def _painting(attempt_id: int) -> Attempt:
    attempt = _attempt(attempt_id)
    if attempt.role not in PAINTING_ROLES:
        raise StudioError("Start from a painting, a contour version, or a contrast version.")
    return attempt


def _store_attempt(
    draft: Draft,
    *,
    role: str,
    image: Image.Image,
    parent_attempt_id: int | None,
    params: dict,
) -> Attempt:
    number = (db.session.scalar(select(func.max(Attempt.number)).where(Attempt.draft_id == draft.id)) or 0) + 1
    suffix = "jpg" if role in {"preview", "print", "frame"} else "png"
    relpath, thumb_relpath = attempt_relpaths(draft.week_id, draft.number, number, suffix)
    write_attempt_image(image, relpath, role)
    write_thumb(image, thumb_relpath)
    attempt = Attempt(
        draft_id=draft.id,
        number=number,
        role=role,
        parent_attempt_id=parent_attempt_id,
        relpath=relpath,
        thumb_relpath=thumb_relpath,
        width=image.width,
        height=image.height,
        params_json=json.dumps(params, ensure_ascii=False),
    )
    db.session.add(attempt)
    db.session.flush()
    return attempt
