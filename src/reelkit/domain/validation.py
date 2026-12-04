"""API payload validation shared by raw and structured inputs."""

from ..constants import RATIOS, VIDEO_MODELS
from ..errors import CLIError
from ..urls import http_url


def validate_payload(command, payload):
    model = payload.get("model")
    if not isinstance(model, str) or model not in VIDEO_MODELS:
        raise CLIError(f"model must be one of {', '.join(VIDEO_MODELS)}")
    if command != "create" and model != "MiniMax-H3":
        raise CLIError(f"{command} only supports MiniMax-H3")
    resolutions, maximum = VIDEO_MODELS[model]
    if model != "MiniMax-H3":
        for field in ("context_ir_enabled", "fast_mode"):
            if field in payload:
                raise CLIError(f"{field} is not supported for {model}; omit it")
        if "aigc_watermark" in payload and payload["aigc_watermark"] is not False:
            raise CLIError("aigc_watermark must be omitted or false for Seedance")
    if "response_format" in payload:
        raise CLIError("Omit response_format: this CLI requires the default task_id response")
    if command != "optimize" and payload.get("resolution") not in resolutions:
        raise CLIError(f"resolution for {model} must be one of {', '.join(resolutions)}")
    if command == "regenerate":
        if payload["resolution"] != "2K":
            raise CLIError("Regeneration requires resolution 2K")
        source_id = payload.get("source_task_id")
        if source_id is not None:
            if not isinstance(source_id, str) or not source_id.strip():
                raise CLIError("source_task_id must be a non-empty string")
            if "content" in payload:
                raise CLIError("Use source_task_id or content, not both")
            return
    else:
        duration = payload.get("duration")
        maximum = 15 if payload.get("resolution") == "2K" else maximum
        if type(duration) is not int or not 4 <= duration <= maximum:
            raise CLIError(f"duration must be an integer from 4 to {maximum}")
        if payload.get("ratio") not in RATIOS:
            raise CLIError(f"ratio must be one of {', '.join(RATIOS)}")
    for field in ("fast_mode", "context_ir_enabled"):
        if field in payload and not isinstance(payload[field], bool):
            raise CLIError(f"{field} must be a boolean")
    content = payload.get("content")
    if not isinstance(content, list) or not content:
        raise CLIError("content must be a non-empty array")
    counts = {}
    has_text = False
    for item in content:
        if not isinstance(item, dict):
            raise CLIError("Each content item must be an object")
        kind = item.get("type")
        if kind == "text":
            text = item.get("text")
            if not isinstance(text, str) or not text.strip() or len(text) > 10000:
                raise CLIError("text must contain 1 to 10000 characters")
            has_text = True
            continue
        roles = {
            "image_url": ("first_frame", "last_frame", "reference_image"),
            "video_url": ("reference_video", "base_video"),
            "audio_url": ("reference_audio",),
        }
        if kind not in roles:
            raise CLIError(f"Unsupported content type: {kind}")
        role = item.get("role", "first_frame" if kind == "image_url" else None)
        if role not in roles[kind]:
            raise CLIError(f"Invalid role for {kind}: {role}")
        if role == "base_video" and command != "regenerate":
            raise CLIError("base_video is only supported by regenerate")
        media = item.get(kind)
        if not isinstance(media, dict) or not isinstance(media.get("url"), str):
            raise CLIError(f"{kind}.url must be a string")
        http_url(media["url"])
        counts[role] = counts.get(role, 0) + 1
    if not has_text:
        raise CLIError("content must contain a text prompt")
    for role, limit in (
        ("first_frame", 1),
        ("last_frame", 1),
        ("reference_image", 9),
        ("reference_video", 3),
        ("reference_audio", 3),
        ("base_video", 1),
    ):
        if counts.get(role, 0) > limit:
            raise CLIError(f"At most {limit} {role} item(s) are allowed")
    if command == "regenerate" and counts.get("base_video") != 1:
        raise CLIError("Regeneration requires source_task_id or one base_video")
    if command != "regenerate" and not counts and payload["ratio"] == "adaptive":
        raise CLIError("Text-to-video requires an explicit ratio, e.g. 16:9")
