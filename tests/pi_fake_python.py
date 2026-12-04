#!/usr/bin/env python3
"""Pi approval smoke-test fixture; intercept paid operations instead of networking."""

import json
import subprocess
import sys
from pathlib import Path

request = json.load(sys.stdin)
if request["operation"] in ("preflight", "submit"):
    with Path("approval-calls.jsonl").open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(request) + "\n")
    if request["operation"] == "preflight":
        data = {
            "request": {
                "request_id": request["request_id"],
                "payload": {"prompt": "frozen fixture"},
            },
            "pricing": {"pricingDesc": "Fixture only; no billing"},
            "approval_required": True,
        }
    else:
        data = {"request_id": request["request_id"], "status": "submitted", "task_id": "fake-task"}
    print(json.dumps({"ok": True, "data": data}))
else:
    result = subprocess.run(
        [sys.executable, *sys.argv[1:]],
        input=json.dumps(request),
        text=True,
        capture_output=True,
        check=False,
    )
    sys.stdout.write(result.stdout)
    sys.stderr.write(result.stderr)
    raise SystemExit(result.returncode)
