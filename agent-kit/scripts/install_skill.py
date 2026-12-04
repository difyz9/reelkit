#!/usr/bin/env python3
# SPDX-License-Identifier: Elastic-2.0
"""Adapted DramaClaw installation pattern: project-local Pi resources, no overwrite."""

import argparse
import os
import shutil
from pathlib import Path


def install(root):
    root = Path(root).resolve()
    kit = root / "agent-kit"
    source = kit / "skills" / "reelkit-agent"
    target = root / ".pi" / "skills" / "reelkit-agent"
    loader = root / ".pi" / "extensions" / "reelkit-agent.ts"
    extension = kit / "hosts" / "pi" / "extension.ts"
    relative = os.path.relpath(extension, loader.parent).replace(os.sep, "/")
    content = f'export {{ default }} from "{relative}";\n'
    for path in (root / ".pi", target.parent, target, loader.parent, loader):
        if path.is_symlink():
            raise ValueError(f"Refusing to install through symlink: {path}")
    if target.exists() and (target / "SKILL.md").read_bytes() != (source / "SKILL.md").read_bytes():
        raise ValueError("Installed skill differs; review it manually instead of overwriting")
    if loader.exists() and loader.read_text(encoding="utf-8") != content:
        raise ValueError("Pi extension loader differs; refusing to overwrite")
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(source, target)
    if not loader.exists():
        loader.parent.mkdir(parents=True, exist_ok=True)
        loader.write_text(content, encoding="utf-8")
    return {"skill": str(target), "extension": str(loader)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", choices=("pi",), default="pi")
    args = parser.parse_args()
    try:
        print(install(Path(__file__).resolve().parents[2]))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
