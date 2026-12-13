"""Procedural hand-drawn contour lines over a painting. The image is not regenerated."""

from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageDraw

INK = {
    "charcoal": ((54, 50, 46),),
    "prussian": ((18, 32, 56),),
    "umber": ((84, 52, 32),),
    "primary": ((186, 36, 42), (214, 170, 36), (32, 72, 168)),
}

DETECT_LONG_SIDE = 480


def add_contours(
    image: Image.Image,
    *,
    weight: float = 1.2,
    density: float = 0.65,
    palette: str = "charcoal",
    seed: int = 0,
) -> Image.Image:
    """Draw broken, tapered, wobbly strokes along the main edges.

    `weight` scales stroke thickness (clamped 0.2–4).
    `density` keeps more of the weaker edges as it rises from 0 to 1.
    `palette` is charcoal, prussian, umber, or primary.
    """
    if palette not in INK:
        raise ValueError("Choose charcoal, Prussian blue-black, umber, or primary colors.")
    weight = float(np.clip(weight, 0.2, 4.0))
    density = float(np.clip(density, 0.0, 1.0))
    rgb = image.convert("RGB")
    full_w, full_h = rgb.size
    detect = _detect_image(rgb)
    strokes = _trace_strokes(detect, density=density, seed=seed)
    if not strokes:
        return rgb

    scale_x = full_w / detect.width
    scale_y = full_h / detect.height
    rng = np.random.default_rng(seed)
    layer = Image.new("RGBA", (full_w, full_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    colors = INK[palette]
    for index, stroke in enumerate(strokes):
        scaled = [(x * scale_x, y * scale_y) for x, y in stroke]
        amp = 1.4 + weight * 0.9
        wobbled = _wobble(scaled, amp, rng)
        stroke_weight = weight * float(rng.uniform(0.75, 1.35))
        color = colors[index % len(colors)]
        _draw_stroke(draw, wobbled, stroke_weight, density, color, rng)

    arr = np.asarray(layer).astype(np.float32)
    grain = rng.random((full_h, full_w)).astype(np.float32)
    # Dry-brush: knock holes in the ink and vary what remains.
    alpha = arr[:, :, 3] / 255.0
    alpha = alpha * np.where(grain > 0.22, 0.55 + 0.45 * grain, 0.18)
    arr[:, :, 3] = np.clip(alpha * 255.0, 0, 255)
    ink = Image.fromarray(arr.astype(np.uint8))
    return Image.alpha_composite(rgb.convert("RGBA"), ink).convert("RGB")


def _detect_image(image: Image.Image) -> Image.Image:
    width, height = image.size
    long_side = max(width, height)
    if long_side <= DETECT_LONG_SIDE:
        return image
    scale = DETECT_LONG_SIDE / long_side
    return image.resize(
        (max(8, int(round(width * scale))), max(8, int(round(height * scale)))),
        Image.Resampling.LANCZOS,
    )


def _sobel(gray: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    padded = np.pad(gray, 1, mode="edge")
    gx = (
        -padded[:-2, :-2]
        + padded[:-2, 2:]
        - 2 * padded[1:-1, :-2]
        + 2 * padded[1:-1, 2:]
        - padded[2:, :-2]
        + padded[2:, 2:]
    )
    gy = (
        -padded[:-2, :-2]
        - 2 * padded[:-2, 1:-1]
        - padded[:-2, 2:]
        + padded[2:, :-2]
        + 2 * padded[2:, 1:-1]
        + padded[2:, 2:]
    )
    return gx, gy, np.hypot(gx, gy)


def _trace_strokes(image: Image.Image, *, density: float, seed: int) -> list[list[tuple[int, int]]]:
    gray = np.asarray(image.convert("L"), dtype=np.float32)
    gx, gy, mag = _sobel(gray)
    # Higher density admits weaker edges. The top of the range stays the main forms.
    percentile = float(np.clip(94 - density * 28, 60, 99))
    threshold = max(float(np.percentile(mag, percentile)), 8.0)
    mask = mag >= threshold
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return []
    rng = np.random.default_rng(seed)
    take = min(len(xs), int(300 + density * 1700))
    choice = rng.choice(len(xs), size=take, replace=False)
    visited = np.zeros(mask.shape, dtype=bool)
    max_strokes = int(40 + density * 180)
    strokes: list[list[tuple[int, int]]] = []
    for index in choice:
        y = int(ys[index])
        x = int(xs[index])
        if visited[y, x]:
            continue
        stroke = _walk(mask, gx, gy, x, y, visited)
        if len(stroke) >= 6:
            strokes.append(stroke)
        if len(strokes) >= max_strokes:
            break
    return strokes


def _tangent(gx: np.ndarray, gy: np.ndarray, x: int, y: int) -> tuple[float, float]:
    # Edge tangent is perpendicular to the gradient.
    tx = float(-gy[y, x])
    ty = float(gx[y, x])
    norm = math.hypot(tx, ty)
    if norm < 1e-3:
        return 0.0, 0.0
    return tx / norm, ty / norm


def _neighbor(mask: np.ndarray, visited: np.ndarray, x: int, y: int) -> tuple[int, int] | None:
    height, width = mask.shape
    for radius in (1, 2):
        for dy in range(-radius, radius + 1):
            for dx in range(-radius, radius + 1):
                if dx == 0 and dy == 0:
                    continue
                nx, ny = x + dx, y + dy
                if nx < 0 or ny < 0 or nx >= width or ny >= height:
                    continue
                if mask[ny, nx] and not visited[ny, nx]:
                    return nx, ny
    return None


def _walk(
    mask: np.ndarray,
    gx: np.ndarray,
    gy: np.ndarray,
    x: int,
    y: int,
    visited: np.ndarray,
    max_steps: int = 64,
) -> list[tuple[int, int]]:
    points = [(x, y)]
    visited[y, x] = True
    for sign in (1, -1):
        cx, cy = x, y
        tx, ty = _tangent(gx, gy, cx, cy)
        tx, ty = sign * tx, sign * ty
        local: list[tuple[int, int]] = []
        if tx == 0 and ty == 0:
            continue
        for _ in range(max_steps):
            nx = int(round(cx + tx * 2))
            ny = int(round(cy + ty * 2))
            found = _neighbor(mask, visited, nx, ny)
            if found is None:
                break
            nx, ny = found
            visited[ny, nx] = True
            local.append((nx, ny))
            ntx, nty = _tangent(gx, gy, nx, ny)
            if ntx == 0 and nty == 0:
                break
            if ntx * tx + nty * ty < 0:
                ntx, nty = -ntx, -nty
            tx, ty = ntx, nty
            cx, cy = nx, ny
        if sign == 1:
            points.extend(local)
        else:
            points = list(reversed(local)) + points
    return points


def _wobble(points: list[tuple[float, float]], amp: float, rng: np.random.Generator) -> np.ndarray:
    pts = np.asarray(points, dtype=np.float32)
    if len(pts) < 3:
        return pts
    delta = np.gradient(pts, axis=0)
    length = np.linalg.norm(delta, axis=1, keepdims=True) + 1e-6
    tangent = delta / length
    normal = np.stack((-tangent[:, 1], tangent[:, 0]), axis=1)
    t = np.linspace(0, 1, len(pts))
    wave = np.sin(t * float(rng.uniform(7, 15)) * math.pi + float(rng.uniform(0, 6)))
    tremor = rng.normal(0, amp * 0.28, size=len(pts))
    offset = amp * wave + tremor
    return pts + normal * offset[:, None]


def _draw_stroke(draw, points: np.ndarray, weight: float, density: float, color, rng) -> None:
    n = len(points)
    if n < 2:
        return
    # Breaks are more common when the line is sparse.
    gap_chance = 0.42 * (1.05 - density)
    base = max(1, int(round(2.2 * weight)))
    segment: list[tuple[int, int]] = []
    current_width = 1

    def flush() -> None:
        if len(segment) >= 2:
            draw.line(segment, fill=(*color, 220), width=current_width, joint="curve")
        segment.clear()

    for i, (x, y) in enumerate(points):
        t = i / max(n - 1, 1)
        taper = math.sin(math.pi * t)
        width = max(1, int(round(base * (0.3 + 0.7 * taper))))
        broken = 2 < i < n - 3 and float(rng.random()) < gap_chance and int(i) % 5 == 0
        if broken or (segment and width != current_width):
            flush()
            current_width = width
            if broken:
                continue
        current_width = width
        segment.append((int(round(float(x))), int(round(float(y)))))
    flush()
