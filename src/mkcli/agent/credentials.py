"""Load only media provider credentials; never evaluate dotenv content."""

import os
import shlex

from ..errors import CLIError

KEY_NAMES = ("METASO_API_KEY", "KIE_API_KEY")


def load_credentials(root):
    path = root / ".env"
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith("export "):
            line = line[7:].lstrip()
        name, separator, value = line.partition("=")
        name = name.strip()
        if not separator or name not in KEY_NAMES or name in os.environ:
            continue
        try:
            values = shlex.split(value, comments=True)
        except ValueError as exc:
            raise CLIError(f"Invalid literal for {name} in .env") from exc
        if len(values) != 1 or not values[0]:
            raise CLIError(f"{name} in .env must be a single non-empty literal")
        os.environ[name] = values[0]


def redact(message):
    for name in KEY_NAMES:
        token = os.environ.get(name)
        if token:
            message = message.replace(token, "[REDACTED]")
    return message
