"""One input JSON document, one output JSON document; diagnostics use stderr."""

import argparse
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

from ..errors import CLIError
from .bridge import Bridge
from .credentials import redact


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=str(Path.cwd()))
    args = parser.parse_args(argv)
    try:
        raw = sys.stdin.read(256 * 1024 + 1)
        if len(raw.encode("utf-8")) > 256 * 1024:
            raise CLIError("Agent request exceeds 256 KiB")
        request = json.loads(raw)
        result = Bridge(args.root).dispatch(request)
        output = json.dumps({"ok": True, "data": result}, ensure_ascii=False, allow_nan=False)
    except (CLIError, OSError, ValueError, sqlite3.Error, subprocess.TimeoutExpired) as exc:
        message = redact(str(exc))
        print(json.dumps({"ok": False, "error": message}, ensure_ascii=False))
        print(f"Agent error: {message}", file=sys.stderr)
        return 1
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
