"""GPT Image payload and task rules from KIE's public OpenAPI documents."""

import json
from pathlib import Path

from ..errors import CLIError
from ..urls import http_url

KIE_BASE_URL = "https://api.kie.ai"
KIE_CREATE_PATH = "/api/v1/jobs/createTask"
KIE_IMAGE_25_MODELS = (
    "gpt-image-2-5-flare-text-to-image",
    "gpt-image-2-5-flare-image-to-image",
    "gpt-image-2-5-sunburst-text-to-image",
    "gpt-image-2-5-sunburst-image-to-image",
)
KIE_MODELS = ("gpt-image-2-text-to-image", "gpt-image-2-image-to-image") + KIE_IMAGE_25_MODELS
KIE_SOUNDS_MODEL = "ai-music-api/sounds"
KIE_SOUND_VERSIONS = ("V5", "V5_5", "V6", "V6_MINI", "V6_WILD")
KIE_SOUND_KEYS = (
    "Any",
    "Cm",
    "C#m",
    "Dm",
    "D#m",
    "Em",
    "Fm",
    "F#m",
    "Gm",
    "G#m",
    "Am",
    "A#m",
    "Bm",
    "C",
    "C#",
    "D",
    "D#",
    "E",
    "F",
    "F#",
    "G",
    "G#",
    "A",
    "A#",
    "B",
)
KIE_RATIOS = (
    "auto",
    "1:1",
    "3:2",
    "2:3",
    "4:3",
    "3:4",
    "5:4",
    "4:5",
    "16:9",
    "9:16",
    "2:1",
    "1:2",
    "3:1",
    "1:3",
    "21:9",
    "9:21",
)
KIE_25_RATIOS = (
    "auto",
    "1:1",
    "3:2",
    "2:3",
    "4:3",
    "3:4",
    "16:9",
    "9:16",
    "21:9",
    "27:16",
    "16:27",
    "9:8",
    "8:9",
)


def validate_kie_payload(payload):
    if not isinstance(payload, dict) or payload.get("model") not in (*KIE_MODELS, KIE_SOUNDS_MODEL):
        raise CLIError(f"KIE model must be one of {', '.join((*KIE_MODELS, KIE_SOUNDS_MODEL))}")
    if payload.keys() - {"model", "input", "callBackUrl"}:
        raise CLIError("KIE request fields must be model, input and optional callBackUrl")
    inputs = payload.get("input")
    if not isinstance(inputs, dict):
        raise CLIError("KIE input must be an object")
    if "callBackUrl" in payload:
        if not isinstance(payload["callBackUrl"], str):
            raise CLIError("callBackUrl must be an HTTP(S) URL string")
        http_url(payload["callBackUrl"])
    if payload["model"] == KIE_SOUNDS_MODEL:
        validate_sounds_input(inputs)
        return
    if inputs.keys() - {"prompt", "input_urls", "resolution", "aspect_ratio", "background"}:
        raise CLIError("Unknown GPT Image input field")
    prompt = inputs.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 20000:
        raise CLIError("KIE prompt must contain 1 to 20000 characters")
    resolution = inputs.get("resolution", "1K")
    if resolution not in ("1K", "2K", "4K"):
        raise CLIError("resolution must be 1K, 2K or 4K")
    ratio = inputs.get("aspect_ratio", "auto")
    image_25 = payload["model"] in KIE_IMAGE_25_MODELS
    ratios = KIE_25_RATIOS if image_25 else KIE_RATIOS
    if ratio not in ratios:
        raise CLIError(f"{payload['model']} aspect_ratio must be one of {', '.join(ratios)}")
    if image_25:
        excluded = ("27:16", "16:27", "9:8", "8:9") if resolution != "1K" else ()
    else:
        excluded = {"2K": ("5:4", "4:5", "3:1", "1:3", "9:21"), "4K": ("3:1", "1:3", "9:21")}.get(
            resolution, ()
        )
    if ratio in excluded:
        raise CLIError(f"{resolution} does not support aspect_ratio {ratio}")
    if "background" in inputs:
        if resolution != "1K":
            raise CLIError("background is only supported at 1K; omit it for 2K/4K")
        if inputs["background"] not in ("transparent", "opaque", "auto"):
            raise CLIError("background must be transparent, opaque or auto")
    urls = inputs.get("input_urls")
    image_to_image = payload["model"].endswith("-image-to-image")
    if image_to_image and "input_urls" in inputs:
        if not isinstance(urls, list) or len(urls) > 16:
            raise CLIError("input_urls must be an array with at most 16 URLs")
        for url in urls:
            if not isinstance(url, str):
                raise CLIError("input_urls must contain HTTP(S) URL strings")
            http_url(url)
    elif not image_to_image and "input_urls" in inputs:
        raise CLIError("Use the image-to-image model when supplying input_urls")


def validate_sounds_input(inputs):
    if inputs.keys() - {"prompt", "model", "sound_loop", "sound_tempo", "sound_key", "grab_lyrics"}:
        raise CLIError("Unknown KIE sounds input field")
    prompt = inputs.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 500:
        raise CLIError("KIE sounds prompt must contain 1 to 500 characters")
    if inputs.get("model") not in KIE_SOUND_VERSIONS:
        raise CLIError(f"KIE sounds model must be one of {', '.join(KIE_SOUND_VERSIONS)}")
    for field in ("sound_loop", "grab_lyrics"):
        if field in inputs and type(inputs[field]) is not bool:
            raise CLIError(f"{field} must be a boolean")
    if "sound_tempo" in inputs and (
        type(inputs["sound_tempo"]) is not int or not 1 <= inputs["sound_tempo"] <= 300
    ):
        raise CLIError("sound_tempo must be an integer between 1 and 300")
    if "sound_key" in inputs and inputs["sound_key"] not in KIE_SOUND_KEYS:
        raise CLIError("Invalid sound_key")


def build_sounds_payload(args):
    prompt = Path(args.prompt_file).read_text(encoding="utf-8") if args.prompt_file else args.prompt
    inputs = {"prompt": prompt, "model": args.sound_model}
    for field in ("sound_loop", "sound_tempo", "sound_key", "grab_lyrics"):
        value = getattr(args, field)
        if value is not None:
            inputs[field] = value
    payload = {"model": KIE_SOUNDS_MODEL, "input": inputs}
    if args.callback_url is not None:
        payload["callBackUrl"] = args.callback_url
    validate_kie_payload(payload)
    return payload


def build_kie_payload(args):
    fields = ("model", "image", "resolution", "ratio", "background", "callback_url")
    if args.json:
        if any(getattr(args, field) is not None for field in fields):
            raise CLIError("--json cannot be combined with KIE generation flags")
        try:
            payload = json.loads(Path(args.json).read_text(encoding="utf-8"))
        except (ValueError, UnicodeError) as exc:
            raise CLIError(f"Invalid KIE JSON payload: {exc}") from exc
    else:
        prompt = args.prompt
        if args.prompt_file:
            prompt = Path(args.prompt_file).read_text(encoding="utf-8")
        payload = {
            "model": args.model or (KIE_MODELS[1] if args.image else KIE_MODELS[0]),
            "input": {
                "prompt": prompt,
                "resolution": args.resolution or "1K",
                "aspect_ratio": args.ratio or "auto",
            },
        }
        if args.image:
            payload["input"]["input_urls"] = args.image
        if args.background is not None:
            payload["input"]["background"] = args.background
        if args.callback_url is not None:
            payload["callBackUrl"] = args.callback_url
    validate_kie_payload(payload)
    return payload


def kie_task(response):
    task = response.get("data")
    if not isinstance(task, dict) or task.get("state") not in (
        "waiting",
        "queuing",
        "generating",
        "success",
        "fail",
    ):
        raise CLIError("Invalid KIE task response: missing or unknown data.state")
    return task


def check_kie_task(task):
    if task["state"] == "fail":
        raise CLIError(
            f"KIE task {task.get('taskId', '')} failed: "
            f"{task.get('failCode', '')} {task.get('failMsg', '')}"
        )


def result_urls(task):
    check_kie_task(task)
    if task["state"] != "success":
        raise CLIError("KIE task is not finished; use kie wait or download --wait")
    result = task.get("response")
    if result is None:
        try:
            result = json.loads(task["resultJson"])
        except (KeyError, TypeError, ValueError) as exc:
            raise CLIError("KIE task has no valid response or resultJson") from exc
    if not isinstance(result, dict):
        raise CLIError("KIE result must be an object")
    urls = result.get("resultUrls")
    if urls is None and task.get("model") == KIE_SOUNDS_MODEL:
        tracks = result.get("data")
        if (
            not isinstance(tracks, list)
            or not tracks
            or any(not isinstance(track, dict) for track in tracks)
        ):
            raise CLIError("KIE sounds success response has no audio tracks")
        urls = [track.get("audio_url") for track in tracks]
    if not isinstance(urls, list) or not urls:
        raise CLIError("KIE success response has no result URLs")
    for url in urls:
        if not isinstance(url, str) or not url:
            raise CLIError("KIE resultUrls must contain non-empty HTTP(S) URLs")
        http_url(url)
    return urls
