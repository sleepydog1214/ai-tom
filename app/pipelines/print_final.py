"""24×36 inch print at 300 dpi.

The file is an upscale. A 9:16 painting is outpainted to 2:3, the original
center is composited back, then the canvas is enlarged in LANCZOS stages.
"""

from __future__ import annotations

import numpy as np
from PIL import Image, ImageFilter

from app.pipelines.extend import extend_sides
from app.pipelines.geometry import crop_to_aspect

PORTRAIT_SIZE = (720, 1280)
CANVAS_SIZE = (853, 1280)
PAD_LEFT = 66
PAD_RIGHT = 67
FEATHER = 36
PRINT_STAGES = ((1600, 2400), (3200, 4800), (7200, 10800))
PRINT_SIZE = PRINT_STAGES[-1]
PRINT_DPI = (300, 300)
PRINT_UNSHARP = ImageFilter.UnsharpMask(radius=1.5, percent=120, threshold=2)


def make_print_final(source: Image.Image, outpainted: Image.Image | None = None) -> Image.Image:
    """Return a 7200×10800 RGB image ready to save as the print JPEG."""
    canvas, _offset = compose_print_canvas(source, outpainted)
    return upscale_print(canvas)


def compose_print_canvas(
    source: Image.Image,
    outpainted: Image.Image | None = None,
) -> tuple[Image.Image, int]:
    """Fit the painting on an 853×1280 (2:3) canvas and restore its center.

    When `outpainted` is missing, the sides are the same blurred edge extension
    as the preview. The original 720×1280 painting is aligned with template
    matching and composited with a 36 px smoothstep feather.
    """
    portrait = _portrait(source)
    if outpainted is None:
        canvas = extend_sides(
            portrait,
            left=PAD_LEFT,
            right=PAD_RIGHT,
            band=12,
            blur=14,
            brightness=0.85,
        )
    else:
        canvas = outpainted.convert("RGB")
        if canvas.size != CANVAS_SIZE:
            canvas = canvas.resize(CANVAS_SIZE, Image.Resampling.LANCZOS)
    offset = match_x_offset(canvas, portrait)
    merged = _feather_composite(canvas, portrait, offset, FEATHER)
    return merged, offset


def upscale_print(canvas: Image.Image) -> Image.Image:
    """LANCZOS stages 1600×2400 → 3200×4800 → 7200×10800, UnsharpMask at each stage."""
    current = canvas.convert("RGB")
    for size in PRINT_STAGES:
        current = current.resize(size, Image.Resampling.LANCZOS)
        current = current.filter(PRINT_UNSHARP)
    if current.size != PRINT_SIZE:
        raise RuntimeError(f"Print is {current.size}, expected {PRINT_SIZE}.")
    return current


def match_x_offset(canvas: Image.Image, patch: Image.Image) -> int:
    """Horizontal offset of `patch` inside a same-height canvas."""
    if canvas.height != patch.height:
        raise ValueError("Template match expects the patch and canvas to share a height.")
    if patch.width > canvas.width:
        raise ValueError("The painting is wider than the print canvas.")
    canvas_l = np.asarray(canvas.convert("L"), dtype=np.float32)
    patch_l = np.asarray(patch.convert("L"), dtype=np.float32)
    max_x = canvas_l.shape[1] - patch_l.shape[1]
    if max_x == 0:
        return 0
    coarse = _best_offset(canvas_l[::2, ::2], patch_l[::2, ::2])
    guess = coarse * 2
    return _best_offset(canvas_l, patch_l, max(0, guess - 6), min(max_x, guess + 6))


def _best_offset(canvas: np.ndarray, patch: np.ndarray, x0: int = 0, x1: int | None = None) -> int:
    max_x = canvas.shape[1] - patch.shape[1]
    if x1 is None:
        x1 = max_x
    x0 = max(0, x0)
    x1 = min(max_x, x1)
    patch0 = patch - float(patch.mean())
    pnorm = float(np.linalg.norm(patch0)) + 1e-6
    flat = patch0.ravel()
    best_x = x0
    best = -1e18
    width = patch.shape[1]
    for x in range(x0, x1 + 1):
        window = canvas[:, x : x + width]
        window0 = window - float(window.mean())
        score = float(np.dot(window0.ravel(), flat) / ((float(np.linalg.norm(window0)) + 1e-6) * pnorm))
        if score > best:
            best = score
            best_x = x
    return best_x


def _portrait(source: Image.Image) -> Image.Image:
    if source.size == PORTRAIT_SIZE and source.mode == "RGB":
        return source
    fitted = crop_to_aspect(source, 9, 16)
    if fitted.size == PORTRAIT_SIZE:
        return fitted
    return fitted.resize(PORTRAIT_SIZE, Image.Resampling.LANCZOS)


def _smoothstep(t: np.ndarray) -> np.ndarray:
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _feather_composite(canvas: Image.Image, portrait: Image.Image, x: int, feather: int) -> Image.Image:
    base = np.array(canvas.convert("RGB"), copy=True)
    original = np.asarray(portrait.convert("RGB"))
    height, width = original.shape[:2]
    max_x = base.shape[1] - width
    x = int(np.clip(x, 0, max(0, max_x)))
    yy, xx = np.mgrid[0:height, 0:width]
    dist = np.minimum(np.minimum(xx, width - 1 - xx), np.minimum(yy, height - 1 - yy)).astype(np.float32)
    alpha = _smoothstep(dist / float(feather))
    region = base[:, x : x + width].astype(np.float32)
    blended = original.astype(np.float32) * alpha[..., None] + region * (1.0 - alpha[..., None])
    merged = np.clip(blended, 0, 255).astype(np.uint8)
    exact = alpha >= 1.0 - 1e-6
    merged[exact] = original[exact]
    base[:, x : x + width] = merged
    return Image.fromarray(base)
