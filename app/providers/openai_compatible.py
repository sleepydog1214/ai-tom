"""OpenAI-compatible image and chat APIs, including xAI.

Image calls:
- flavor ``xai``: JSON to /images/generations and /images/edits with aspect_ratio
  and a data-URL reference image.
- flavor ``openai``: JSON generations with an explicit size, and multipart
  /images/edits.

Chat calls both flavors' /chat/completions endpoint. Keys are read from the
environment and are never written to the database or to disk by this module.
"""

from __future__ import annotations

import base64
import io
import json
import os
import urllib.error
import urllib.request
import uuid

from PIL import Image

from app.providers.base import ChatProvider, ImageProvider, ProviderError

_XAI_RATIOS: dict[str, float] = {
    "1:1": 1.0,
    "3:4": 3 / 4,
    "4:3": 4 / 3,
    "9:16": 9 / 16,
    "16:9": 16 / 9,
    "2:3": 2 / 3,
    "3:2": 3 / 2,
    "9:19.5": 9 / 19.5,
    "19.5:9": 19.5 / 9,
    "9:20": 9 / 20,
    "20:9": 20 / 9,
    "1:2": 0.5,
    "2:1": 2.0,
    "21:9": 21 / 9,
    "5:2": 2.5,
}


def nearest_aspect_ratio(width: int, height: int) -> str:
    aspect = width / height
    return min(_XAI_RATIOS, key=lambda name: abs(_XAI_RATIOS[name] - aspect))


def snap_multiple_of_16(width: int, height: int) -> tuple[int, int]:
    def snap(value: int) -> int:
        return max(16, int(round(value / 16.0)) * 16)

    return snap(width), snap(height)


class OpenAICompatibleImageProvider(ImageProvider):
    name = "openai-compatible"

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        flavor: str,
        timeout: int = 180,
        resolution: str = "1k",
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.flavor = flavor
        self.timeout = timeout
        self.resolution = resolution

    @classmethod
    def from_env(cls) -> OpenAICompatibleImageProvider:
        base = os.environ.get("IMAGE_API_BASE_URL", "https://api.x.ai/v1").strip()
        flavor = os.environ.get("IMAGE_API_FLAVOR", "").strip().lower()
        if flavor not in {"xai", "openai"}:
            flavor = "xai" if "x.ai" in base else "openai"
        default_model = "grok-imagine-image-2.0" if flavor == "xai" else "gpt-image-2"
        return cls(
            base_url=base,
            api_key=os.environ.get("IMAGE_API_KEY", "").strip(),
            model=os.environ.get("IMAGE_MODEL", default_model).strip() or default_model,
            flavor=flavor,
            timeout=int(os.environ.get("IMAGE_API_TIMEOUT", "180")),
            resolution=os.environ.get("IMAGE_RESOLUTION", "1k").strip() or "1k",
        )

    def generate(self, prompt: str, *, width: int, height: int) -> Image.Image:
        if self.flavor == "xai":
            payload = {
                "model": self.model,
                "prompt": prompt,
                "n": 1,
                "response_format": "b64_json",
                "aspect_ratio": nearest_aspect_ratio(width, height),
                "resolution": self.resolution,
            }
        else:
            snapped_w, snapped_h = snap_multiple_of_16(width, height)
            payload = {
                "model": self.model,
                "prompt": prompt,
                "n": 1,
                "size": f"{snapped_w}x{snapped_h}",
                "output_format": "jpeg",
            }
        body = _post_json(f"{self.base_url}/images/generations", payload, self.api_key, self.timeout)
        return _image_from_response(body, self.timeout)

    def edit(self, image: Image.Image, instruction: str, *, width: int, height: int) -> Image.Image:
        return self._edit(image, instruction, width, height)

    def outpaint(
        self,
        image: Image.Image,
        *,
        target_width: int,
        target_height: int,
        prompt: str,
    ) -> Image.Image:
        return self._edit(image, prompt, target_width, target_height)

    def _edit(self, image: Image.Image, prompt: str, width: int, height: int) -> Image.Image:
        if self.flavor == "xai":
            payload = {
                "model": self.model,
                "prompt": prompt,
                "n": 1,
                "response_format": "b64_json",
                "aspect_ratio": nearest_aspect_ratio(width, height),
                "resolution": self.resolution,
                "image": {"url": _data_url(image), "type": "image_url"},
            }
            body = _post_json(f"{self.base_url}/images/edits", payload, self.api_key, self.timeout)
            return _image_from_response(body, self.timeout)
        snapped_w, snapped_h = snap_multiple_of_16(width, height)
        png = _png_bytes(image)
        fields = {
            "model": self.model,
            "prompt": prompt,
            "n": "1",
            "size": f"{snapped_w}x{snapped_h}",
            "output_format": "jpeg",
        }
        body = _post_multipart(
            f"{self.base_url}/images/edits",
            fields,
            file_field="image",
            filename="painting.png",
            file_bytes=png,
            content_type="image/png",
            api_key=self.api_key,
            timeout=self.timeout,
        )
        return _image_from_response(body, self.timeout)


class OpenAICompatibleChatProvider(ChatProvider):
    name = "openai-compatible"

    def __init__(self, *, base_url: str, api_key: str, model: str, timeout: int = 60) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    @classmethod
    def from_env(cls) -> OpenAICompatibleChatProvider:
        return cls(
            base_url=os.environ.get("CHAT_API_BASE_URL", "https://api.x.ai/v1").strip(),
            api_key=os.environ.get("CHAT_API_KEY", "").strip(),
            model=os.environ.get("CHAT_MODEL", "grok-4").strip() or "grok-4",
            timeout=int(os.environ.get("CHAT_API_TIMEOUT", "60")),
        )

    def critique(self, *, question: str, image: Image.Image | None, context: str) -> str:
        from app.services.prompts import CHAT_SYSTEM

        content: list[dict] = [{"type": "text", "text": f"{context}\n\n{question}".strip()}]
        if image is not None:
            preview = _downscale(image, 768)
            content.append({"type": "image_url", "image_url": {"url": _data_url(preview, quality=85)}})
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": CHAT_SYSTEM},
                {"role": "user", "content": content},
            ],
        }
        body = _post_json(f"{self.base_url}/chat/completions", payload, self.api_key, self.timeout)
        return _chat_text(body)


def _downscale(image: Image.Image, max_side: int) -> Image.Image:
    copy = image.convert("RGB")
    copy.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
    return copy


def _data_url(image: Image.Image, quality: int = 90) -> str:
    buffer = io.BytesIO()
    image.convert("RGB").save(buffer, format="JPEG", quality=quality)
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{encoded}"


def _png_bytes(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.convert("RGB").save(buffer, format="PNG")
    return buffer.getvalue()


def _post_json(url: str, payload: dict, api_key: str, timeout: int) -> dict:
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(url, data=data, method="POST")
    request.add_header("Authorization", f"Bearer {api_key}")
    request.add_header("Content-Type", "application/json")
    return _read_json(request, timeout)


def _post_multipart(
    url: str,
    fields: dict[str, str],
    *,
    file_field: str,
    filename: str,
    file_bytes: bytes,
    content_type: str,
    api_key: str,
    timeout: int,
) -> dict:
    boundary = f"----Studio{uuid.uuid4().hex}"
    body = io.BytesIO()
    for name, value in fields.items():
        body.write(f"--{boundary}\r\n".encode())
        body.write(f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode())
        body.write(value.encode("utf-8"))
        body.write(b"\r\n")
    body.write(f"--{boundary}\r\n".encode())
    body.write(
        f'Content-Disposition: form-data; name="{file_field}"; filename="{filename}"\r\n'.encode()
    )
    body.write(f"Content-Type: {content_type}\r\n\r\n".encode())
    body.write(file_bytes)
    body.write(b"\r\n")
    body.write(f"--{boundary}--\r\n".encode())
    request = urllib.request.Request(url, data=body.getvalue(), method="POST")
    request.add_header("Authorization", f"Bearer {api_key}")
    request.add_header("Content-Type", f"multipart/form-data; boundary={boundary}")
    return _read_json(request, timeout)


def _read_json(request: urllib.request.Request, timeout: int) -> dict:
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:500]
        raise ProviderError(f"The image or chat service returned {exc.code}. {detail}") from exc
    except urllib.error.URLError as exc:
        raise ProviderError(f"The image or chat service could not be reached. {exc.reason}") from exc
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ProviderError("The image or chat service returned a response that was not JSON.") from exc
    if isinstance(parsed, dict) and parsed.get("error"):
        err = parsed["error"]
        message = err.get("message", str(err)) if isinstance(err, dict) else str(err)
        raise ProviderError(f"The image or chat service said: {message[:500]}")
    if not isinstance(parsed, dict):
        raise ProviderError("The image or chat service returned an unexpected response.")
    return parsed


def _image_from_response(body: dict, timeout: int) -> Image.Image:
    data = body.get("data") or []
    if not data:
        raise ProviderError("The image service returned no image.")
    item = data[0]
    if item.get("b64_json"):
        raw = base64.b64decode(item["b64_json"])
        return Image.open(io.BytesIO(raw)).convert("RGB")
    url = item.get("url")
    if not url:
        raise ProviderError("The image service returned neither image data nor a URL.")
    if not str(url).startswith(("https://", "http://")):
        raise ProviderError("The image service returned a URL the studio will not fetch.")
    fetched = urllib.request.Request(url)
    try:
        with urllib.request.urlopen(fetched, timeout=timeout) as response:
            raw = response.read()
    except urllib.error.URLError as exc:
        raise ProviderError(f"The studio could not download the image. {exc.reason}") from exc
    return Image.open(io.BytesIO(raw)).convert("RGB")


def _chat_text(body: dict) -> str:
    try:
        content = body["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise ProviderError("The chat service returned no reply.") from exc
    if isinstance(content, str) and content.strip():
        return content.strip()
    if isinstance(content, list):
        parts = []
        for part in content:
            if isinstance(part, dict) and part.get("text"):
                parts.append(str(part["text"]))
            elif isinstance(part, str):
                parts.append(part)
        text = "\n".join(part.strip() for part in parts if part.strip())
        if text:
            return text
    raise ProviderError("The chat service returned an empty reply.")
