"""Choices shown as large controls and checked again on the server."""

# Actions that start from a 9:16 painting rather than a preview, print, or frame file.
PAINTING_ROLES = frozenset({"source", "contour", "contrast"})

ROLE_LABELS = {
    "source": "Generated painting",
    "preview": "2:3 preview",
    "contour": "Contour lines",
    "contrast": "Contrast",
    "print": "24×36 print upscale",
    "frame": "Frame copy",
}

CONTOUR_PALETTES = (
    ("charcoal", "Charcoal"),
    ("prussian", "Prussian blue-black"),
    ("umber", "Umber"),
    ("primary", "Primary red, yellow, blue"),
)
CONTOUR_WEIGHTS = (
    ("0.7", "Light"),
    ("1.2", "Medium"),
    ("2.0", "Heavy"),
)
CONTOUR_DENSITIES = (
    ("0.35", "Sparse"),
    ("0.65", "Medium"),
    ("0.9", "Dense"),
)
CONTRAST_STRENGTHS = (
    ("0.4", "Gentle"),
    ("0.75", "Medium"),
    ("1.2", "Strong"),
)


def choice_map(pairs: tuple[tuple[str, str], ...]) -> dict[str, str]:
    return {value: label for value, label in pairs}
