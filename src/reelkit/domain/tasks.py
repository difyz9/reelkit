"""Normalize task responses and surface failed task states."""

import json

from ..errors import CLIError


def task_object(response):
    task = response.get("task", response)
    if not isinstance(task, dict) or task.get("status") not in (
        "queued",
        "running",
        "succeeded",
        "failed",
        "cancelled",
    ):
        raise CLIError("Invalid task response: missing or unknown task.status")
    return task


def check_task(task):
    if task["status"] in ("failed", "cancelled"):
        raise CLIError(
            f"Task {task.get('id', '')} {task['status']}: "
            f"{json.dumps(task.get('error') or task.get('error_message') or {}, ensure_ascii=False)}"
        )
