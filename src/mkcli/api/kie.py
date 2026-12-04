"""KIE task API with separate credentials, discovery gates and result handling."""

import math
import sys
import time
from urllib.parse import unquote, urlencode

from ..domain.kie import (
    KIE_BASE_URL,
    KIE_CREATE_PATH,
    check_kie_task,
    kie_task,
    result_urls,
    validate_kie_payload,
)
from ..errors import CLIError
from .client import Client
from .downloads import download_url


def resolve_ref(document, schema):
    seen = set()
    while isinstance(schema, dict) and "$ref" in schema:
        reference = schema["$ref"]
        if not isinstance(reference, str) or not reference.startswith("#/") or reference in seen:
            raise CLIError("Invalid or cyclic KIE schema reference")
        seen.add(reference)
        schema = document
        try:
            for part in reference[2:].split("/"):
                schema = schema[unquote(part).replace("~1", "/").replace("~0", "~")]
        except (KeyError, TypeError) as exc:
            raise CLIError(f"Unresolved KIE schema reference: {reference}") from exc
    if not isinstance(schema, dict):
        raise CLIError("Invalid KIE schema object")
    return schema


def check_schema_fields(document, schema, value, location):
    schema = resolve_ref(document, schema)
    if any(key in schema for key in ("oneOf", "anyOf", "allOf")):
        raise CLIError("KIE live schema uses an unsupported alternative input shape")
    if not isinstance(value, dict):
        raise CLIError(f"{location} must be an object")
    required = schema.get("required", [])
    properties = schema.get("properties", {})
    if not isinstance(required, list) or any(not isinstance(field, str) for field in required):
        raise CLIError("KIE schema required fields must be a string array")
    if not isinstance(properties, dict):
        raise CLIError("KIE schema properties must be an object")
    for field in required:
        if field not in value:
            raise CLIError(f"Live KIE schema requires {location}.{field}")
    for field, field_schema in properties.items():
        if field not in value:
            continue
        field_schema = resolve_ref(document, field_schema)
        actual = value[field]
        if "enum" in field_schema and actual not in field_schema["enum"]:
            raise CLIError(f"Live KIE schema rejects {location}.{field}")
        if field_schema.get("type") == "object":
            check_schema_fields(document, field_schema, actual, f"{location}.{field}")
        if isinstance(actual, str) and (
            len(actual) < field_schema.get("minLength", 0)
            or len(actual) > field_schema.get("maxLength", math.inf)
        ):
            raise CLIError(f"Live KIE schema rejects length of {location}.{field}")
        if isinstance(actual, list) and (
            len(actual) < field_schema.get("minItems", 0)
            or len(actual) > field_schema.get("maxItems", math.inf)
        ):
            raise CLIError(f"Live KIE schema rejects count of {location}.{field}")


class KieClient:
    def __init__(self, token, base_url=KIE_BASE_URL, timeout=60):
        self._transport = Client(token, base_url, timeout)
        self.token = token
        self.base_url = self._transport.base_url
        self.timeout = timeout
        self.last_discovery = None

    def request(self, method, path, payload=None, timeout=None):
        if not self.token or not self.token.strip():
            raise CLIError("Set KIE_API_KEY or provide --api-key to the kie command")
        result = self._transport.request(method, path.lstrip("/"), payload, timeout=timeout)
        if type(result.get("code")) is not int or result["code"] != 200:
            raise CLIError(f"KIE code {result.get('code')}: {result.get('msg', 'missing message')}")
        if "data" not in result:
            raise CLIError("KIE response is missing data")
        return result

    def discovery(self, path):
        if self.last_discovery is not None:
            remaining = 1.1 - (time.monotonic() - self.last_discovery)
            if remaining > 0:
                time.sleep(remaining)
        self.last_discovery = time.monotonic()
        return self.request("GET", path)

    def models(self, query="gpt-image-2"):
        result = self.discovery("/api/v1/models?" + urlencode({"q": query}))
        data = result["data"]
        if not isinstance(data, dict) or not isinstance(data.get("models"), list):
            raise CLIError("KIE catalog has no models array")
        return result

    def schema(self, model):
        result = self.discovery(f"/api/v1/models/{model}/schema")
        data = result["data"]
        if not isinstance(data, dict) or not isinstance(data.get("openapi"), dict):
            raise CLIError("KIE model OpenAPI is unavailable; submission is blocked")
        return result

    def balance(self):
        result = self.request("GET", "/api/v1/chat/credit")
        credits = result["data"]
        if type(credits) not in (int, float) or not math.isfinite(credits) or credits < 0:
            raise CLIError("KIE credit response must contain a non-negative number")
        return result

    def preflight(self, payload):
        validate_kie_payload(payload)
        model = payload["model"]
        catalog = self.models(model)["data"]["models"]
        matches = [
            item for item in catalog if isinstance(item, dict) and item.get("model") == model
        ]
        if len(matches) != 1:
            raise CLIError(f"KIE model {model} is not uniquely present in the current catalog")
        document = self.schema(model)["data"]["openapi"]
        paths = document.get("paths")
        if not isinstance(paths, dict) or KIE_CREATE_PATH not in paths:
            raise CLIError("KIE live schema does not expose the supported task creation path")
        try:
            operation = paths[KIE_CREATE_PATH]["post"]
            body = operation["requestBody"]["content"]["application/json"]["schema"]
        except (KeyError, TypeError) as exc:
            raise CLIError("KIE live schema has no JSON POST request body") from exc
        body = resolve_ref(document, body)
        if (
            not isinstance(body.get("properties"), dict)
            or not {"model", "input"} <= body["properties"].keys()
        ):
            raise CLIError("KIE live schema does not describe model and input fields")
        check_schema_fields(document, body, payload, "request")
        credits = self.balance()["data"]
        if credits == 0:
            raise CLIError("KIE credit balance is zero; submission is blocked")
        return {"model": model, "credits": credits, "pricingDesc": matches[0].get("pricingDesc")}

    def create(self, payload):
        checked = self.preflight(payload)
        print(f"KIE available credits: {checked['credits']}", file=sys.stderr)
        pricing = checked["pricingDesc"]
        if isinstance(pricing, str) and pricing.strip():
            print(f"KIE catalog price: {pricing}", file=sys.stderr)
        else:
            print(
                "Warning: KIE catalog has no price description; no cost estimate is available",
                file=sys.stderr,
            )
        result = self.request("POST", KIE_CREATE_PATH, payload)
        data = result["data"]
        if (
            not isinstance(data, dict)
            or not isinstance(data.get("taskId"), str)
            or not data["taskId"].strip()
        ):
            raise CLIError("KIE create response is missing data.taskId")
        return result

    def query(self, task_id, timeout=None):
        if not isinstance(task_id, str) or not task_id.strip():
            raise CLIError("KIE task ID must not be empty")
        result = self.request(
            "GET", "/api/v1/jobs/recordInfo?" + urlencode({"taskId": task_id}), timeout=timeout
        )
        kie_task(result)
        return result

    def wait(self, task_id, interval=3, wait_timeout=300):
        if any(
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            or value <= 0
            for value in (interval, wait_timeout)
        ):
            raise CLIError("interval and wait_timeout must be finite positive numbers")
        deadline = time.monotonic() + wait_timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise CLIError(f"Timed out waiting for KIE task {task_id}; query it later")
            result = self.query(task_id, timeout=min(self.timeout, remaining))
            task = kie_task(result)
            check_kie_task(task)
            if time.monotonic() >= deadline:
                raise CLIError(f"Timed out waiting for KIE task {task_id}; query it later")
            if task["state"] == "success":
                return result
            print(f"KIE task {task_id}: {task['state']}", file=sys.stderr)
            time.sleep(min(interval, max(0, deadline - time.monotonic())))

    def download(self, task, output, index=0):
        urls = result_urls(task)
        if type(index) is not int or not 0 <= index < len(urls):
            raise CLIError(f"result-index must be between 0 and {len(urls) - 1}")
        return download_url(urls[index], output, self.timeout)
