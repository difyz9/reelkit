"""GPT Image CLI commands isolated from the Metaso command surface."""

import argparse
import os
from pathlib import Path

from ..api.kie import KieClient
from ..domain.kie import (
    KIE_25_RATIOS,
    KIE_BASE_URL,
    KIE_CREATE_PATH,
    KIE_MODELS,
    KIE_RATIOS,
    KIE_SOUND_KEYS,
    KIE_SOUND_VERSIONS,
    KIE_SOUNDS_MODEL,
    build_kie_payload,
    build_sounds_payload,
    check_kie_task,
    kie_task,
)
from ..errors import CLIError
from .output import emit


def add_kie_commands(commands, positive_number):
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--api-key", help="default: KIE_API_KEY; never uses METASO_API_KEY")
    common.add_argument("--base-url", default=KIE_BASE_URL, help="KIE API origin")
    common.add_argument("--timeout", type=positive_number, default=60)
    group = commands.add_parser("kie", help="KIE image and sounds tasks")
    subcommands = group.add_subparsers(dest="kie_command", required=True)
    for name in ("create", "sounds", "query", "wait", "download", "balance", "models", "schema"):
        cmd = subcommands.add_parser(name, parents=[common])
        if name in ("create", "sounds", "wait", "download"):
            cmd.add_argument("--interval", type=positive_number, default=3)
            cmd.add_argument(
                "--wait-timeout", type=positive_number, default=900 if name == "sounds" else 300
            )
        if name == "create":
            inputs = cmd.add_mutually_exclusive_group(required=True)
            inputs.add_argument("--prompt")
            inputs.add_argument("--prompt-file")
            inputs.add_argument("--json", help="full KIE task request JSON file")
            cmd.add_argument(
                "--model", choices=KIE_MODELS, help="default: GPT Image 2; choose 2.5 explicitly"
            )
            cmd.add_argument(
                "--image", action="append", help="public HTTP(S) image URL; repeatable"
            )
            cmd.add_argument("--resolution", choices=("1K", "2K", "4K"))
            ratios = KIE_RATIOS + tuple(ratio for ratio in KIE_25_RATIOS if ratio not in KIE_RATIOS)
            cmd.add_argument(
                "--ratio", choices=ratios, help="supported ratios depend on --model and resolution"
            )
            cmd.add_argument("--background", choices=("transparent", "opaque", "auto"))
            cmd.add_argument("--callback-url")
            cmd.add_argument(
                "--dry-run", action="store_true", help="offline public-doc request preview"
            )
        if name == "sounds":
            inputs = cmd.add_mutually_exclusive_group(required=True)
            inputs.add_argument("--prompt")
            inputs.add_argument("--prompt-file")
            cmd.add_argument("--sound-model", choices=KIE_SOUND_VERSIONS, default="V6")
            cmd.add_argument("--loop", dest="sound_loop", action="store_true", default=None)
            cmd.add_argument("--tempo", dest="sound_tempo", type=int)
            cmd.add_argument("--key", dest="sound_key", choices=KIE_SOUND_KEYS)
            cmd.add_argument("--grab-lyrics", action="store_true", default=None)
            cmd.add_argument("--callback-url")
            cmd.add_argument(
                "--dry-run", action="store_true", help="offline public-doc request preview"
            )
        if name in ("query", "wait", "download"):
            cmd.add_argument("task_id")
        if name in ("create", "sounds", "download"):
            cmd.add_argument("--wait", action="store_true")
            cmd.add_argument("--output", required=name == "download")
            cmd.add_argument("--result-index", type=int, default=0)
        if name == "models":
            cmd.add_argument("--query", default="gpt-image-2")
        if name == "schema":
            cmd.add_argument("model", choices=(*KIE_MODELS, KIE_SOUNDS_MODEL))


def run_kie(args):
    token = args.api_key if args.api_key is not None else os.environ.get("KIE_API_KEY")
    client = KieClient(token, args.base_url, args.timeout)
    command = args.kie_command
    if command in ("create", "sounds"):
        payload = build_kie_payload(args) if command == "create" else build_sounds_payload(args)
        if args.dry_run:
            emit({"method": "POST", "url": f"{client.base_url}{KIE_CREATE_PATH}", "body": payload})
            return
        if args.output is not None:
            target = Path(args.output)
            if not args.output or not target.parent.is_dir() or target.exists():
                raise CLIError("Output must be a new file in an existing directory")
        if args.result_index < 0:
            raise CLIError("result-index must not be negative")
        result = client.create(payload)
        emit(result)
        if args.wait or args.output:
            result = client.wait(result["data"]["taskId"], args.interval, args.wait_timeout)
            emit(result)
            if args.output:
                emit({"file": client.download(kie_task(result), args.output, args.result_index)})
        return
    if command == "models":
        emit(client.models(args.query))
    elif command == "schema":
        emit(client.schema(args.model))
    elif command == "balance":
        emit(client.balance())
    else:
        if command == "wait" or (command == "download" and args.wait):
            result = client.wait(args.task_id, args.interval, args.wait_timeout)
        else:
            result = client.query(args.task_id)
        if command == "download":
            emit({"file": client.download(kie_task(result), args.output, args.result_index)})
        else:
            emit(result)
            check_kie_task(kie_task(result))
