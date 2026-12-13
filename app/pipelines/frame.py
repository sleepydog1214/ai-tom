"""SwitchBot AI Art Frame 2 copy: 31.5 inch portrait, 1440×2560, no crop."""

from __future__ import annotations

from PIL import Image, ImageFilter

FRAME_SIZE = (1440, 2560)
FRAME_UNSHARP = ImageFilter.UnsharpMask(radius=1.0, percent=50, threshold=3)


def frame_stage_sizes(
    src_w: int,
    src_h: int,
    target: tuple[int, int] = FRAME_SIZE,
) -> list[tuple[int, int]]:
    """Even LANCZOS steps up to the frame size. No step is larger than the target."""
    if src_w < 1 or src_h < 1:
        raise ValueError("The image is empty.")
    tw, th = target
    scale = max(tw / src_w, th / src_h)
    if scale <= 1:
        return [(tw, th)]
    steps = 1
    while scale ** (1 / steps) > 2:
        steps += 1
    if scale >= 1.5 and steps < 2:
        steps = 2
    sizes: list[tuple[int, int]] = []
    for index in range(1, steps + 1):
        if index == steps:
            sizes.append((tw, th))
            continue
        factor = scale ** (index / steps)
        sizes.append((max(1, int(round(src_w * factor))), max(1, int(round(src_h * factor)))))
    return sizes


def make_frame_copy(image: Image.Image) -> Image.Image:
    """Scale the full 9:16 image to 1440×2560. Nothing is cropped.

    Intermediate sizes are LANCZOS resizes, each followed by a light UnsharpMask.
    """
    current = image.convert("RGB")
    for size in frame_stage_sizes(current.width, current.height):
        current = current.resize(size, Image.Resampling.LANCZOS)
        current = current.filter(FRAME_UNSHARP)
    if current.size != FRAME_SIZE:
        raise RuntimeError(f"Frame copy is {current.size}, expected {FRAME_SIZE}.")
    return current
