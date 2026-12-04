"""Unauthenticated, atomic image and video downloads from task output URLs."""

import os
import tempfile
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import build_opener

from ..domain.tasks import check_task
from ..errors import CLIError
from ..urls import http_url


def download_video(task, output, timeout=60):
    check_task(task)
    if task["status"] != "succeeded":
        raise CLIError("Task is not finished; use wait or download --wait")
    content = task.get("content")
    url = content.get("url") if isinstance(content, dict) else None
    if not isinstance(url, str) or not url:
        raise CLIError("Task has no content.url (Context IR produces content.prompt)")
    return download_url(url, output, timeout)


def download_url(url, output, timeout=60):
    http_url(url)
    target = Path(output)
    if target.exists():
        raise CLIError(f"Output already exists: {target}")
    # CDN requests use a separate opener and never carry the API key.
    opener = build_opener()
    temporary = None
    try:
        with (
            opener.open(url, timeout=timeout) as response,
            tempfile.NamedTemporaryFile(
                dir=target.parent, prefix=f".{target.name}.", delete=False
            ) as stream,
        ):
            temporary = Path(stream.name)
            total = 0
            while chunk := response.read(1024 * 1024):
                stream.write(chunk)
                total += len(chunk)
            expected = response.headers.get("Content-Length")
            if total == 0 or (expected is not None and total != int(expected)):
                raise CLIError("Empty or incomplete media download")
        # link() publishes the complete file without overwriting an existing file.
        os.link(temporary, target)
    except HTTPError as exc:
        raise CLIError(f"Download returned HTTP {exc.code}") from exc
    except (URLError, TimeoutError, HTTPException) as exc:
        raise CLIError(f"Download failed: {exc}") from exc
    finally:
        if temporary is not None:
            temporary.unlink()
    return str(target.resolve())
