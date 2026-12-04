#!/usr/bin/env python3
"""Check whether a PyPI trusted publisher matches this GitHub Actions run.

Usage: check_publisher.py <audience> <mint-endpoint> <environment>

Requests a GitHub OIDC ID token for the given audience, prints its claims and
exchanges it for a PyPI upload token. HTTP 200 means every claim matched a
configured publisher; ``invalid-publisher`` means no publisher matches this
run (owner, repository, workflow filename or environment is wrong).
"""

import base64
import json
import os
import sys
import urllib.error
import urllib.request

TIMEOUT = 30


def request_id_token(audience):
    url = os.environ.get("ACTIONS_ID_TOKEN_REQUEST_URL")
    token = os.environ.get("ACTIONS_ID_TOKEN_REQUEST_TOKEN")
    if not url or not token:
        raise RuntimeError(
            "ACTIONS_ID_TOKEN_REQUEST_URL/TOKEN are missing; the job needs 'permissions: id-token: write'"
        )
    separator = "&" if "?" in url else "?"
    request = urllib.request.Request(
        f"{url}{separator}audience={audience}",
        headers={"Authorization": f"bearer {token}"},
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        return json.load(response)["value"]


def decode_claims(jwt):
    payload = jwt.split(".")[1]
    payload += "=" * (-len(payload) % 4)
    return json.loads(base64.urlsafe_b64decode(payload))


def mint_token(endpoint, jwt):
    request = urllib.request.Request(
        endpoint,
        data=json.dumps({"token": jwt}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as exc:
        try:
            body = json.loads(exc.read() or b"{}")
        except ValueError:
            body = {}
        return exc.code, body


def describe(body):
    if isinstance(body, dict):
        if body.get("errors"):
            return "; ".join(
                f"{item.get('code')}: {item.get('description')}"
                for item in body["errors"]
                if isinstance(item, dict)
            )
        return body.get("message") or json.dumps(body, ensure_ascii=False)
    return str(body)


def main(argv):
    if len(argv) != 4:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    audience, endpoint, environment = argv[1:]
    try:
        jwt = request_id_token(audience)
    except (RuntimeError, ValueError, KeyError, OSError) as exc:
        print(f"::error::{audience}: could not obtain a GitHub ID token: {exc}")
        return 1

    claims = decode_claims(jwt)
    print(f"# {audience} claims")
    for key in ("sub", "repository", "repository_owner", "workflow_ref", "environment", "ref"):
        print(f"  {key}: {claims.get(key, 'MISSING')}")

    status, body = mint_token(endpoint, jwt)
    if status == 200:
        print(
            f"::notice::{audience}: trusted publisher OK — a tag push will publish without a token"
        )
        return 0

    print(f"::error::{audience}: OIDC exchange failed (HTTP {status}): {describe(body)}")
    print(
        f"::notice::{audience}: expected publisher — owner difyz9, repository reelkit, "
        f"workflow publish.yml, environment {environment}"
    )
    print(
        f"::notice::{audience}: add it at the index's Settings → Publishing page, or set PYPI_API_TOKEN"
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
