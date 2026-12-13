"""JPEG writers with the quality, dpi, and subsampling the pipelines require."""

from __future__ import annotations

from PIL import Image


def save_jpeg(
    image: Image.Image,
    dest,
    *,
    quality: int,
    dpi: tuple[int, int] | None = None,
    subsampling: int | None = None,
) -> None:
    params: dict = {
        "format": "JPEG",
        "quality": quality,
        "optimize": True,
    }
    if dpi is not None:
        params["dpi"] = dpi
    if subsampling is not None:
        params["subsampling"] = subsampling
    image.convert("RGB").save(dest, **params)


def save_preview_jpeg(image: Image.Image, dest) -> None:
    save_jpeg(image, dest, quality=95)


def save_print_jpeg(image: Image.Image, dest) -> None:
    save_jpeg(image, dest, quality=93, dpi=(300, 300), subsampling=0)


def save_frame_jpeg(image: Image.Image, dest) -> None:
    save_jpeg(image, dest, quality=93, subsampling=0)
