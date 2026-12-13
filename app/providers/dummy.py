"""Placeholder providers so the studio runs with no API key."""

from __future__ import annotations

import hashlib
import random

import numpy as np
from PIL import Image, ImageDraw

from app.pipelines.contours import add_contours
from app.pipelines.contrast import adjust_contrast
from app.pipelines.extend import extend_sides
from app.providers.base import ChatProvider, ImageProvider


class DummyImageProvider(ImageProvider):
    """Painterly noise, local edits, and a blurred side extension.

    An edit that mentions contour or contrast runs that pipeline so a week can
    be rehearsed with no key. Anything else gets a small color wash. Outpaint
    extends the sides and shifts the painting a few pixels so print alignment
    has a real offset to find.
    """

    name = "dummy"

    def generate(self, prompt: str, *, width: int, height: int) -> Image.Image:
        seed = _mix(prompt, random.randrange(2**31))
        return _painterly(width, height, seed)

    def edit(self, image: Image.Image, instruction: str, *, width: int, height: int) -> Image.Image:
        fitted = image.convert("RGB")
        if fitted.size != (width, height):
            fitted = fitted.resize((width, height), Image.Resampling.LANCZOS)
        text = instruction.lower()
        seed = _mix(instruction, random.randrange(2**31))
        if any(word in text for word in ("contour", "line", "ink", "outline")):
            return add_contours(
                fitted,
                weight=1.3,
                density=0.7,
                palette=_palette_hint(text),
                seed=seed,
            )
        if "contrast" in text:
            return adjust_contrast(fitted, 0.8)
        return _wash(fitted, seed)

    def outpaint(
        self,
        image: Image.Image,
        *,
        target_width: int,
        target_height: int,
        prompt: str,
    ) -> Image.Image:
        del prompt
        portrait = image.convert("RGB")
        new_width = max(1, int(round(portrait.width * (target_height / portrait.height))))
        if portrait.height != target_height:
            portrait = portrait.resize((new_width, target_height), Image.Resampling.LANCZOS)
        if portrait.width >= target_width:
            return portrait.resize((target_width, target_height), Image.Resampling.LANCZOS)
        extra = target_width - portrait.width
        # A few pixels off center so template matching is doing real work.
        left = min(extra, max(0, extra // 2 + 6))
        right = extra - left
        return extend_sides(portrait, left=left, right=right, band=12, blur=14, brightness=0.85)


class DummyChatProvider(ChatProvider):
    name = "dummy"

    def critique(self, *, question: str, image: Image.Image | None, context: str) -> str:
        attached = "I am looking at the preview you attached. " if image is not None else ""
        snippet = " ".join(question.split())
        if len(snippet) > 240:
            snippet = snippet[:237] + "..."
        where = f"{context} " if context else ""
        return (
            f"Dummy critique (no chat API key). {where}{attached}"
            f"About “{snippet}”: the flower needs a firmer dark contour where it meets "
            "the ground, and the ground can stay loose. Make that the only change, then stop."
        )


def _mix(text: str, salt: int) -> int:
    digest = hashlib.sha256(f"{salt}:{text}".encode()).hexdigest()
    return int(digest[:8], 16)


def _palette_hint(text: str) -> str:
    if "prussian" in text or "blue-black" in text or "blue black" in text:
        return "prussian"
    if "umber" in text:
        return "umber"
    if "primary" in text:
        return "primary"
    return "charcoal"


def _painterly(width: int, height: int, seed: int) -> Image.Image:
    rng = np.random.default_rng(seed)
    cell = 28
    small_h = height // cell + 2
    small_w = width // cell + 2
    field = rng.random((small_h, small_w, 3))
    hue = float(rng.random())
    # Two complementary masses: a ground and a flower color.
    ground = np.array([0.45 + 0.4 * hue, 0.28 + 0.2 * field[..., 1].mean(), 0.22], dtype=np.float32)
    flower = np.array([0.15 + 0.7 * (1 - hue), 0.55, 0.2 + 0.5 * hue], dtype=np.float32)
    field = field * 0.55 + ground * 0.45
    image = Image.fromarray((np.clip(field, 0, 1) * 255).astype(np.uint8))
    image = image.resize((width, height), Image.Resampling.BICUBIC)
    arr = np.asarray(image).astype(np.float32)
    arr += rng.normal(0, 14, arr.shape)
    image = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    draw = ImageDraw.Draw(image)
    cx = width // 2 + int(rng.integers(-width // 30, width // 30))
    cy = int(height * 0.42)
    radius = max(8, width // 5)
    petal = tuple(int(c * 255) for c in flower)
    ink = (28, 24, 26)
    for i in range(11):
        angle = i * np.pi * 2 / 11 + float(rng.normal(0, 0.08))
        ox = cx + int(np.cos(angle) * radius * 0.72)
        oy = cy + int(np.sin(angle) * radius * 0.9)
        rw = int(radius * float(rng.uniform(0.42, 0.62)))
        rh = int(radius * float(rng.uniform(0.5, 0.75)))
        draw.ellipse((ox - rw, oy - rh, ox + rw, oy + rh), fill=petal)
    draw.ellipse(
        (cx - radius, cy - int(radius * 1.05), cx + radius, cy + int(radius * 1.05)),
        outline=ink,
        width=max(3, width // 90),
    )
    stem_w = max(4, width // 70)
    draw.line(
        (cx, cy + radius, cx + width // 18, height - 4),
        fill=(24, 72, 38),
        width=stem_w,
    )
    return image


def _wash(image: Image.Image, seed: int) -> Image.Image:
    rng = np.random.default_rng(seed)
    arr = np.asarray(image.convert("RGB")).astype(np.float32)
    shift = float(rng.integers(-28, 29))
    channel = int(rng.integers(0, 3))
    arr[..., channel] = np.clip(arr[..., channel] + shift, 0, 255)
    out = Image.fromarray(arr.astype(np.uint8))
    draw = ImageDraw.Draw(out)
    width, height = out.size
    y = int(rng.integers(height // 5, 4 * height // 5))
    color = tuple(int(v) for v in rng.integers(20, 80, size=3))
    draw.arc(
        (width // 8, y - height // 10, 7 * width // 8, y + height // 10),
        start=200,
        end=340,
        fill=color,
        width=max(2, width // 120),
    )
    return out
