"""Provider interfaces for image generation and the critique chat."""

from __future__ import annotations

from abc import ABC, abstractmethod

from PIL import Image


class StudioError(Exception):
    """A problem the studio can show on screen. The message has no secrets."""


class ProviderError(StudioError):
    """The image or chat service failed. Callers fall back or show the message."""


class ImageProvider(ABC):
    """Generate, edit, and outpaint paintings.

    `generate` and `edit` return a 9:16 portrait.
    `outpaint` returns a wider 2:3 canvas. The print pipeline still pastes the
    original center back, so a provider only has to invent the side margins.
    """

    name: str

    @abstractmethod
    def generate(self, prompt: str, *, width: int, height: int) -> Image.Image:
        raise NotImplementedError

    @abstractmethod
    def edit(self, image: Image.Image, instruction: str, *, width: int, height: int) -> Image.Image:
        raise NotImplementedError

    @abstractmethod
    def outpaint(
        self,
        image: Image.Image,
        *,
        target_width: int,
        target_height: int,
        prompt: str,
    ) -> Image.Image:
        raise NotImplementedError


class ChatProvider(ABC):
    """Answer a question about one painting."""

    name: str

    @abstractmethod
    def critique(self, *, question: str, image: Image.Image | None, context: str) -> str:
        raise NotImplementedError
