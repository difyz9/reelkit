#!/usr/bin/env python3
# SPDX-License-Identifier: Elastic-2.0
"""Launch Pi with only the kit tools, without unrelated extensions or MCP servers."""

import os
import sys
from pathlib import Path

kit = Path(__file__).resolve().parents[1]
os.chdir(kit.parent)
os.execvp(
    "pi",
    [
        "pi",
        "--no-extensions",
        "--no-builtin-tools",
        "--no-mcp",
        "--no-skills",
        "--no-context-files",
        "-e",
        str(kit / "hosts" / "pi" / "extension.ts"),
        "--append-system-prompt",
        str(kit / "skills" / "reelkit-agent" / "SKILL.md"),
        *sys.argv[1:],
    ],
)
