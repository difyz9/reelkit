"""Offline compilation of structured briefs into H3 prompts and API payloads."""

import json
import re
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from ..errors import CLIError
from .validation import validate_payload

BLOCKS = ("subject", "action", "scene", "visual", "camera", "sound")
SETTINGS = ("resolution", "duration", "ratio", "fast_mode", "context_ir_enabled")
MEDIA_TYPES = {
    "first_frame": "image_url",
    "last_frame": "image_url",
    "reference_image": "image_url",
    "reference_video": "video_url",
    "reference_audio": "audio_url",
}


@dataclass
class CompiledSpec:
    prompt: str
    payload: dict
    mode: str
    warnings: list[str]


def load_spec(path):
    try:
        spec = json.loads(Path(path).read_text(encoding="utf-8"))
    except (ValueError, UnicodeError) as exc:
        raise CLIError(f"Invalid spec JSON: {exc}") from exc
    if not isinstance(spec, dict):
        raise CLIError("--spec must contain a JSON object")
    return spec


def check_fields(value, allowed, location):
    if not isinstance(value, dict):
        raise CLIError(f"{location} must be an object")
    unknown = value.keys() - set(allowed)
    if unknown:
        raise CLIError(f"{location}: unknown field(s): {', '.join(sorted(unknown))}")


def text_field(value, field, location, required=False):
    text = value.get(field)
    if text is None and field not in value and not required:
        return ""
    if not isinstance(text, str) or not text.strip():
        raise CLIError(f"{location}.{field} must be a non-empty string")
    return text


def milliseconds(value, location):
    if type(value) not in (int, float):
        raise CLIError(f"{location} must be a finite number of seconds")
    number = Decimal(str(value))
    if not number.is_finite() or number < 0:
        raise CLIError(f"{location} must be a finite non-negative number")
    scaled = number * 1000
    if scaled != scaled.to_integral_value():
        raise CLIError(f"{location} supports at most 3 decimal places")
    return int(scaled)


def cut_time(value):
    minutes, remainder = divmod(value, 60000)
    seconds, fraction = divmod(remainder, 1000)
    return f"{minutes:02d}:{seconds:02d}.{fraction:03d}"


def compile_spec(spec):
    check_fields(spec, (*BLOCKS, *SETTINGS, "music", "shots", "references"), "spec")
    text_field(spec, "subject", "spec", required=True)
    for field in (*BLOCKS[1:], "music"):
        if field in spec:
            text_field(spec, field, "spec")

    references = spec.get("references", [])
    if not isinstance(references, list):
        raise CLIError("spec.references must be an array")
    for index, reference in enumerate(references, 1):
        location = f"references[{index}]"
        check_fields(reference, ("id", "role", "url", "keep", "ignore"), location)
        role = reference.get("role")
        if not isinstance(role, str) or role not in MEDIA_TYPES:
            raise CLIError(f"{location}.role must be one of {', '.join(MEDIA_TYPES)}")
    # Keep frame numbering consistent with the H3 keyframe prompt format.
    references = sorted(
        references, key=lambda reference: list(MEDIA_TYPES).index(reference["role"])
    )
    assets, labels, bindings, warnings = [], {}, {}, []
    counters = {"Picture": 0, "Video": 0, "Audio": 0, "Subject": 0}
    definitions, retention = [], []
    for index, reference in enumerate(references, 1):
        location = f"references[{index}]"
        identifier = text_field(reference, "id", location, required=True)
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", identifier):
            raise CLIError(
                f"{location}.id must start with a letter and use letters, digits, _ or -"
            )
        if identifier in labels:
            raise CLIError(f"Duplicate reference id: {identifier}")
        role = reference["role"]
        url = text_field(reference, "url", location, required=True)
        kind = MEDIA_TYPES[role]
        category = {"image_url": "Picture", "video_url": "Video", "audio_url": "Audio"}[kind]
        counters[category] += 1
        source = f"<{category} {counters[category]}>"
        label = source
        if role == "reference_image":
            counters["Subject"] += 1
            label = f"<Subject {counters['Subject']}>"
        keep = text_field(reference, "keep", location, required=role.startswith("reference_"))
        ignore = text_field(reference, "ignore", location)
        keep = keep or ("opening frame" if role == "first_frame" else "final frame")
        labels[identifier] = label
        bindings[identifier] = f"Use {label}; preserve {keep}."
        if ignore:
            bindings[identifier] += f" Ignore {ignore} from this reference."
        elif role == "reference_image":
            warnings.append(
                f"{identifier}: specify ignore to avoid importing unwanted background or poses"
            )
        origin = f"visible content from {source}" if label != source else f"a {role} asset"
        definitions.append(f"{label} is {origin}; preserve {keep}.")
        marker = "reference" if role == "reference_audio" else "fully_preserved"
        retention.append(
            f"{label}: {marker} - preserve {keep}." + (f" Ignore {ignore}." if ignore else "")
        )
        assets.append({"type": kind, kind: {"url": url}, "role": role})

    payload = {
        "model": "MiniMax-H3",
        "resolution": spec.get("resolution", "768P"),
        "duration": spec.get("duration", 5),
        "ratio": spec.get("ratio", "adaptive" if assets else "16:9"),
        "fast_mode": spec.get("fast_mode", False),
        "content": [{"type": "text", "text": "Structured prompt"}, *assets],
    }
    if "context_ir_enabled" in spec:
        payload["context_ir_enabled"] = spec["context_ir_enabled"]
    validate_payload("create", payload)
    duration = payload["duration"]
    shots = spec.get("shots")
    if "shots" not in spec:
        text_field(spec, "action", "spec", required=True)
        shots = [{"start": 0, "end": duration, "action": spec["action"]}]
    if not isinstance(shots, list) or not shots:
        raise CLIError("spec.shots must be a non-empty array")

    rendered, used, appearances = [], set(), {identifier: [] for identifier in labels}
    previous_end = 0
    for index, shot in enumerate(shots, 1):
        location = f"shots[{index}]"
        check_fields(shot, (*BLOCKS, "start", "end", "references"), location)
        action = text_field(shot, "action", location, required=True)
        start = milliseconds(shot.get("start"), f"{location}.start")
        end = milliseconds(shot.get("end"), f"{location}.end")
        if not start < end <= duration * 1000:
            raise CLIError(f"{location} must satisfy 0 <= start < end <= duration ({duration})")
        if start != previous_end:
            raise CLIError(
                f"{location}.start must equal the previous end ({previous_end / 1000:g}); no gaps or overlaps"
            )
        previous_end = end
        frame_roles = {"first_frame": index == 1, "last_frame": index == len(shots)}
        applicable = [
            reference["id"]
            for reference in references
            if reference["role"].startswith("reference_") or frame_roles[reference["role"]]
        ]
        ids = shot.get("references", applicable)
        if not isinstance(ids, list) or any(not isinstance(item, str) for item in ids):
            raise CLIError(f"{location}.references must be an array of reference IDs")
        if len(ids) != len(set(ids)):
            raise CLIError(f"{location}.references contains duplicate IDs")
        for identifier in ids:
            if identifier not in labels:
                raise CLIError(f"{location}: unknown reference id {identifier}")
        for reference in references:
            if frame_roles.get(reference["role"]) and reference["id"] not in ids:
                raise CLIError(f"{location} must include frame anchor {reference['id']}")
        used.update(ids)
        for identifier in ids:
            appearances[identifier].append(f"[Shot {index}]")
        prefix = f"[Shot {index}] "
        if index > 1:
            prefix += f"At {cut_time(start)}, the camera cuts to the following scene. "
        parts = []
        for field in ("subject", "scene", "visual", "camera", "sound"):
            value = text_field(shot, field, location) if field in shot else spec.get(field, "")
            if value:
                parts.append(f"{field.capitalize()}: {value}")
        if index == 1 and "shots" in spec and spec.get("action"):
            parts.append(f"Main event: {spec['action']}")
        parts.append(f"Action: {action}")
        for identifier in ids:
            role = next(
                reference["role"] for reference in references if reference["id"] == identifier
            )
            if role == "first_frame" and index == 1:
                parts.append(f"The shot begins from {labels[identifier]}.")
            elif role == "last_frame" and index == len(shots):
                parts.append(
                    f"By the end of the shot, the action settles into {labels[identifier]}."
                )
            parts.append(bindings[identifier])
        rendered.append(prefix + "\n".join(parts))
    if previous_end != duration * 1000:
        raise CLIError(f"The final shot must end at duration ({duration})")
    for identifier in sorted(labels.keys() - used):
        warnings.append(f"{identifier}: reference is uploaded but not assigned to any shot")
    for field in ("camera", "sound"):
        if not spec.get(field) and not any(shot.get(field) for shot in shots):
            warnings.append(f"No {field} direction provided")

    sound = spec.get("sound", "")
    if not sound:
        sound = " ".join(shot["sound"] for shot in shots if "sound" in shot)
    sound = sound or "No additional sound direction specified."
    music = spec.get("music", "No background music direction specified.")
    body = "\n\n".join(rendered)
    roles = {asset["role"] for asset in assets}
    mode = (
        "Ref2VA"
        if any(role.startswith("reference_") for role in roles)
        else (
            "FL2VA"
            if {"first_frame", "last_frame"} <= roles
            else "I2VA"
            if "first_frame" in roles
            else "L2VA"
            if "last_frame" in roles
            else "T2VA"
        )
    )
    if mode == "Ref2VA":
        task_types = ["reference generation"]
        if roles & {"first_frame", "last_frame"}:
            task_types.append("keyframe completion")
        if "reference_audio" in roles:
            task_types.append("audio reference")
        summary = f"[{' + '.join(task_types)}] Subject: {spec['subject']}."
        summary += " Reference roles: " + " ".join(bindings.values())
        retention = [
            line.replace(
                f"{labels[identifier]}:",
                f"{labels[identifier]} (appears in {', '.join(appearances[identifier]) or 'no assigned shot'}):",
                1,
            )
            for identifier, line in zip(labels, retention, strict=True)
        ]
        prompt = (
            "subject_definitions:\n"
            + "\n".join(definitions)
            + "\n\nsummary: "
            + summary
            + "\n\nretention_analysis:\n"
            + "\n".join(retention)
            + "\n\ndetailed_description: "
            + body
        )
    else:
        prompt = "integrated_multimodal_description: " + body
    prompt += f"\n\noverall_soundscape: {sound}\n\nnon_diegetic_music: {music}"
    frame_ids = {
        reference["role"]: labels[reference["id"]]
        for reference in references
        if reference["role"] in ("first_frame", "last_frame")
    }
    final = len(shots)
    if mode == "I2VA":
        prompt = (
            f"For the target video, at 0.00 seconds into the target video, "
            f"{frame_ids['first_frame']} (from [Shot 1]) is fully referenced.\n\n" + prompt
        )
    elif mode == "FL2VA":
        prompt = (
            "How the reference pictures align with the target video — "
            f"{frame_ids['first_frame'][1:-1]} (from Shot 1) aligns with the 0.00-second "
            f"mark of the target video; {frame_ids['last_frame'][1:-1]} (from Shot {final}) "
            f"aligns with the {duration:.2f}-second mark of the target video.\n\n" + prompt
        )
    elif mode == "L2VA":
        prompt = (
            "How the reference pictures align with the target video — "
            f"{frame_ids['last_frame']} (from [Shot {final}]) aligns with the "
            f"{duration:.2f}-second mark of the target video.\n\n" + prompt
        )
    elif mode == "Ref2VA" and frame_ids:
        anchors = []
        if "first_frame" in frame_ids:
            anchors.append(f"{frame_ids['first_frame']} anchors [Shot 1] at 0.00 seconds")
        if "last_frame" in frame_ids:
            anchors.append(
                f"{frame_ids['last_frame']} anchors [Shot {final}] at {duration:.2f} seconds"
            )
        prompt = prompt.replace(
            "\n\nretention_analysis:", "\n" + "; ".join(anchors) + ".\n\nretention_analysis:", 1
        )
    known_labels = {
        f"<{category} {index}>"
        for category, count in counters.items()
        for index in range(1, count + 1)
    }
    for label in re.findall(r"<(?:Subject|Picture|Video|Audio) \d+>", prompt):
        if label not in known_labels:
            raise CLIError(f"Unknown reference label in prompt: {label}")
    payload["content"][0]["text"] = prompt
    validate_payload("create", payload)
    return CompiledSpec(prompt=prompt, payload=payload, mode=mode, warnings=warnings)
