"""Command orchestration and JSON output."""

import os
import sys
from pathlib import Path

from ..api.client import Client
from ..constants import ENDPOINTS
from ..domain.images import idempotency_key
from ..domain.payloads import build_payload, compile_spec_args
from ..domain.storyboard import compile_spec, load_spec
from ..domain.tasks import check_task, task_object
from ..errors import CLIError
from .kie import run_kie
from .output import emit


def run(args):
    if args.command == "kie":
        return run_kie(args)
    if args.command == "image":
        args.command = f"image-{args.image_command}"
    if args.command == "prompt":
        try:
            compiled = compile_spec(load_spec(args.spec))
        except (CLIError, OSError, ValueError, UnicodeError) as exc:
            if args.prompt_command == "lint":
                emit({"valid": False, "errors": [str(exc)], "warnings": []})
            raise
        if args.prompt_command == "build":
            emit({"mode": compiled.mode, "prompt": compiled.prompt, "warnings": compiled.warnings})
        else:
            emit(
                {"valid": True, "mode": compiled.mode, "errors": [], "warnings": compiled.warnings}
            )
        return
    if getattr(args, "spec", None) is not None:
        compiled = compile_spec_args(args)
        for warning in compiled.warnings:
            print(f"Warning: {warning}", file=sys.stderr)
        payload = compiled.payload
    else:
        payload = build_payload(args) if args.command in ENDPOINTS else None
    token = args.api_key if args.api_key is not None else os.environ.get("METASO_API_KEY")
    client = Client(token, args.base_url, args.timeout)
    task_options = {"task_type": "image"} if args.command.startswith("image-") else {}
    if payload is not None:
        path = ENDPOINTS[args.command]
        key = getattr(args, "idempotency_key", None)
        if key is not None:
            key = idempotency_key(key)
        if args.dry_run:
            preview = {"method": "POST", "url": f"{client.base_url}/{path}", "body": payload}
            if key is not None:
                preview["headers"] = {"Idempotency-Key": key}
            emit(preview)
            return
        output = getattr(args, "output", None)
        if output is not None:
            if not output or not Path(output).parent.is_dir():
                raise CLIError("Output must name a file in an existing directory")
            if Path(output).exists():
                raise CLIError(f"Output already exists: {output}")
        result = client.submit(args.command, payload, idempotency=key)
        task_id = result.get("task_id")
        if not isinstance(task_id, str) or not task_id.strip():
            raise CLIError("Create response is missing a non-empty task_id")
        emit(result)
        if args.wait or output:
            print(f"Created task {task_id}; waiting", file=sys.stderr)
            result = client.wait(task_id, args.interval, args.wait_timeout, **task_options)
            emit(result)
            if output:
                emit({"file": client.download(task_object(result), output)})
        return
    if args.command == "balance":
        emit(client.balance())
        return
    if args.command in ("wait", "image-wait") or (
        args.command in ("download", "image-download") and args.wait
    ):
        result = client.wait(args.task_id, args.interval, args.wait_timeout, **task_options)
    else:
        result = client.query(args.task_id, **task_options)
    if args.command in ("download", "image-download"):
        emit({"file": client.download(task_object(result), args.output)})
    else:
        emit(result)
        check_task(task_object(result))
