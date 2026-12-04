"""Shared JSON output for provider-specific commands."""

import json


def emit(value):
    print(json.dumps(value, ensure_ascii=False, indent=2))
