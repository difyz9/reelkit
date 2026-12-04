"""Command-line and library client for Metaso MiniMax H3 and KIE media APIs.

The import surface below is the supported public API. Command-line entry
points live in :mod:`reelkit.cli`; the JSON subprocess protocol used by
agent hosts lives in :mod:`reelkit.agent`.
"""

from ._version import __version__
from .api.client import Client, NoRedirect
from .api.kie import KieClient
from .cli import main
from .cli.commands import emit, run
from .cli.parser import make_parser, positive_number
from .constants import BASE_URL, ENDPOINTS, RATIOS, RESOLUTIONS, VIDEO_MODELS
from .domain.payloads import build_payload
from .domain.tasks import check_task, task_object
from .domain.validation import validate_payload
from .errors import CLIError
from .urls import http_url

__all__ = [
    "BASE_URL",
    "ENDPOINTS",
    "RATIOS",
    "RESOLUTIONS",
    "VIDEO_MODELS",
    "CLIError",
    "Client",
    "KieClient",
    "NoRedirect",
    "__version__",
    "build_payload",
    "check_task",
    "emit",
    "http_url",
    "main",
    "make_parser",
    "positive_number",
    "run",
    "task_object",
    "validate_payload",
]
