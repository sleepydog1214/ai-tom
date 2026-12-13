"""Shared crop and aspect helpers. The frame copy does not use the crop."""

from __future__ import annotations

from PIL import Image


def crop_to_aspect(image: Image.Image, aspect_w: int, aspect_h: int) -> Image.Image:
    """Center-crop to aspect_w:aspect_h. Images already at that aspect are returned unchanged."""
    rgb = image.convert("RGB")
    width, height = rgb.size
    if width < 1 or height < 1:
        raise ValueError("The image is empty.")
    target_width = height * aspect_w / aspect_h
    if abs(width - target_width) < 1:
        return rgb
    if width > target_width:
        new_width = max(1, int(round(target_width)))
        left = max(0, (width - new_width) // 2)
        return rgb.crop((left, 0, left + new_width, height))
    target_height = width * aspect_h / aspect_w
    new_height = max(1, int(round(target_height)))
    top = max(0, (height - new_height) // 2)
    return rgb.crop((0, top, width, top + new_height))
