"""Image generation inputs and documented H3-Image parameter validation."""

import base64
import binascii
import json
import re
from pathlib import Path
from uuid import UUID

from ..errors import CLIError
from ..urls import http_url


def idempotency_key(value):
    try:
        return str(UUID(value))
    except (ValueError, AttributeError) as exc:
        raise CLIError("Idempotency-Key must be a UUID") from exc


def validate_image_source(value):
    if not isinstance(value, str) or not value:
        raise CLIError("images[].image_url must be a non-empty string")
    if value.startswith("mm_file://"):
        if not re.fullmatch(r"mm_file://[A-Za-z0-9_-]+", value):
            raise CLIError("Invalid mm_file:// file reference")
    elif value.startswith("data:"):
        match = re.fullmatch(r"data:image/(png|jpeg|jpg|webp);base64,(.+)", value, re.DOTALL)
        if not match:
            raise CLIError("Expected a PNG/JPEG/WebP base64 image data URI")
        try:
            data = base64.b64decode(match[2], validate=True)
        except (ValueError, binascii.Error) as exc:
            raise CLIError("Invalid image base64 data") from exc
        if not data or len(data) > 30 * 1024 * 1024:
            raise CLIError("Reference image must contain 1 byte to 30 MiB")
    else:
        http_url(value)


def validate_image_payload(payload):
    if payload.get("model", "MiniMax-H3-Image") != "MiniMax-H3-Image":
        raise CLIError("Image generation requires model MiniMax-H3-Image")
    prompt = payload.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 2000:
        raise CLIError("Image prompt must contain 1 to 2000 characters")
    size = payload.get("size", "2560x1440")
    if not isinstance(size, str) or not re.fullmatch(r"[1-9]\d*x[1-9]\d*", size):
        raise CLIError("size must use positive WIDTHxHEIGHT integers")
    width, height = map(int, size.split("x"))
    if not 655360 <= width * height <= 20000000 or not (
        width <= 3 * height and height <= 3 * width
    ):
        raise CLIError("Image size requires 655360-20000000 pixels and aspect ratio 1:3-3:1")
    if "size" in payload and ("aspect_ratio" in payload or "area" in payload):
        raise CLIError("size cannot be combined with aspect_ratio or area")
    if payload.get("output_format", "jpeg") not in ("png", "jpeg", "jpg", "webp"):
        raise CLIError("output_format must be png, jpeg, jpg or webp")
    compression = payload.get("output_compression", 95)
    if type(compression) is not int or not 0 <= compression <= 100:
        raise CLIError("output_compression must be an integer from 0 to 100")
    if "enhance_prompt" in payload and not isinstance(payload["enhance_prompt"], bool):
        raise CLIError("enhance_prompt must be a boolean")
    images = payload.get("images", [])
    if not isinstance(images, list) or len(images) > 3:
        raise CLIError("images must be an array of at most 3 references")
    for image in images:
        if not isinstance(image, dict):
            raise CLIError("Each image reference must be an object")
        validate_image_source(image.get("image_url"))
    if len(json.dumps(payload).encode("utf-8")) > 64 * 1024 * 1024:
        raise CLIError("Image request body exceeds 64 MiB")


def build_image_payload(args):
    fields = ("image", "size", "output_format", "output_compression", "enhance_prompt")
    if args.json:
        if any(getattr(args, field) is not None for field in fields):
            raise CLIError("--json cannot be combined with image generation flags")
        try:
            payload = json.loads(Path(args.json).read_text(encoding="utf-8"))
        except (ValueError, UnicodeError) as exc:
            raise CLIError(f"Invalid JSON payload: {exc}") from exc
        if not isinstance(payload, dict):
            raise CLIError("--json must contain a JSON object")
    else:
        prompt = args.prompt
        if args.prompt_file:
            prompt = Path(args.prompt_file).read_text(encoding="utf-8")
        payload = {"model": "MiniMax-H3-Image", "prompt": prompt}
        for field in fields[1:]:
            value = getattr(args, field)
            if value is not None:
                payload[field] = value
        if args.image:
            payload["images"] = [{"image_url": value} for value in args.image]
    validate_image_payload(payload)
    return payload
