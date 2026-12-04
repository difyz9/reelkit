"""CLI entry point, exit codes and error reporting."""

import os
import sys

from ..errors import CLIError
from .commands import run
from .parser import make_parser


def main(argv=None):
    args = make_parser().parse_args(argv)
    try:
        run(args)
    except (CLIError, OSError, ValueError, UnicodeError) as exc:
        message = str(exc)
        api_key = getattr(args, "api_key", None)
        key_name = "KIE_API_KEY" if args.command == "kie" else "METASO_API_KEY"
        token = api_key if api_key is not None else os.environ.get(key_name)
        if token:
            message = message.replace(token, "[REDACTED]")
        print(f"Error: {message}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Interrupted; submitted tasks continue on the server", file=sys.stderr)
        return 130
    return 0
