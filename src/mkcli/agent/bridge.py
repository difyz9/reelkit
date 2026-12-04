"""Fixed operations over the existing Python APIs, not arbitrary CLI execution."""

import hashlib
import json
import math
import os
import shutil
import subprocess
from pathlib import Path

from ..api.client import Client
from ..api.kie import KieClient
from ..domain.images import validate_image_payload
from ..domain.kie import (
    KIE_MODELS,
    check_kie_task,
    kie_task,
    validate_kie_payload,
)
from ..domain.storyboard import compile_spec
from ..domain.tasks import check_task, task_object
from ..domain.validation import validate_payload
from ..errors import CLIError
from .credentials import load_credentials
from .store import RequestStore


def reject_secrets(value):
    if isinstance(value, dict):
        for name, child in value.items():
            if not isinstance(name, str):
                raise CLIError("JSON object keys must be strings")
            normalized = "".join(char for char in name.lower() if char.isalnum())
            if normalized in {
                "apikey",
                "authorization",
                "password",
                "secret",
                "token",
                "accesstoken",
                "bearertoken",
                "credentialsecret",
                "refreshtoken",
                "idtoken",
                "kieapikey",
                "metasoapikey",
                "xapikey",
                "apisecret",
                "clientsecret",
            }:
                raise CLIError("Credentials must not appear in agent requests")
            reject_secrets(child)
    elif isinstance(value, list):
        for child in value:
            reject_secrets(child)


def positive(value, field, maximum):
    if type(value) not in (int, float) or not math.isfinite(value) or not 0 < value <= maximum:
        raise CLIError(f"{field} must be positive and at most {maximum}")
    return value


class Bridge:
    def __init__(self, root):
        self.root = Path(root).resolve()
        if not self.root.is_dir():
            raise CLIError("Project root must be an existing directory")
        self.store = RequestStore(self.root)

    def client(self, provider):
        if provider not in ("kie", "metaso"):
            raise CLIError("provider must be metaso or kie")
        load_credentials(self.root)
        if provider == "kie":
            return KieClient(os.environ.get("KIE_API_KEY"))
        if provider == "metaso":
            return Client(os.environ.get("METASO_API_KEY"))
        raise CLIError("provider must be metaso or kie")

    def prepare(self, args):
        provider, command, payload = args.get("provider"), args.get("command"), args.get("payload")
        if not isinstance(payload, dict):
            raise CLIError("payload must be an object")
        reject_secrets(payload)
        if (
            len(json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8"))
            > 128 * 1024
        ):
            raise CLIError(
                "Agent payload exceeds 128 KiB; use public reference URLs instead of embedded files"
            )
        if provider == "kie" and command == "create":
            validate_kie_payload(payload)
        elif provider == "metaso" and command in (
            "create",
            "optimize",
            "regenerate",
            "image-create",
        ):
            if command == "image-create":
                validate_image_payload(payload)
            else:
                validate_payload(command, payload)
        else:
            raise CLIError("Unsupported provider/command combination")
        return self.store.prepare(provider, command, payload)

    def preflight(self, record):
        client = self.client(record["provider"])
        if record["provider"] == "kie":
            pricing = client.preflight(record["payload"])
        else:
            balance = client.balance().get("balance")
            if type(balance) not in (int, float) or not math.isfinite(balance) or balance <= 0:
                raise CLIError("Metaso balance must be a positive number")
            pricing = {
                "credits": balance,
                "pricingDesc": "Metaso has no quote API here. Check current official pricing; "
                "this adapter cannot enforce a spending cap.",
            }
        return {"request": record, "pricing": pricing, "approval_required": True}

    def submit(self, args):
        if args.get("approved") is not True:
            raise CLIError(
                "Submission requires explicit host UI approval; headless submission is forbidden"
            )
        record = self.store.get(args.get("request_id"))
        if record["task_id"]:
            return record
        client = self.client(record["provider"])
        self.store.claim(record["request_id"])
        try:
            if record["provider"] == "kie":
                result = client.create(record["payload"])
                data = result.get("data")
                task_id = data.get("taskId") if isinstance(data, dict) else None
            else:
                result = client.submit(record["command"], record["payload"])
                task_id = result.get("task_id")
            if not isinstance(task_id, str) or not task_id.strip():
                raise CLIError(
                    "Submission returned no task ID; reconcile manually, do not resubmit"
                )
            self.store.accepted(record["request_id"], task_id, result)
        except (CLIError, OSError, ValueError):
            self.store.unknown(record["request_id"])
            raise
        return self.store.get(record["request_id"])

    def query(self, record, args):
        if not record["task_id"]:
            raise CLIError("No task_id is recorded; reconcile an unknown submission manually")
        client = self.client(record["provider"])
        options = {}
        if record["provider"] == "metaso":
            options["task_type"] = "image" if record["command"] == "image-create" else "video"
        if args.get("wait", False):
            interval = positive(args.get("interval", 5), "interval", 60)
            timeout = positive(args.get("wait_timeout", 300), "wait_timeout", 1800)
            return client.wait(record["task_id"], interval, timeout, **options)
        result = client.query(record["task_id"], **options)
        if record["provider"] == "kie":
            check_kie_task(kie_task(result))
        else:
            check_task(task_object(result))
        return result

    def output_path(self, value):
        if not isinstance(value, str) or not value:
            raise CLIError("path must be a non-empty string under outputs/")
        folder = self.root / "outputs"
        if folder.is_symlink():
            raise CLIError("outputs/ must not be a symlink")
        target = (self.root / value).resolve()
        try:
            target.relative_to(folder)
        except ValueError as exc:
            raise CLIError("Only files under this project's outputs/ are allowed") from exc
        if target == folder:
            raise CLIError("path must name a file, not outputs/")
        return target

    def download(self, record, args):
        index = args.get("result_index", 0)
        if type(index) is not int or index < 0:
            raise CLIError("result_index must be a non-negative integer")
        if record["provider"] != "kie" and index:
            raise CLIError("result_index is supported only for KIE")
        image = record["provider"] == "kie" or record["command"] == "image-create"
        suffix = ".png" if record["provider"] == "kie" else ".jpg" if image else ".mp4"
        target = self.output_path(args.get("path", f"outputs/{record['request_id']}{suffix}"))
        if target.exists():
            raise CLIError("Output already exists; download never overwrites")
        result = self.query(record, args)
        target.parent.mkdir(parents=True, exist_ok=True)
        client = self.client(record["provider"])
        if record["provider"] == "kie":
            output = client.download(kie_task(result), target, index)
        else:
            output = client.download(task_object(result), target)
        self.store.downloaded(record["request_id"], output)
        return {"path": output, "response": result}

    def inspect(self, args):
        target = self.output_path(args.get("path"))
        if not target.is_file():
            raise CLIError("Media file does not exist")
        if not shutil.which("ffprobe"):
            raise CLIError("ffprobe is required for media inspection")
        result = subprocess.run(
            ["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(target)],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        if result.returncode:
            raise CLIError(f"ffprobe failed: {result.stderr.strip()}")
        digest = hashlib.sha256()
        with target.open("rb") as stream:
            while chunk := stream.read(1024 * 1024):
                digest.update(chunk)
        return {
            "path": str(target),
            "size": target.stat().st_size,
            "sha256": digest.hexdigest(),
            "media": json.loads(result.stdout),
        }

    def dispatch(self, args):
        if not isinstance(args, dict):
            raise CLIError("Agent request must be a JSON object")
        reject_secrets(args)
        operation = args.get("operation")
        fields = {
            "prepare": {"provider", "command", "payload"},
            "preflight": {"request_id"},
            "submit": {"request_id", "approved"},
            "query": {"request_id", "wait", "interval", "wait_timeout"},
            "download": {"request_id", "path", "wait", "interval", "wait_timeout", "result_index"},
            "balance": {"provider"},
            "models": set(),
            "schema": {"model"},
            "prompt": {"spec"},
            "inspect": {"path"},
            "jobs": set(),
            "doctor": set(),
        }
        if not isinstance(operation, str) or operation not in fields:
            raise CLIError("Unknown agent operation")
        if args.keys() - fields[operation] - {"operation"}:
            raise CLIError("Unknown field for this agent operation")
        if "wait" in args and type(args["wait"]) is not bool:
            raise CLIError("wait must be a boolean")
        for field, maximum in (("interval", 60), ("wait_timeout", 1800)):
            if field in args:
                positive(args[field], field, maximum)
        if operation == "prepare":
            return self.prepare(args)
        if operation == "submit":
            return self.submit(args)
        if operation in ("preflight", "query", "download"):
            record = self.store.get(args.get("request_id"))
            if operation == "preflight":
                return self.preflight(record)
            return self.query(record, args) if operation == "query" else self.download(record, args)
        if operation == "balance":
            return self.client(args.get("provider")).balance()
        if operation == "models":
            return self.client("kie").models()
        if operation == "schema":
            if args.get("model") not in KIE_MODELS:
                raise CLIError("Unsupported KIE model")
            return self.client("kie").schema(args["model"])
        if operation == "prompt":
            compiled = compile_spec(args.get("spec"))
            return {
                "mode": compiled.mode,
                "payload": compiled.payload,
                "warnings": compiled.warnings,
            }
        if operation == "inspect":
            return self.inspect(args)
        if operation == "jobs":
            return self.store.list()
        return {
            "root": str(self.root),
            "python_api": True,
            "database": str(self.store.path),
            "dotenv_present": (self.root / ".env").is_file(),
            "ffprobe": bool(shutil.which("ffprobe")),
            "ffmpeg": bool(shutil.which("ffmpeg")),
            "paid_generation": "requires interactive Pi approval",
        }
