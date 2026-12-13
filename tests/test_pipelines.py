"""Pipeline contracts: preview padding, contours, contrast, print dpi, frame with no crop."""

from __future__ import annotations

import io

import numpy as np
import pytest
from PIL import Image, ImageDraw

from app.pipelines.contrast import adjust_contrast
from app.pipelines.contours import add_contours
from app.pipelines.frame import FRAME_SIZE, frame_stage_sizes, make_frame_copy
from app.pipelines.jpeg_io import save_preview_jpeg, save_print_jpeg
from app.pipelines.preview import PADDED_SIZE, PREVIEW_SIZE, make_preview
from app.pipelines.print_final import (
    CANVAS_SIZE,
    PAD_LEFT,
    PAD_RIGHT,
    PORTRAIT_SIZE,
    PRINT_SIZE,
    compose_print_canvas,
    make_print_final,
)
from app.providers.openai_compatible import nearest_aspect_ratio


def _quadrants(width: int, height: int) -> Image.Image:
    arr = np.zeros((height, width, 3), dtype=np.uint8)
    mid_y, mid_x = height // 2, width // 2
    arr[:mid_y, :mid_x] = (255, 0, 0)
    arr[:mid_y, mid_x:] = (0, 255, 0)
    arr[mid_y:, :mid_x] = (0, 0, 255)
    arr[mid_y:, mid_x:] = (255, 255, 0)
    return Image.fromarray(arr)


def test_preview_size_padding_and_jpeg_quality():
    assert PAD_LEFT + PORTRAIT_SIZE[0] + PAD_RIGHT == PADDED_SIZE[0] == 853
    assert PREVIEW_SIZE == (768, 1152)

    width, height = 90, 160
    arr = np.zeros((height, width, 3), dtype=np.uint8)
    arr[:, :18] = (255, 0, 0)
    arr[:, 18:-18] = (0, 255, 0)
    arr[:, -18:] = (0, 0, 255)
    preview = make_preview(Image.fromarray(arr))
    assert preview.size == PREVIEW_SIZE
    pixels = np.asarray(preview)
    left = pixels[576, 8]
    center = pixels[576, 384]
    right = pixels[576, 760]
    assert left[0] > 180 and left[1] < 40 and left[2] < 40
    assert center[1] > 240 and center[0] < 40 and center[2] < 40
    assert right[2] > 180 and right[0] < 40 and right[1] < 40

    saved = io.BytesIO()
    save_preview_jpeg(preview, saved)
    reference = io.BytesIO()
    preview.save(reference, format="JPEG", quality=95, optimize=True)
    with Image.open(saved) as written, Image.open(reference) as expected:
        assert written.size == PREVIEW_SIZE
        assert written.quantization == expected.quantization


def test_contrast_keeps_size_and_responds_to_strength():
    ramp = np.tile(np.linspace(0, 255, 128), (64, 1)).astype(np.uint8)
    image = Image.fromarray(np.dstack([ramp, ramp, ramp]))
    same = adjust_contrast(image, 0)
    assert same.size == image.size
    assert np.max(np.abs(np.asarray(same).astype(int) - np.asarray(image).astype(int))) <= 1
    stronger = adjust_contrast(image, 1.0)
    assert stronger.size == image.size
    before = float(np.std(np.asarray(image)))
    after = float(np.std(np.asarray(stronger)))
    assert after > before


def test_contours_follow_a_form_without_resizing():
    image = Image.new("RGB", (160, 220), (240, 236, 228))
    draw = ImageDraw.Draw(image)
    draw.ellipse((30, 40, 130, 150), fill=(180, 40, 50))
    result = add_contours(image, weight=1.6, density=0.85, palette="charcoal", seed=3)
    assert result.size == image.size
    assert result.mode == "RGB"
    delta = np.abs(np.asarray(result).astype(int) - np.asarray(image).astype(int)).mean()
    assert delta > 0.4
    primary = add_contours(image, weight=1.2, density=0.6, palette="primary", seed=5)
    assert primary.size == image.size
    with pytest.raises(ValueError):
        add_contours(image, palette="neon")


def test_print_canvas_realigns_and_restores_the_center():
    rng = np.random.default_rng(0)
    source_arr = rng.integers(0, 256, size=(PORTRAIT_SIZE[1], PORTRAIT_SIZE[0], 3), dtype=np.uint8)
    source = Image.fromarray(source_arr)
    dark = Image.fromarray((source_arr.astype(np.uint16) * 4 // 10).astype(np.uint8))
    offset = 80
    canvas = Image.new("RGB", CANVAS_SIZE, (10, 80, 200))
    canvas.paste(dark, (offset, 0))

    composed, found = compose_print_canvas(source, canvas)
    assert composed.size == CANVAS_SIZE
    assert found == offset
    out = np.asarray(composed)
    assert np.array_equal(out[400, offset + 100], source_arr[400, 100])
    assert tuple(int(v) for v in out[12, 3]) == (10, 80, 200)

    fallback, fallback_x = compose_print_canvas(source, None)
    assert fallback.size == CANVAS_SIZE
    assert fallback_x == PAD_LEFT
    assert np.array_equal(np.asarray(fallback)[400, PAD_LEFT + 120], source_arr[400, 120])


def test_print_final_dimensions_dpi_and_subsampling():
    source = Image.new("RGB", (72, 128), (180, 40, 60))
    ImageDraw.Draw(source).rectangle((20, 30, 50, 90), fill=(20, 30, 140))
    final = make_print_final(source, None)
    assert final.size == PRINT_SIZE == (7200, 10800)
    saved = io.BytesIO()
    save_print_jpeg(final, saved)
    saved.seek(0)
    with Image.open(saved) as written:
        assert written.size == (7200, 10800)
        assert tuple(int(v) for v in written.info["dpi"]) == (300, 300)
        # 4:4:4 is Pillow subsampling 0: every channel is sampled 1×1.
        sampling = written.layer[0][1:3] + written.layer[1][1:3] + written.layer[2][1:3]
        assert sampling == (1, 1, 1, 1, 1, 1)


def test_frame_copy_is_1440x2560_and_does_not_crop():
    sizes = frame_stage_sizes(720, 1280)
    assert sizes[-1] == FRAME_SIZE
    assert len(sizes) >= 2
    for width, height in sizes[:-1]:
        assert width < FRAME_SIZE[0] and height < FRAME_SIZE[1]

    portrait = _quadrants(90, 160)
    framed = make_frame_copy(portrait)
    assert framed.size == (1440, 2560)
    pixels = np.asarray(framed)
    assert pixels[8, 8, 0] > 240 and pixels[8, 8, 1] < 20
    assert pixels[8, -8, 1] > 240 and pixels[8, -8, 0] < 20
    assert pixels[-8, 8, 2] > 240 and pixels[-8, 8, 0] < 20
    assert pixels[-8, -8, 0] > 240 and pixels[-8, -8, 1] > 240 and pixels[-8, -8, 2] < 20
    # The quadrant boundary stays near the middle, so the sides were not cropped away.
    assert pixels[20, 500, 0] > 240
    assert pixels[20, 940, 1] > 240

    wide = Image.new("RGB", (200, 100), (0, 0, 0))
    draw = ImageDraw.Draw(wide)
    draw.rectangle((0, 0, 24, 24), fill=(255, 0, 0))
    draw.rectangle((175, 0, 199, 24), fill=(0, 255, 0))
    draw.rectangle((0, 75, 24, 99), fill=(0, 0, 255))
    draw.rectangle((175, 75, 199, 99), fill=(255, 255, 0))
    stretched = np.asarray(make_frame_copy(wide))
    assert tuple(int(v) for v in stretched[0, 0]) == (255, 0, 0)
    assert tuple(int(v) for v in stretched[0, -1]) == (0, 255, 0)
    assert tuple(int(v) for v in stretched[-1, 0]) == (0, 0, 255)
    assert tuple(int(v) for v in stretched[-1, -1]) == (255, 255, 0)


def test_nine_sixteen_aspect_label():
    assert nearest_aspect_ratio(720, 1280) == "9:16"
    assert nearest_aspect_ratio(853, 1280) == "2:3"
