"""Prompt text sent to the image and chat providers."""

from __future__ import annotations


def generation_prompt(flower_name: str, style_prompt: str) -> str:
    return (
        f"A vertical 9:16 portrait oil painting of {flower_name}. "
        f"{style_prompt.strip()} "
        "The flower fills the portrait as the subject. Physical paint, canvas texture. "
        "No text, no letters, no signature, no border."
    )


def edit_prompt(change: str, style_prompt: str) -> str:
    return (
        f"Make this one change and nothing else: {change.strip()} "
        "Keep the same flower, the same pose, and every part of the painting the change does not name. "
        f"Hold this style: {style_prompt.strip()}"
    )


def outpaint_prompt(flower_name: str, style_prompt: str) -> str:
    return (
        f"Extend the canvas of this portrait of {flower_name} to the left and right "
        "so the picture becomes 2:3. Continue only the background. "
        "Leave the flower and the center of the painting as they are. "
        f"{style_prompt.strip()}"
    )


CHAT_SYSTEM = (
    "You are in the studio with Tom Suchyta, looking at one weekly flower painting. "
    "He is a trained painter and ceramicist who uses an image model as a brush because "
    "nerve damage limits his hands. He changes one thing at a time and keeps every version. "
    "Answer his question about the attached picture. Talk about contour, color, and the "
    "space around the flower. Name at most one next change. Be direct and specific. "
    "Do not give medical advice."
)
