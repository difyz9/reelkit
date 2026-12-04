import contextlib
import io
import json
import os
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from reelkit import CLIError, main, make_parser
from reelkit.api.kie import KieClient
from reelkit.domain.kie import (
    KIE_25_RATIOS,
    KIE_CREATE_PATH,
    KIE_IMAGE_25_MODELS,
    KIE_MODELS,
    KIE_SOUNDS_MODEL,
    build_kie_payload,
    result_urls,
    validate_kie_payload,
)


def envelope(data, code=200, msg="success"):
    return {"code": code, "msg": msg, "data": data}


def live_schema(model=None):
    return {
        "paths": {
            KIE_CREATE_PATH: {
                "post": {
                    "requestBody": {
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "required": ["model", "input"],
                                    "properties": {
                                        "model": {
                                            "type": "string",
                                            "enum": [model] if model else list(KIE_MODELS),
                                        },
                                        "input": {"$ref": "#/components/schemas/input%20schema%20"},
                                    },
                                }
                            },
                        }
                    }
                }
            }
        },
        "components": {
            "schemas": {
                "input schema ": {
                    "type": "object",
                    "required": ["prompt"],
                    "properties": {
                        "prompt": {"type": "string", "minLength": 1, "maxLength": 20000}
                    },
                }
            }
        },
    }


class KieTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.catalog = envelope(
            {
                "models": [
                    {"model": model, "pricingDesc": "Consult the account's current price"}
                    for model in KIE_MODELS
                ]
            }
        )
        self.schema_response = envelope({"openapi": live_schema()})
        self.creation = envelope({"taskId": "task-1", "recordId": "not-the-task-id"})
        self.credit_response = envelope(100)
        self.task_states = [envelope({"taskId": "task-1", "state": "success"})]
        self.raw_response = None
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                self.respond()

            def do_POST(self):
                self.respond()

            def respond(self):
                body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                owner.calls.append((self.command, self.path, dict(self.headers), body))
                path = urlsplit(self.path).path
                if path == "/media":
                    data = b"test-image"
                elif owner.raw_response is not None:
                    data = owner.raw_response
                else:
                    if path == "/api/v1/models":
                        result = owner.catalog
                    elif path.endswith("/schema"):
                        result = owner.schema_response
                    elif path == "/api/v1/chat/credit":
                        result = owner.credit_response
                    elif path == KIE_CREATE_PATH:
                        result = owner.creation
                    elif path == "/api/v1/jobs/recordInfo":
                        result = owner.task_states[0]
                        if len(owner.task_states) > 1:
                            owner.task_states.pop(0)
                    else:
                        self.send_error(404)
                        return
                    data = json.dumps(result).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        self.client = KieClient("kie-test-key", self.url)
        self.addCleanup(self.close_server)

    def close_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def cli(self, arguments):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = main(["kie", *arguments, "--base-url", self.url])
        return code, stdout.getvalue(), stderr.getvalue()

    def payload(self, **fields):
        result = {"model": KIE_MODELS[0], "input": {"prompt": "test", "resolution": "1K"}}
        result["input"].update(fields)
        return result

    def test_offline_create_and_edit_previews(self):
        with patch.dict(os.environ, {}, clear=True):
            for images, expected in (
                ([], KIE_MODELS[0]),
                (["--image", "https://example.com/a.png"], KIE_MODELS[1]),
            ):
                with self.subTest(model=expected):
                    code, output, error = self.cli(
                        ["create", "--prompt", "draw a cat", "--dry-run", *images]
                    )
                    self.assertEqual(code, 0, error)
                    preview = json.loads(output)
                    self.assertEqual(preview["url"], self.url + KIE_CREATE_PATH)
                    self.assertEqual(preview["body"]["model"], expected)
                    self.assertEqual(preview["body"]["input"]["resolution"], "1K")
                    self.assertNotIn("Authorization", output)
        self.assertEqual(self.calls, [])

    def test_sounds_preview_and_parameter_validation(self):
        code, output, error = self.cli(
            [
                "sounds",
                "--prompt",
                "warm ambient loop",
                "--sound-model",
                "V6_MINI",
                "--loop",
                "--tempo",
                "120",
                "--key",
                "D#m",
                "--grab-lyrics",
                "--callback-url",
                "https://example.com/callback",
                "--dry-run",
            ]
        )
        self.assertEqual(code, 0, error)
        self.assertEqual(
            json.loads(output)["body"],
            {
                "model": KIE_SOUNDS_MODEL,
                "input": {
                    "prompt": "warm ambient loop",
                    "model": "V6_MINI",
                    "sound_loop": True,
                    "sound_tempo": 120,
                    "sound_key": "D#m",
                    "grab_lyrics": True,
                },
                "callBackUrl": "https://example.com/callback",
            },
        )
        self.assertEqual(self.calls, [])
        for field, value in (
            ("prompt", ""),
            ("prompt", "x" * 501),
            ("model", "bad"),
            ("sound_tempo", 0),
            ("sound_tempo", 301),
            ("sound_tempo", True),
            ("sound_loop", "true"),
            ("grab_lyrics", 1),
            ("sound_key", "bad"),
        ):
            inputs = {"prompt": "sound", "model": "V6", field: value}
            with self.subTest(field=field, value=value), self.assertRaises(CLIError):
                validate_kie_payload({"model": KIE_SOUNDS_MODEL, "input": inputs})
        for tempo in (1, 300):
            validate_kie_payload(
                {
                    "model": KIE_SOUNDS_MODEL,
                    "input": {
                        "prompt": "x" * 500,
                        "model": "V6",
                        "sound_tempo": tempo,
                    },
                }
            )

    def test_sounds_create_wait_download_and_result_shapes(self):
        self.catalog = envelope(
            {"models": [{"model": KIE_SOUNDS_MODEL, "pricingDesc": "test price"}]}
        )
        schema = live_schema(KIE_SOUNDS_MODEL)
        schema["components"]["schemas"]["input schema "]["required"] = ["prompt", "model"]
        self.schema_response = envelope({"openapi": schema})
        tracks = [
            {"audio_url": self.url + "/media?track=0"},
            {"audio_url": self.url + "/media?track=1"},
        ]
        self.task_states = [
            envelope(
                {
                    "taskId": "task-1",
                    "model": KIE_SOUNDS_MODEL,
                    "state": "success",
                    "response": {"data": tracks},
                    "creditsConsumed": 1,
                }
            )
        ]
        with tempfile.TemporaryDirectory() as folder, patch("reelkit.api.kie.time.sleep"):
            output = Path(folder) / "sound.mp3"
            code, stdout, error = self.cli(
                [
                    "sounds",
                    "--prompt",
                    "ambient",
                    "--api-key",
                    "test",
                    "--output",
                    str(output),
                    "--result-index",
                    "1",
                ]
            )
            self.assertEqual(code, 0, error)
            self.assertEqual(output.read_bytes(), b"test-image")
            self.assertIn('"creditsConsumed": 1', stdout)
            self.assertEqual(parse_qs(urlsplit(self.calls[0][1]).query), {"q": [KIE_SOUNDS_MODEL]})
            self.assertEqual(
                json.loads(next(call[3] for call in self.calls if call[0] == "POST")),
                {"model": KIE_SOUNDS_MODEL, "input": {"prompt": "ambient", "model": "V6"}},
            )
            self.assertEqual(self.calls[-1][1], "/media?track=1")
            self.assertNotIn("Authorization", self.calls[-1][2])
        task = {
            "state": "success",
            "model": KIE_SOUNDS_MODEL,
            "resultJson": json.dumps({"data": tracks}),
        }
        self.assertEqual(result_urls(task), [track["audio_url"] for track in tracks])
        for invalid in ([], [{}], [{"audio_url": "file:///tmp/sound"}]):
            with self.subTest(invalid=invalid), self.assertRaises(CLIError):
                result_urls(
                    {"state": "success", "model": KIE_SOUNDS_MODEL, "response": {"data": invalid}}
                )

    def test_payload_boundaries_and_optional_schema_fields(self):
        validate_kie_payload(self.payload(prompt="x" * 20000))
        validate_kie_payload({"model": KIE_MODELS[1], "input": {"prompt": "edit"}})
        edit = self.payload(input_urls=["https://example.com/a.png"] * 16)
        edit["model"] = KIE_MODELS[1]
        validate_kie_payload(edit)
        edit["input"]["input_urls"].append("https://example.com/b.png")
        invalid = [
            edit,
            self.payload(prompt="x" * 20001),
            self.payload(prompt=" "),
            self.payload(resolution="2K", aspect_ratio="5:4"),
            self.payload(resolution="4K", aspect_ratio="9:21"),
            self.payload(resolution="2K", background="auto"),
            self.payload(input_urls=["https://example.com/a.png"]),
            self.payload(size="1024x1024"),
        ]
        for payload in invalid:
            with self.subTest(payload=str(payload)[:100]), self.assertRaises(CLIError):
                validate_kie_payload(payload)
        validate_kie_payload(self.payload(resolution="4K", aspect_ratio="5:4"))
        validate_kie_payload(self.payload(background="transparent"))

    def test_raw_json_is_not_merged_with_flags(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "payload.json"
            path.write_text(json.dumps(self.payload()), encoding="utf-8")
            args = make_parser().parse_args(["kie", "create", "--json", str(path)])
            self.assertEqual(build_kie_payload(args), self.payload())
            args.resolution = "2K"
            with self.assertRaisesRegex(CLIError, "cannot be combined"):
                build_kie_payload(args)

    def test_image25_offline_payloads_and_raw_json(self):
        for model in KIE_IMAGE_25_MODELS:
            images = (
                ["--image", "https://example.com/input.png"]
                if model.endswith("-image-to-image")
                else []
            )
            with self.subTest(model=model):
                code, output, error = self.cli(
                    [
                        "create",
                        "--model",
                        model,
                        "--prompt",
                        "poster",
                        "--ratio",
                        "27:16",
                        "--background",
                        "transparent",
                        "--callback-url",
                        "https://example.com/callback",
                        "--dry-run",
                        *images,
                    ]
                )
                self.assertEqual(code, 0, error)
                body = json.loads(output)["body"]
                self.assertEqual(
                    body,
                    {
                        "model": model,
                        "callBackUrl": "https://example.com/callback",
                        "input": {
                            "prompt": "poster",
                            "resolution": "1K",
                            "aspect_ratio": "27:16",
                            "background": "transparent",
                            **({"input_urls": ["https://example.com/input.png"]} if images else {}),
                        },
                    },
                )
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "request.json"
            request = {"model": KIE_IMAGE_25_MODELS[3], "input": {"prompt": "edit"}}
            path.write_text(json.dumps(request), encoding="utf-8")
            code, output, error = self.cli(["create", "--json", str(path), "--dry-run"])
            self.assertEqual(code, 0, error)
            self.assertEqual(json.loads(output)["body"], request)
        self.assertEqual(self.calls, [])

    def test_image25_ratio_resolution_matrix_and_legacy_isolation(self):
        for model in KIE_IMAGE_25_MODELS:
            for ratio in KIE_25_RATIOS:
                for resolution in ("1K", "2K", "4K"):
                    payload = {
                        "model": model,
                        "input": {
                            "prompt": "image",
                            "aspect_ratio": ratio,
                            "resolution": resolution,
                        },
                    }
                    with self.subTest(model=model, ratio=ratio, resolution=resolution):
                        if resolution != "1K" and ratio in ("27:16", "16:27", "9:8", "8:9"):
                            with self.assertRaisesRegex(CLIError, "does not support"):
                                validate_kie_payload(payload)
                        else:
                            validate_kie_payload(payload)
            for old_ratio in ("5:4", "4:5", "2:1", "1:2", "3:1", "1:3", "9:21"):
                with self.subTest(model=model, old_ratio=old_ratio), self.assertRaises(CLIError):
                    validate_kie_payload(
                        {
                            "model": model,
                            "input": {
                                "prompt": "image",
                                "resolution": "1K",
                                "aspect_ratio": old_ratio,
                            },
                        }
                    )
        validate_kie_payload(self.payload(resolution="4K", aspect_ratio="5:4"))
        with self.assertRaises(CLIError):
            validate_kie_payload(self.payload(aspect_ratio="27:16"))

    def test_image25_media_prompt_and_background_limits(self):
        for model in KIE_IMAGE_25_MODELS:
            payload = {"model": model, "input": {"prompt": "x" * 20000}}
            validate_kie_payload(payload)
            payload["input"]["prompt"] += "x"
            with self.assertRaises(CLIError):
                validate_kie_payload(payload)
            payload["input"] = {"prompt": "image", "resolution": "2K", "background": "auto"}
            with self.assertRaisesRegex(CLIError, "background"):
                validate_kie_payload(payload)
            payload["input"] = {"prompt": "image", "input_urls": ["https://example.com/a.png"] * 16}
            if model.endswith("-image-to-image"):
                validate_kie_payload(payload)
                payload["input"]["input_urls"].append("https://example.com/b.png")
                with self.assertRaisesRegex(CLIError, "at most 16"):
                    validate_kie_payload(payload)
            else:
                with self.assertRaisesRegex(CLIError, "image-to-image"):
                    validate_kie_payload(payload)

    def test_image25_create_wait_download_uses_selected_model_schema(self):
        for model in KIE_IMAGE_25_MODELS:
            self.schema_response = envelope({"openapi": live_schema(model)})
            self.task_states = [
                envelope(
                    {
                        "taskId": "task-1",
                        "model": model,
                        "state": "success",
                        "creditsConsumed": 3.5,
                        "resultJson": json.dumps({"resultUrls": [self.url + "/media"]}),
                    }
                )
            ]
            self.calls.clear()
            images = (
                ["--image", "https://example.com/input.png"]
                if model.endswith("-image-to-image")
                else []
            )
            with self.subTest(model=model), tempfile.TemporaryDirectory() as folder:
                output = Path(folder) / "result.png"
                with patch("reelkit.api.kie.time.sleep"):
                    code, stdout, error = self.cli(
                        [
                            "create",
                            "--model",
                            model,
                            "--prompt",
                            "image",
                            "--resolution",
                            "4K",
                            "--ratio",
                            "21:9",
                            "--api-key",
                            "test",
                            "--output",
                            str(output),
                            *images,
                        ]
                    )
                self.assertEqual(code, 0, error)
                self.assertEqual(output.read_bytes(), b"test-image")
                self.assertIn('"creditsConsumed": 3.5', stdout)
                self.assertEqual(urlsplit(self.calls[1][1]).path, f"/api/v1/models/{model}/schema")
                submitted = next(call for call in self.calls if call[0] == "POST")
                self.assertEqual(json.loads(submitted[3])["model"], model)
                self.assertEqual(self.calls[-1][1], "/media")
                self.assertNotIn("Authorization", self.calls[-1][2])

    def test_image25_missing_catalog_model_or_mismatched_schema_blocks_post(self):
        payload = {
            "model": KIE_IMAGE_25_MODELS[0],
            "input": {"prompt": "image", "resolution": "1K"},
        }
        original_catalog = self.catalog
        for catalog, schema in (
            (envelope({"models": [{"model": KIE_MODELS[0]}]}), self.schema_response),
            (original_catalog, envelope({"openapi": live_schema(KIE_MODELS[0])})),
        ):
            self.catalog, self.schema_response = catalog, schema
            self.calls.clear()
            self.client.last_discovery = None
            with patch("reelkit.api.kie.time.sleep"), self.assertRaises(CLIError):
                self.client.create(payload)
            self.assertFalse(any(call[0] == "POST" for call in self.calls))

    def test_create_checks_catalog_schema_and_credits_before_post(self):
        with (
            patch("reelkit.api.kie.time.sleep") as sleep,
            contextlib.redirect_stderr(io.StringIO()),
        ):
            result = self.client.create(self.payload())
        self.assertEqual(result["data"]["taskId"], "task-1")
        self.assertEqual(
            [urlsplit(call[1]).path for call in self.calls],
            [
                "/api/v1/models",
                f"/api/v1/models/{KIE_MODELS[0]}/schema",
                "/api/v1/chat/credit",
                KIE_CREATE_PATH,
            ],
        )
        self.assertGreater(sleep.call_args.args[0], 0)
        self.assertLessEqual(sleep.call_args.args[0], 1.1)
        self.assertEqual(json.loads(self.calls[-1][3]), self.payload())
        self.assertEqual(self.calls[-1][2]["Authorization"], "Bearer kie-test-key")

    def test_discovery_and_schema_failures_block_paid_submission(self):
        schema = live_schema()
        schema["components"]["schemas"]["input schema "]["required"].append("new_field")
        cases = [
            (envelope(None, 401, "unauthorized"), self.schema_response),
            (envelope({"models": []}), self.schema_response),
            (self.catalog, envelope({"openapi": None})),
            (self.catalog, envelope({"openapi": {"paths": {"/other": {}}}})),
            (self.catalog, envelope({"openapi": schema})),
        ]
        for catalog, response in cases:
            with self.subTest(catalog=catalog, schema=response):
                self.catalog, self.schema_response = catalog, response
                self.calls.clear()
                self.client.last_discovery = None
                with patch("reelkit.api.kie.time.sleep"), self.assertRaises(CLIError):
                    self.client.create(self.payload())
                self.assertFalse(any(call[0] == "POST" for call in self.calls))

    def test_business_codes_invalid_json_and_missing_task_id(self):
        for response in (
            envelope(None, 402, "insufficient credits"),
            [],
            {"code": 200},
            envelope({"state": "unknown"}),
        ):
            with self.subTest(response=response):
                self.raw_response = json.dumps(response).encode()
                with self.assertRaises(CLIError):
                    self.client.query("task-1")
        self.raw_response = b"not JSON"
        with self.assertRaisesRegex(CLIError, "invalid JSON"):
            self.client.query("task-1")
        self.raw_response = None
        self.creation = envelope({"recordId": "only-record-id"})
        with (
            patch("reelkit.api.kie.time.sleep"),
            contextlib.redirect_stderr(io.StringIO()),
            self.assertRaisesRegex(CLIError, "taskId"),
        ):
            self.client.create(self.payload())

    def test_invalid_or_zero_balance_blocks_submission(self):
        for credits in (True, "100", -1, 0):
            with self.subTest(credits=credits):
                self.credit_response = envelope(credits)
                self.calls.clear()
                self.client.last_discovery = None
                with (
                    patch("reelkit.api.kie.time.sleep"),
                    contextlib.redirect_stderr(io.StringIO()),
                    self.assertRaises(CLIError),
                ):
                    self.client.create(self.payload())
                self.assertFalse(any(call[0] == "POST" for call in self.calls))

    def test_query_encoding_wait_and_failures(self):
        self.task_states = [
            envelope({"state": state}) for state in ("waiting", "queuing", "generating", "success")
        ]
        with contextlib.redirect_stderr(io.StringIO()):
            result = self.client.wait("id /?&=+", interval=0.001, wait_timeout=2)
        self.assertEqual(result["data"]["state"], "success")
        self.assertEqual(parse_qs(urlsplit(self.calls[0][1]).query), {"taskId": ["id /?&=+"]})
        self.task_states = [envelope({"state": "fail", "failCode": "422", "failMsg": "bad input"})]
        with self.assertRaisesRegex(CLIError, "422 bad input"):
            self.client.wait("id")
        for interval in (0, -1, float("nan"), True):
            with self.assertRaises(CLIError):
                self.client.wait("id", interval=interval)

    def test_wait_caps_http_timeout_and_deadline(self):
        with (
            patch("reelkit.api.kie.time.monotonic", side_effect=[0, 0.1, 0.4]),
            patch.object(
                self.client, "query", return_value=envelope({"state": "success"})
            ) as query,
        ):
            self.assertEqual(self.client.wait("id", wait_timeout=1)["data"]["state"], "success")
        query.assert_called_once_with("id", timeout=0.9)
        with (
            patch("reelkit.api.kie.time.monotonic", side_effect=[0, 0.1, 1]),
            patch.object(self.client, "query", return_value=envelope({"state": "success"})),
            self.assertRaisesRegex(CLIError, "Timed out"),
        ):
            self.client.wait("id", wait_timeout=1)

    def test_result_shapes_and_safe_indexed_download(self):
        urls = [self.url + "/media", self.url + "/media?image=2"]
        task = {"state": "success", "response": {"resultUrls": urls}, "resultJson": "invalid"}
        self.assertEqual(result_urls(task), urls)
        self.assertEqual(
            result_urls({"state": "success", "resultJson": json.dumps({"resultUrls": urls})}), urls
        )
        for fields in (
            {"response": []},
            {"response": {}},
            {"resultJson": "invalid"},
            {"response": {"resultUrls": ["file:///tmp/image"]}},
        ):
            with self.subTest(fields=fields), self.assertRaises(CLIError):
                result_urls({"state": "success", **fields})
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "image.png"
            self.assertEqual(self.client.download(task, target, index=1), str(target.resolve()))
            self.assertEqual(target.read_bytes(), b"test-image")
            self.assertEqual(self.calls[-1][1], "/media?image=2")
            self.assertNotIn("Authorization", self.calls[-1][2])
            with self.assertRaisesRegex(CLIError, "already exists"):
                self.client.download(task, target)
            with self.assertRaisesRegex(CLIError, "result-index"):
                self.client.download(task, Path(folder) / "other.png", index=2)
            self.assertEqual(sorted(path.name for path in Path(folder).iterdir()), ["image.png"])

    def test_independent_authentication_and_error_redaction(self):
        with patch.dict(os.environ, {"METASO_API_KEY": "metaso-only"}, clear=True):
            code, _, error = self.cli(["balance"])
        self.assertEqual(code, 1)
        self.assertIn("KIE_API_KEY", error)
        self.assertEqual(self.calls, [])
        self.raw_response = json.dumps(envelope(None, 401, "bad key kie-secret")).encode()
        with patch.dict(os.environ, {"KIE_API_KEY": "kie-secret"}, clear=True):
            code, _, error = self.cli(["balance"])
        self.assertEqual(code, 1)
        self.assertNotIn("kie-secret", error)
        self.assertIn("[REDACTED]", error)
        self.assertEqual(self.calls[-1][2]["Authorization"], "Bearer kie-secret")

    def test_cli_create_wait_download_and_query_failures(self):
        self.task_states = [
            envelope({"state": "success", "response": {"resultUrls": [self.url + "/media"]}})
        ]
        with tempfile.TemporaryDirectory() as folder, patch("reelkit.api.kie.time.sleep"):
            output = str(Path(folder) / "result.png")
            code, stdout, error = self.cli(
                ["create", "--prompt", "cat", "--api-key", "test", "--output", output]
            )
            self.assertEqual(code, 0, error)
            self.assertEqual(Path(output).read_bytes(), b"test-image")
            self.assertIn('"taskId": "task-1"', stdout)
            self.assertNotIn("recordId=", "".join(call[1] for call in self.calls))
            self.assertTrue(
                all(
                    parse_qs(urlsplit(call[1]).query) == {"taskId": ["task-1"]}
                    for call in self.calls
                    if urlsplit(call[1]).path.endswith("recordInfo")
                )
            )
        self.task_states = [envelope({"state": "fail", "failMsg": "generation failed"})]
        code, stdout, error = self.cli(["query", "task-1", "--api-key", "test"])
        self.assertEqual(code, 1)
        self.assertIn("generation failed", error)
        self.assertIn('"state": "fail"', stdout)


if __name__ == "__main__":
    unittest.main()
