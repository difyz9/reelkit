"""URL validation shared by payloads and HTTP clients."""

from urllib.parse import urlsplit

from .errors import CLIError


def http_url(value):
    parts = urlsplit(value)
    if parts.scheme not in ("https", "http") or not parts.hostname:
        raise CLIError("Expected an absolute HTTP(S) URL")
    if parts.username is not None or parts.password is not None:
        raise CLIError("URLs must not contain credentials")
    return value
