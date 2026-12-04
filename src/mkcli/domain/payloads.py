"""Build and validate H3 request payloads without making network requests."""

import json
from pathlib import Path

from ..errors import CLIError
from .images import build_image_payload
from .storyboard import compile_spec, load_spec
from .validation import validate_payload

#: Prompt and media inputs that name their own content.
INPUT_FIELDS = (
    "prompt",
    "prompt_file",
    "first_frame",
    "last_frame",
    "image",
    "video",
    "audio",
)
#: Everything the flag interface can set on a generation request.
GENERATION_FIELDS = (
    *INPUT_FIELDS,
    "source_task_id",
    "base_video",
    "resolution",
    "duration",
    "ratio",
    "fast_mode",
    "context_ir",
    "model",
)


def provided(args, fields):
    """Return True when any of *fields* was set explicitly on the parsed args."""
    return any(getattr(args, field, None) is not None for field in fields)


def compile_spec_args(args):
    if provided(args, (*GENERATION_FIELDS, "json")):
        raise CLIError("--spec cannot be combined with prompt, media or generation flags")
    return compile_spec(load_spec(args.spec))


def build_payload(args):
    if args.command == "image-create" or (
        args.command == "image" and args.image_command == "create"
    ):
        return build_image_payload(args)
    if getattr(args, "spec", None) is not None:
        return compile_spec_args(args).payload
    if args.json:
        if provided(args, GENERATION_FIELDS):
            raise CLIError("--json cannot be combined with prompt, media or generation flags")
        try:
            payload = json.loads(Path(args.json).read_text(encoding="utf-8"))
        except (ValueError, UnicodeError) as exc:
            raise CLIError(f"Invalid JSON payload: {exc}") from exc
        if not isinstance(payload, dict):
            raise CLIError("--json must contain a JSON object")
        validate_payload(args.command, payload)
        return payload
    model = getattr(args, "model", None) or "MiniMax-H3"
    payload = {"model": model}
    source_id = getattr(args, "source_task_id", None)
    if source_id is not None:
        if provided(args, INPUT_FIELDS) or args.base_video:
            raise CLIError("--source-task-id cannot be combined with prompt or media")
        payload["source_task_id"] = source_id
    else:
        prompt = args.prompt
        if args.prompt_file:
            prompt = Path(args.prompt_file).read_text(encoding="utf-8")
        if prompt is None:
            raise CLIError("Provide --prompt, --prompt-file or --json")
        content = [{"type": "text", "text": prompt}]
        for field, kind, role in (
            ("first_frame", "image_url", "first_frame"),
            ("last_frame", "image_url", "last_frame"),
            ("image", "image_url", "reference_image"),
            ("video", "video_url", "reference_video"),
            ("audio", "audio_url", "reference_audio"),
            ("base_video", "video_url", "base_video"),
        ):
            values = getattr(args, field, None)
            if isinstance(values, str):
                values = [values]
            for url in values or []:
                content.append({"type": kind, kind: {"url": url}, "role": role})
        payload["content"] = content
    if args.command != "optimize":
        payload["resolution"] = args.resolution or (
            "2K" if args.command == "regenerate" else "768P" if model == "MiniMax-H3" else "480p"
        )
    if args.command != "regenerate":
        payload["duration"] = (
            args.duration if args.duration is not None else (5 if model == "MiniMax-H3" else 4)
        )
        payload["ratio"] = args.ratio or (
            "adaptive" if model == "MiniMax-H3" and len(payload["content"]) > 1 else "16:9"
        )
    if args.command == "create":
        if model == "MiniMax-H3" or args.fast_mode is not None:
            payload["fast_mode"] = args.fast_mode if args.fast_mode is not None else False
        if args.context_ir is not None:
            payload["context_ir_enabled"] = args.context_ir == "on"
    validate_payload(args.command, payload)
    return payload
