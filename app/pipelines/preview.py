"""2:3 portrait preview from a 9:16 painting."""

from __future__ import annotations

from PIL import Image

from app.pipelines.extend import extend_sides
from app.pipelines.geometry import crop_to_aspect

PORTRAIT_SIZE = (720, 1280)
PAD_LEFT = 66
PAD_RIGHT = 67
PADDED_SIZE = (853, 1280)  # 720 + 66 + 67
PREVIEW_SIZE = (768, 1152)
EDGE_BAND = 12
EDGE_BLUR = 14
EDGE_BRIGHTNESS = 0.85


def make_preview(image: Image.Image) -> Image.Image:
    """Build a 768×1152 preview.

    The 9:16 image is resized to 720×1280 and padded to 853 wide (66 px left,
    67 px right). Each side strip is the stretched 12 px edge band, blurred
    with GaussianBlur(14) and set to brightness 0.85. The center painting is
    not blurred. The padded canvas is then resized to 768×1152 with LANCZOS.
    """
    portrait = crop_to_aspect(image, 9, 16).resize(PORTRAIT_SIZE, Image.Resampling.LANCZOS)
    padded = extend_sides(
        portrait,
        left=PAD_LEFT,
        right=PAD_RIGHT,
        band=EDGE_BAND,
        blur=EDGE_BLUR,
        brightness=EDGE_BRIGHTNESS,
    )
    if padded.size != PADDED_SIZE:
        raise RuntimeError(f"Preview pad is {padded.size}, expected {PADDED_SIZE}.")
    return padded.resize(PREVIEW_SIZE, Image.Resampling.LANCZOS)
