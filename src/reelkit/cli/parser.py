"""Argument parsing for the H3 command-line interface."""

import argparse
import math

from .._version import __version__
from ..constants import BASE_URL, RATIOS, VIDEO_MODELS, VIDEO_RESOLUTIONS
from .kie import add_kie_commands


def positive_number(value):
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise argparse.ArgumentTypeError("must be a finite number greater than zero")
    return number


def make_parser():
    parser = argparse.ArgumentParser(
        prog="reelkit",
        description="Metaso MiniMax H3 CLI (generation requests are billable)",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--api-key", default=None, help="default: METASO_API_KEY")
    common.add_argument("--base-url", default=BASE_URL, help="API root including /v2")
    common.add_argument("--timeout", type=positive_number, default=60, help="HTTP timeout seconds")
    polling = argparse.ArgumentParser(add_help=False)
    polling.add_argument(
        "--interval", type=positive_number, default=5, help="poll interval seconds"
    )
    polling.add_argument(
        "--wait-timeout", type=positive_number, default=1800, help="total wait seconds"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    for name, help_text in (
        ("create", "create a video generation task"),
        ("optimize", "create a H3 Context IR prompt optimization task"),
        ("regenerate", "regenerate a 768P source video as 2K"),
    ):
        cmd = commands.add_parser(name, help=help_text, parents=[common, polling])
        inputs = cmd.add_mutually_exclusive_group()
        inputs.add_argument("--prompt", help="text prompt")
        inputs.add_argument("--prompt-file", help="UTF-8 prompt file")
        inputs.add_argument("--json", help="full request JSON file (no flag merging)")
        if name == "create":
            inputs.add_argument("--spec", help="structured creative brief JSON file")
            cmd.add_argument("--model", choices=tuple(VIDEO_MODELS), help="default: MiniMax-H3")
        cmd.add_argument("--first-frame", help="first-frame image URL")
        cmd.add_argument("--last-frame", help="last-frame image URL")
        cmd.add_argument("--image", action="append", help="reference image URL; repeatable")
        cmd.add_argument("--video", action="append", help="reference video URL; repeatable")
        cmd.add_argument("--audio", action="append", help="reference audio URL; repeatable")
        if name != "optimize":
            cmd.add_argument("--resolution", choices=VIDEO_RESOLUTIONS)
        if name != "regenerate":
            cmd.add_argument("--duration", type=int, help="4-30 seconds; 2K max 15")
            cmd.add_argument("--ratio", choices=RATIOS)
        else:
            cmd.add_argument("--source-task-id", help="original 768P generation task ID")
            cmd.add_argument("--base-video", help="original 768P H3 video URL")
        if name == "create":
            cmd.add_argument(
                "--fast-mode", action="store_true", default=None, help="priority channel"
            )
            cmd.add_argument(
                "--context-ir", choices=("on", "off"), help="override server IR setting"
            )
        cmd.add_argument("--dry-run", action="store_true", help="print request without sending it")
        cmd.add_argument("--wait", action="store_true", help="wait for task completion")
        if name != "optimize":
            cmd.add_argument("--output", help="wait and download video to a new file")
    query = commands.add_parser("query", help="query one task", parents=[common])
    query.add_argument("task_id")
    wait = commands.add_parser("wait", help="poll until task finishes", parents=[common, polling])
    wait.add_argument("task_id")
    download = commands.add_parser(
        "download", help="download a finished video", parents=[common, polling]
    )
    download.add_argument("task_id")
    download.add_argument("--output", required=True, help="new output file; never overwrite")
    download.add_argument("--wait", action="store_true")
    commands.add_parser("balance", help="query available credits", parents=[common])
    image = commands.add_parser("image", help="H3-Image generation and task lifecycle")
    image_commands = image.add_subparsers(dest="image_command", required=True)
    for name in ("create", "query", "wait", "download"):
        parents = [common] if name == "query" else [common, polling]
        cmd = image_commands.add_parser(name, parents=parents)
        if name == "create":
            inputs = cmd.add_mutually_exclusive_group(required=True)
            inputs.add_argument("--prompt")
            inputs.add_argument("--prompt-file")
            inputs.add_argument("--json", help="full image generation JSON file")
            cmd.add_argument(
                "--image", action="append", help="HTTP(S), data URI or mm_file://; repeatable"
            )
            cmd.add_argument("--size", help="WIDTHxHEIGHT; server default 2560x1440")
            cmd.add_argument("--output-format", choices=("png", "jpeg", "jpg", "webp"))
            cmd.add_argument("--output-compression", type=int)
            cmd.add_argument(
                "--enhance-prompt", action=argparse.BooleanOptionalAction, default=None
            )
            cmd.add_argument("--idempotency-key", help="UUID; reuse only for identical requests")
            cmd.add_argument("--dry-run", action="store_true")
        else:
            cmd.add_argument("task_id")
        if name in ("create", "download"):
            cmd.add_argument("--wait", action="store_true")
            cmd.add_argument(
                "--output", required=name == "download", help="new output file; never overwrite"
            )
    prompt = commands.add_parser("prompt", help="offline structured prompt tools")
    prompt_commands = prompt.add_subparsers(dest="prompt_command", required=True)
    for name, help_text in (
        ("build", "compile a structured brief into a prompt"),
        ("lint", "validate timing, references and generation settings"),
    ):
        cmd = prompt_commands.add_parser(name, help=help_text)
        cmd.add_argument("--spec", required=True, help="structured creative brief JSON file")
    add_kie_commands(commands, positive_number)
    return parser
