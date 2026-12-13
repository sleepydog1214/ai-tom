"""Build the image and chat providers selected by the environment."""

from __future__ import annotations

import os

from app.providers.base import ChatProvider, ImageProvider
from app.providers.dummy import DummyChatProvider, DummyImageProvider
from app.providers.openai_compatible import (
    OpenAICompatibleChatProvider,
    OpenAICompatibleImageProvider,
)


def build_image_provider() -> ImageProvider:
    choice = os.environ.get("IMAGE_PROVIDER", "dummy").strip().lower()
    if choice in {"openai", "xai", "openai_compatible"}:
        if os.environ.get("IMAGE_API_KEY", "").strip():
            return OpenAICompatibleImageProvider.from_env()
    return DummyImageProvider()


def build_chat_provider() -> ChatProvider:
    choice = os.environ.get("CHAT_PROVIDER", "dummy").strip().lower()
    if choice in {"openai", "xai", "openai_compatible"}:
        if os.environ.get("CHAT_API_KEY", "").strip():
            return OpenAICompatibleChatProvider.from_env()
    return DummyChatProvider()


def image_request_size() -> tuple[int, int]:
    try:
        width = int(os.environ.get("IMAGE_WIDTH", "720") or "720")
        height = int(os.environ.get("IMAGE_HEIGHT", "1280") or "1280")
    except ValueError:
        return 720, 1280
    if width < 64 or height < 64:
        return 720, 1280
    return width, height


def provider_labels() -> dict[str, str]:
    """What Settings shows. Key values are not included."""
    image_choice = os.environ.get("IMAGE_PROVIDER", "dummy").strip().lower() or "dummy"
    chat_choice = os.environ.get("CHAT_PROVIDER", "dummy").strip().lower() or "dummy"
    image_key = bool(os.environ.get("IMAGE_API_KEY", "").strip())
    chat_key = bool(os.environ.get("CHAT_API_KEY", "").strip())
    image = build_image_provider()
    chat = build_chat_provider()
    image_label = image.name
    if image_choice not in {"", "dummy"} and not image_key:
        image_label = "dummy (IMAGE_PROVIDER is set, IMAGE_API_KEY is empty)"
    elif image.name == "openai-compatible":
        image_label = f"openai-compatible ({os.environ.get('IMAGE_API_FLAVOR', 'auto')}, {os.environ.get('IMAGE_MODEL', '')})"
    chat_label = chat.name
    if chat_choice not in {"", "dummy"} and not chat_key:
        chat_label = "dummy (CHAT_PROVIDER is set, CHAT_API_KEY is empty)"
    elif chat.name == "openai-compatible":
        chat_label = f"openai-compatible ({os.environ.get('CHAT_MODEL', '')})"
    return {"image": image_label, "chat": chat_label}
