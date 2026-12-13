"""Side-strip extension used by the 2:3 preview and the print fallback."""

from __future__ import annotations

from PIL import Image, ImageEnhance, ImageFilter


def extend_sides(
    image: Image.Image,
    *,
    left: int,
    right: int,
    band: int = 12,
    blur: float = 14,
    brightness: float = 0.85,
) -> Image.Image:
    """Pad left and right.

    Each strip is the outer `band` pixels of that edge, stretched to the pad
    width, then Gaussian-blurred and darkened. The center painting is pasted
    back on top, so it stays sharp.
    """
    if left < 0 or right < 0:
        raise ValueError("Padding must be zero or positive.")
    base = image.convert("RGB")
    width, height = base.size
    if left == 0 and right == 0:
        return base
    band = max(1, min(band, width))
    canvas = Image.new("RGB", (width + left + right, height))
    if left:
        strip = _finish_strip(base.crop((0, 0, band, height)), left, height, blur, brightness)
        canvas.paste(strip, (0, 0))
    canvas.paste(base, (left, 0))
    if right:
        strip = _finish_strip(
            base.crop((width - band, 0, width, height)),
            right,
            height,
            blur,
            brightness,
        )
        canvas.paste(strip, (left + width, 0))
    return canvas


def _finish_strip(
    band_image: Image.Image,
    width: int,
    height: int,
    blur: float,
    brightness: float,
) -> Image.Image:
    strip = band_image.resize((width, height), Image.Resampling.BILINEAR)
    if blur:
        strip = strip.filter(ImageFilter.GaussianBlur(radius=blur))
    if brightness != 1:
        strip = ImageEnhance.Brightness(strip).enhance(brightness)
    return strip
