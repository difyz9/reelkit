"""Authenticated H3 API requests and task polling."""

import json
import sys
import time
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from ..constants import BASE_URL, ENDPOINTS
from ..domain.images import idempotency_key, validate_image_payload
from ..domain.tasks import check_task, task_object
from ..domain.validation import validate_payload
from ..errors import CLIError
from ..urls import http_url
from .downloads import download_video


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise CLIError(f"API returned HTTP {code} redirect; check --base-url")


class Client:
    def __init__(self, token, base_url=BASE_URL, timeout=60):
        self.token = token
        self.base_url = http_url(base_url).rstrip("/")
        parts = urlsplit(self.base_url)
        if parts.query or parts.fragment:
            raise CLIError("--base-url must not contain a query or fragment")
        self.timeout = timeout
        self.opener = build_opener(NoRedirect())

    def request(self, method, path, payload=None, timeout=None, *, idempotency=None):
        if not self.token or not self.token.strip():
            raise CLIError("Set METASO_API_KEY or provide --api-key")
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        request = Request(
            f"{self.base_url}/{path}",
            data=data,
            method=method,
            headers={
                "Authorization": f"Bearer {self.token}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
        )
        if idempotency is not None:
            request.add_header("Idempotency-Key", idempotency_key(idempotency))
        try:
            with self.opener.open(
                request, timeout=self.timeout if timeout is None else timeout
            ) as response:
                body = response.read()
        except HTTPError as exc:
            detail = exc.read(8192).decode("utf-8", errors="replace")
            raise CLIError(f"HTTP {exc.code}: {detail}") from exc
        except (URLError, TimeoutError, HTTPException) as exc:
            raise CLIError(f"API request failed: {exc}") from exc
        try:
            result = json.loads(body)
        except (ValueError, UnicodeError) as exc:
            raise CLIError("API returned invalid JSON") from exc
        if not isinstance(result, dict):
            raise CLIError("API returned a non-object JSON response")
        if result.get("error"):
            raise CLIError(json.dumps(result["error"], ensure_ascii=False))
        base_resp = result.get("base_resp")
        if isinstance(base_resp, dict) and base_resp.get("status_code") not in (None, 0):
            raise CLIError(json.dumps(base_resp, ensure_ascii=False))
        return result

    def submit(self, command, payload, *, idempotency=None):
        if command not in ENDPOINTS:
            raise CLIError(f"Unknown submission command: {command}")
        if command == "image-create":
            validate_image_payload(payload)
        else:
            if idempotency is not None:
                raise CLIError("Idempotency-Key is only documented for image generation")
            validate_payload(command, payload)
        options = {"idempotency": idempotency} if idempotency is not None else {}
        return self.request("POST", ENDPOINTS[command], payload, **options)

    def create(self, payload):
        return self.submit("create", payload)

    def optimize(self, payload):
        return self.submit("optimize", payload)

    def regenerate(self, payload):
        return self.submit("regenerate", payload)

    def create_image(self, payload, *, idempotency=None):
        return self.submit("image-create", payload, idempotency=idempotency)

    def balance(self):
        return self.request("GET", "credits/balance")

    def query(self, task_id, timeout=None, *, task_type="video"):
        if task_type not in ("video", "image"):
            raise CLIError("task_type must be video or image")
        if not task_id.strip():
            raise CLIError("Task ID must not be empty")
        result = self.request(
            "GET", f"query/{task_type}_generation/{quote(task_id, safe='')}", timeout=timeout
        )
        task_object(result)
        return result

    def wait(self, task_id, interval=5, wait_timeout=1800, *, task_type="video"):
        if task_type not in ("video", "image"):
            raise CLIError("task_type must be video or image")
        deadline = time.monotonic() + wait_timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise CLIError(f"Timed out waiting for task {task_id}; query it later")
            options = {"task_type": task_type} if task_type != "video" else {}
            result = self.query(task_id, timeout=min(self.timeout, remaining), **options)
            task = task_object(result)
            check_task(task)
            if time.monotonic() >= deadline:
                raise CLIError(f"Timed out waiting for task {task_id}; query it later")
            if task["status"] == "succeeded":
                return result
            print(f"Task {task_id}: {task['status']}", file=sys.stderr)
            time.sleep(min(interval, max(0, deadline - time.monotonic())))

    def download(self, task, output):
        return download_video(task, output, timeout=self.timeout)
