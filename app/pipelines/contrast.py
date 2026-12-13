"""Global S-curve plus local contrast. Strength 0 leaves the image unchanged."""

from __future__ import annotations

import numpy as np
from PIL import Image, ImageFilter


def adjust_contrast(image: Image.Image, strength: float = 0.75) -> Image.Image:
    """Apply an S-curve and a local-contrast boost.

    `strength` is clamped to 0–2. Zero is an identity (within integer rounding).
    """
    amount = float(np.clip(strength, 0.0, 2.0))
    rgb = image.convert("RGB")
    arr = np.asarray(rgb, dtype=np.float32) / 255.0
    delta = arr - 0.5
    # y = 0.5 + delta * (1 + strength * (1 - 4 delta^2)) pushes midtones apart.
    curved = 0.5 + delta * (1.0 + amount * (1.0 - 4.0 * delta * delta))
    curved = np.clip(curved, 0.0, 1.0)
    if amount == 0:
        out = curved
    else:
        blurred = Image.fromarray((curved * 255.0).astype(np.uint8)).filter(
            ImageFilter.GaussianBlur(radius=8)
        )
        blur_arr = np.asarray(blurred, dtype=np.float32) / 255.0
        out = np.clip(curved + (amount * 0.65) * (curved - blur_arr), 0.0, 1.0)
    return Image.fromarray((out * 255.0).astype(np.uint8))
