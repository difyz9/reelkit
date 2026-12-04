#!/usr/bin/env python3
# SPDX-License-Identifier: Elastic-2.0
"""Local-only diagnostics; does not read credentials or call providers."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[2]
paths = [str(root / "src"), os.environ.get("PYTHONPATH", "")]
result = subprocess.run(
    [sys.executable, "-m", "reelkit.agent", "--root", str(root)],
    cwd=root,
    input=json.dumps({"operation": "doctor"}),
    text=True,
    capture_output=True,
    timeout=30,
    check=False,
    env={**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, paths))},
)
if result.returncode:
    print(result.stdout or result.stderr, file=sys.stderr)
    raise SystemExit(result.returncode)
report = json.loads(result.stdout)
report["data"]["pi"] = shutil.which("pi")
report["data"]["loader_installed"] = (root / ".pi/extensions/reelkit-agent.ts").is_file()
report["data"]["skill_installed"] = (root / ".pi/skills/reelkit-agent/SKILL.md").is_file()
print(json.dumps(report, ensure_ascii=False, indent=2))
