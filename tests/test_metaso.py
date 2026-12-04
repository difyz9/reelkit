import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import reelkit as h3

SOURCE_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = SOURCE_ROOT / "src"


def subprocess_env():
    """Make the src-layout package importable without installing it."""
    paths = [str(SRC_ROOT), os.environ.get("PYTHONPATH", "")]
    return {**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, paths))}


class PayloadTests(unittest.TestCase):
    def payload(self, *argv):
        return h3.build_payload(h3.make_parser().parse_args(argv))

    def test_text_defaults_and_context_override(self):
        body = self.payload("create", "--prompt", "cat", "--context-ir", "off")
        self.assertEqual(
            body,
            {
                "model": "MiniMax-H3",
                "content": [{"type": "text", "text": "cat"}],
                "resolution": "768P",
                "duration": 5,
                "ratio": "16:9",
                "fast_mode": False,
                "context_ir_enabled": False,
            },
        )
        self.assertNotIn("context_ir_enabled", self.payload("create", "--prompt", "cat"))

    def test_mixed_frames_and_references_follow_metaso(self):
        body = self.payload(
            "create",
            "--prompt",
            "cat",
            "--first-frame",
            "https://cdn.test/first",
            "--last-frame",
            "https://cdn.test/last",
            "--image",
            "https://cdn.test/ref",
            "--video",
            "https://cdn.test/video",
            "--audio",
            "https://cdn.test/audio",
            "--fast-mode",
        )
        self.assertEqual(
            [item.get("role") for item in body["content"]],
            [
                None,
                "first_frame",
                "last_frame",
                "reference_image",
                "reference_video",
                "reference_audio",
            ],
        )
        self.assertEqual(body["ratio"], "adaptive")
        self.assertTrue(body["fast_mode"])

    def test_resolution_duration_boundaries(self):
        for resolution, maximum in (("480p", 30), ("768P", 30), ("1080p", 30), ("2K", 15)):
            for duration in (4, maximum):
                with self.subTest(resolution=resolution, duration=duration):
                    self.payload(
                        "create",
                        "--prompt",
                        "cat",
                        "--resolution",
                        resolution,
                        "--duration",
                        str(duration),
                    )
            for duration in (3, maximum + 1):
                with (
                    self.subTest(resolution=resolution, invalid=duration),
                    self.assertRaises(h3.CLIError),
                ):
                    self.payload(
                        "create",
                        "--prompt",
                        "cat",
                        "--resolution",
                        resolution,
                        "--duration",
                        str(duration),
                    )

    def test_adaptive_text_and_empty_prompt_rejected(self):
        for flags in (["--prompt", "cat", "--ratio", "adaptive"], ["--prompt", " "]):
            with self.assertRaises(h3.CLIError):
                self.payload("create", *flags)

    def test_media_count_limit(self):
        flags = ["create", "--prompt", "cat"]
        for index in range(9):
            flags.extend(["--image", f"https://cdn.test/{index}"])
        self.payload(*flags)
        with self.assertRaisesRegex(h3.CLIError, "At most 9"):
            self.payload(*flags, "--image", "https://cdn.test/10")

    def test_local_media_rejected(self):
        with self.assertRaises(h3.CLIError):
            self.payload("create", "--prompt", "cat", "--image", "/tmp/cat.jpg")

    def test_optimize_and_regenerate_payloads(self):
        self.assertEqual(
            self.payload("optimize", "--prompt", "cat"),
            {
                "model": "MiniMax-H3",
                "content": [{"type": "text", "text": "cat"}],
                "duration": 5,
                "ratio": "16:9",
            },
        )
        self.assertEqual(
            self.payload("regenerate", "--source-task-id", "123"),
            {
                "model": "MiniMax-H3",
                "source_task_id": "123",
                "resolution": "2K",
            },
        )
        body = self.payload(
            "regenerate", "--prompt", "cat", "--base-video", "https://cdn.test/base.mp4"
        )
        self.assertEqual(body["content"][-1]["role"], "base_video")
        with self.assertRaises(h3.CLIError):
            self.payload("regenerate", "--source-task-id", "123", "--prompt", "cat")
        with self.assertRaises(h3.CLIError):
            self.payload("regenerate", "--prompt", "cat")

    def test_utf8_prompt_and_json_files(self):
        with tempfile.TemporaryDirectory() as directory:
            prompt = Path(directory) / "prompt.txt"
            prompt.write_text("雨夜橘猫", encoding="utf-8")
            body = self.payload("create", "--prompt-file", str(prompt))
            self.assertEqual(body["content"][0]["text"], "雨夜橘猫")
            source = Path(directory) / "request.json"
            source.write_text(json.dumps(body), encoding="utf-8")
            self.assertEqual(self.payload("create", "--json", str(source)), body)
            with self.assertRaises(h3.CLIError):
                self.payload("create", "--json", str(source), "--duration", "8")
            body["response_format"] = "flat"
            source.write_text(json.dumps(body), encoding="utf-8")
            with self.assertRaisesRegex(h3.CLIError, "response_format"):
                self.payload("create", "--json", str(source))
            source.write_text("{", encoding="utf-8")
            with self.assertRaisesRegex(h3.CLIError, "Invalid JSON"):
                self.payload("create", "--json", str(source))

    def test_raw_payload_boolean_and_duration_types(self):
        for key, value in (("fast_mode", "false"), ("duration", True), ("context_ir_enabled", 1)):
            body = self.payload("create", "--prompt", "cat")
            body[key] = value
            with self.assertRaises(h3.CLIError):
                h3.validate_payload("create", body)

    def test_dry_run_has_no_auth_or_network(self):
        stdout = io.StringIO()
        with (
            patch.dict(os.environ, {}, clear=True),
            patch.object(h3.Client, "request", side_effect=AssertionError("network used")),
            contextlib.redirect_stdout(stdout),
        ):
            self.assertEqual(h3.main(["create", "--prompt", "cat", "--dry-run"]), 0)
        self.assertEqual(json.loads(stdout.getvalue())["url"], h3.BASE_URL + "/video_generation")

    def test_nonfinite_polling_parameters_rejected(self):
        for value in ("nan", "inf", "0", "-1"):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                h3.make_parser().parse_args(["wait", "123", "--interval", value])


class APITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                self.serve()

            def do_POST(self):
                self.serve()

            def serve(self):
                length = int(self.headers.get("Content-Length", 0))
                raw = self.rfile.read(length) if length else None
                cls.calls.append(
                    (
                        self.command,
                        self.path,
                        self.headers.get("Authorization"),
                        json.loads(raw) if raw else None,
                    )
                )
                cls.request_headers.append(dict(self.headers))
                status, body, headers = cls.responses.pop(0)
                if isinstance(body, dict):
                    body = json.dumps(body).encode()
                self.send_response(status)
                for key, value in headers.items():
                    self.send_header(key, value)
                self.end_headers()
                self.wfile.write(body)

        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.origin = f"http://127.0.0.1:{cls.server.server_port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def setUp(self):
        self.calls = type(self).calls = []
        self.responses = type(self).responses = []
        self.request_headers = type(self).request_headers = []
        self.client = h3.Client("test-token", self.origin + "/v2")

    def reply(self, body, status=200, headers=None):
        self.responses.append((status, body, headers or {}))

    def cli(self, *argv):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            result = h3.main([*argv, "--api-key", "test-token", "--base-url", self.origin + "/v2"])
        return result, stdout.getvalue(), stderr.getvalue()

    def test_cli_endpoint_mapping_and_bearer_auth(self):
        for command, flags, endpoint in (
            ("create", ["--prompt", "cat"], "/v2/video_generation"),
            ("optimize", ["--prompt", "cat"], "/v2/h3_context_ir"),
            ("regenerate", ["--source-task-id", "123"], "/v2/video_regeneration"),
            ("balance", [], "/v2/credits/balance"),
            ("query", ["123"], "/v2/query/video_generation/123"),
        ):
            with self.subTest(command=command):
                body = (
                    {"balance": 12.34}
                    if command == "balance"
                    else {"task": {"status": "running"}}
                    if command == "query"
                    else {"task_id": "123"}
                )
                self.reply(body)
                code, stdout, stderr = self.cli(command, *flags)
                self.assertEqual(code, 0, stderr)
                self.assertEqual(json.loads(stdout), body)
                self.assertEqual(
                    self.calls[-1][:3],
                    (
                        "GET" if command in ("balance", "query") else "POST",
                        endpoint,
                        "Bearer test-token",
                    ),
                )

    def test_wait_and_download_end_to_end(self):
        video = b"mock-mp4-content"
        self.reply({"task_id": "123"})
        self.reply({"task": {"id": "123", "status": "queued"}})
        self.reply({"task": {"id": "123", "status": "running"}})
        self.reply(
            {
                "task": {
                    "id": "123",
                    "status": "succeeded",
                    "content": {"url": self.origin + "/cdn/video.mp4"},
                }
            }
        )
        self.reply(video, headers={"Content-Length": str(len(video))})
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "result.mp4"
            code, stdout, stderr = self.cli(
                "create", "--prompt", "cat", "--output", str(output), "--interval", "0.001"
            )
            self.assertEqual(code, 0, stderr)
            self.assertEqual(output.read_bytes(), video)
            self.assertIn('"task_id": "123"', stdout)
            self.assertIn('"file":', stdout)
            self.assertEqual(self.calls[-1][1:3], ("/cdn/video.mp4", None))

    def test_create_spec_uses_existing_endpoint_and_payload_only(self):
        path = Path(__file__).resolve().parents[1] / "examples" / "scene.json"
        self.reply({"task_id": "123"})
        code, stdout, stderr = self.cli("create", "--spec", str(path))
        self.assertEqual(code, 0, stderr)
        self.assertEqual(json.loads(stdout), {"task_id": "123"})
        self.assertEqual(self.calls[-1][0:2], ("POST", "/v2/video_generation"))
        payload = self.calls[-1][3]
        self.assertEqual(payload["duration"], 8)
        self.assertEqual(payload["context_ir_enabled"], False)
        self.assertNotIn("shots", payload)
        self.assertIn("[Shot 2] At 00:03.500", payload["content"][0]["text"])

    def test_seedance_models_submit_to_shared_video_endpoint(self):
        for model in ("seedance-2.0-mini", "seedance-2.0-fast", "seedance-2.0", "seedance-2.5"):
            with self.subTest(model=model):
                self.reply({"task_id": "123"})
                code, _, stderr = self.cli("create", "--model", model, "--prompt", "a paper boat")
                self.assertEqual(code, 0, stderr)
                method, path, _, payload = self.calls[-1]
                self.assertEqual((method, path), ("POST", "/v2/video_generation"))
                self.assertEqual(payload["model"], model)
                self.assertEqual(payload["resolution"], "480p")
                self.assertEqual(payload["duration"], 4)
                self.assertNotIn("fast_mode", payload)
                self.assertNotIn("context_ir_enabled", payload)

    def test_h3_panel_scenarios_share_the_expected_endpoints(self):
        image_flags = ["--first-frame", "https://cdn.test/first.png"]
        reference_flags = [
            "--image",
            "https://cdn.test/ref.png",
            "--video",
            "https://cdn.test/ref.mp4",
            "--audio",
            "https://cdn.test/ref.mp3",
        ]
        cases = [
            ("create", [], "/v2/video_generation"),
            ("create", image_flags, "/v2/video_generation"),
            ("create", reference_flags, "/v2/video_generation"),
            (
                "create",
                [
                    *image_flags,
                    "--last-frame",
                    "https://cdn.test/last.png",
                    "--image",
                    "https://cdn.test/ref.png",
                ],
                "/v2/video_generation",
            ),
            ("optimize", [], "/v2/h3_context_ir"),
            ("optimize", image_flags, "/v2/h3_context_ir"),
            ("optimize", reference_flags, "/v2/h3_context_ir"),
            ("regenerate", ["--base-video", "https://cdn.test/base.mp4"], "/v2/video_regeneration"),
            (
                "regenerate",
                ["--base-video", "https://cdn.test/base.mp4", *image_flags],
                "/v2/video_regeneration",
            ),
            (
                "regenerate",
                ["--base-video", "https://cdn.test/base.mp4", *reference_flags],
                "/v2/video_regeneration",
            ),
        ]
        for command, flags, endpoint in cases:
            with self.subTest(command=command, flags=flags):
                self.reply({"task_id": "123"})
                code, _, stderr = self.cli(command, "--prompt", "original prompt", *flags)
                self.assertEqual(code, 0, stderr)
                self.assertEqual(self.calls[-1][0:2], ("POST", endpoint))
                self.assertEqual(self.calls[-1][3]["model"], "MiniMax-H3")

    def test_image_creation_polling_and_download_with_idempotency(self):
        key = "54dd2d8e-81df-40cb-beb4-e7472fe00d95"
        image = b"mock-webp-image"
        self.reply({"task_id": "img-123", "output_format": "webp"})
        self.reply({"task": {"id": "img-123", "status": "running"}})
        self.reply(
            {
                "task": {
                    "id": "img-123",
                    "status": "succeeded",
                    "content": {"url": self.origin + "/cdn/image.webp"},
                }
            }
        )
        self.reply(image, headers={"Content-Length": str(len(image))})
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "image.webp"
            code, stdout, stderr = self.cli(
                "image",
                "create",
                "--prompt",
                "a paper boat",
                "--image",
                "mm_file://123",
                "--output-format",
                "webp",
                "--output-compression",
                "80",
                "--no-enhance-prompt",
                "--idempotency-key",
                key,
                "--interval",
                "0.001",
                "--output",
                str(output),
            )
            self.assertEqual(code, 0, stderr)
            self.assertEqual(output.read_bytes(), image)
        self.assertIn('"file":', stdout)
        self.assertEqual(self.calls[0][0:2], ("POST", "/v2/image_generation"))
        payload = self.calls[0][3]
        self.assertEqual(payload["images"], [{"image_url": "mm_file://123"}])
        self.assertIs(payload["enhance_prompt"], False)
        self.assertEqual(payload["output_compression"], 80)
        self.assertEqual(self.request_headers[0]["Idempotency-Key"], key)
        self.assertEqual(self.calls[1][1], "/v2/query/image_generation/img-123")
        for headers in self.request_headers[1:]:
            self.assertNotIn("Idempotency-Key", headers)
        self.assertIsNone(self.calls[-1][2])

    def test_image_query_wait_and_download_use_image_paths(self):
        for command in ("query", "wait", "download"):
            with self.subTest(command=command), tempfile.TemporaryDirectory() as directory:
                self.reply(
                    {
                        "task": {
                            "status": "succeeded",
                            "content": {"url": self.origin + "/cdn/img.png"},
                        }
                    }
                )
                flags = (
                    ["--output", str(Path(directory) / "out.png")] if command == "download" else []
                )
                if command == "download":
                    self.reply(b"png-bytes")
                code, _, stderr = self.cli("image", command, "123/other", *flags)
                self.assertEqual(code, 0, stderr)
                index = -2 if command == "download" else -1
                self.assertEqual(self.calls[index][1], "/v2/query/image_generation/123%2Fother")

    def test_image_failed_task_surfaces_error_message(self):
        self.reply({"task": {"status": "failed", "error_message": "reference image is invalid"}})
        code, _, stderr = self.cli("image", "wait", "img-123")
        self.assertEqual(code, 1)
        self.assertIn("reference image is invalid", stderr)

    def test_invalid_image_inputs_never_send_requests(self):
        for flags in (
            ["--size", "10x10"],
            ["--idempotency-key", "not-a-uuid"],
            ["--image", "/tmp/local.png"],
            ["--output-compression", "101"],
        ):
            with self.subTest(flags=flags):
                code, _, stderr = self.cli("image", "create", "--prompt", "a boat", *flags)
                self.assertEqual(code, 1)
                self.assertIn("Error:", stderr)
        self.assertEqual(self.calls, [])

    def test_image_conflict_is_not_retried(self):
        self.reply({"error": {"message": "idempotency key conflict"}}, 409)
        code, _, stderr = self.cli(
            "image",
            "create",
            "--prompt",
            "a boat",
            "--idempotency-key",
            "54dd2d8e-81df-40cb-beb4-e7472fe00d95",
        )
        self.assertEqual(code, 1)
        self.assertIn("409", stderr)
        self.assertEqual(len(self.calls), 1)

    def test_python_client_methods_match_cli_endpoints(self):
        for method, payload, path in (
            (
                self.client.create,
                {
                    "model": "MiniMax-H3",
                    "content": [{"type": "text", "text": "boat"}],
                    "resolution": "768P",
                    "duration": 5,
                    "ratio": "16:9",
                },
                "/v2/video_generation",
            ),
            (
                self.client.optimize,
                {
                    "model": "MiniMax-H3",
                    "content": [{"type": "text", "text": "boat"}],
                    "duration": 5,
                    "ratio": "16:9",
                },
                "/v2/h3_context_ir",
            ),
            (
                self.client.regenerate,
                {"model": "MiniMax-H3", "source_task_id": "123", "resolution": "2K"},
                "/v2/video_regeneration",
            ),
            (self.client.create_image, {"prompt": "boat"}, "/v2/image_generation"),
        ):
            with self.subTest(path=path):
                self.reply({"task_id": "123"})
                self.assertEqual(method(payload), {"task_id": "123"})
                self.assertEqual(self.calls[-1][1], path)
        self.reply({"balance": 12.34})
        self.assertEqual(self.client.balance(), {"balance": 12.34})

    def test_optimize_wait_returns_prompt(self):
        self.reply({"task_id": "123"})
        self.reply({"task": {"status": "succeeded", "content": {"prompt": "enhanced"}}})
        code, stdout, stderr = self.cli("optimize", "--prompt", "cat", "--wait")
        self.assertEqual(code, 0, stderr)
        self.assertIn('"prompt": "enhanced"', stdout)

    def test_failed_task_returns_error_and_nonzero(self):
        self.reply(
            {
                "task": {
                    "id": "123",
                    "status": "failed",
                    "error": {"code": "1026", "message": "blocked"},
                }
            }
        )
        code, stdout, stderr = self.cli("wait", "123")
        self.assertEqual(code, 1)
        self.assertIn("blocked", stderr)
        self.assertEqual(stdout, "")

    def test_wait_deadline_caps_query_timeout(self):
        with (
            patch("reelkit.api.client.time.monotonic", side_effect=[0, 0, 2]),
            patch.object(
                self.client, "query", return_value={"task": {"status": "running"}}
            ) as query,
        ):
            with self.assertRaisesRegex(h3.CLIError, "Timed out"):
                self.client.wait("123", wait_timeout=1)
            query.assert_called_once_with("123", timeout=1)

    def test_http_and_business_errors_surface_without_retries(self):
        for body, status in (
            ({"error": {"message": "insufficient credits"}}, 402),
            ({"base_resp": {"status_code": 1001, "status_msg": "bad key"}}, 200),
            (b"<html>not JSON</html>", 200),
        ):
            with self.subTest(status=status, body=body):
                self.reply(body, status)
                with self.assertRaises(h3.CLIError):
                    self.client.request("POST", "video_generation", {})
        self.assertEqual(len(self.calls), 3)

    def test_secret_redacted_from_errors(self):
        self.reply(b"server echoed test-token", 401)
        code, _, stderr = self.cli("balance")
        self.assertEqual(code, 1)
        self.assertNotIn("test-token", stderr)
        self.assertIn("[REDACTED]", stderr)

    def test_api_redirect_not_followed(self):
        self.reply(b"", 302, {"Location": self.origin + "/other"})
        with self.assertRaisesRegex(h3.CLIError, "redirect"):
            self.client.request("GET", "credits/balance")
        self.assertEqual(len(self.calls), 1)

    def test_malformed_task_is_not_treated_as_success(self):
        for response in ({"task": None}, {"task": {"status": "mystery"}}):
            self.reply(response)
            with self.assertRaisesRegex(h3.CLIError, "Invalid task"):
                self.client.query("123")
        self.reply({"status": "succeeded", "content": {"prompt": "enhanced"}})
        self.assertEqual(h3.task_object(self.client.query("123"))["content"]["prompt"], "enhanced")

    def test_download_preserves_existing_and_removes_partial(self):
        task = {"status": "succeeded", "content": {"url": self.origin + "/video"}}
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "result.mp4"
            output.write_bytes(b"existing")
            with self.assertRaisesRegex(h3.CLIError, "already exists"):
                self.client.download(task, output)
            self.assertEqual(output.read_bytes(), b"existing")
            output.unlink()
            self.reply(b"short", headers={"Content-Length": "100"})
            with self.assertRaises(h3.CLIError):
                self.client.download(task, output)
            self.assertEqual(list(Path(directory).iterdir()), [])
        self.assertEqual(len(self.calls), 1)

    def test_missing_output_directory_rejected_before_paid_request(self):
        with tempfile.TemporaryDirectory() as directory:
            code, _, stderr = self.cli(
                "create",
                "--prompt",
                "cat",
                "--output",
                str(Path(directory) / "missing" / "video.mp4"),
            )
        self.assertEqual(code, 1)
        self.assertIn("existing directory", stderr)
        self.assertEqual(self.calls, [])

    def test_task_id_is_encoded_and_missing_key_is_local_error(self):
        self.reply({"task": {"status": "running"}})
        self.client.query("123/other?x=1")
        self.assertEqual(self.calls[-1][1], "/v2/query/video_generation/123%2Fother%3Fx%3D1")
        with self.assertRaisesRegex(h3.CLIError, "METASO_API_KEY"):
            h3.Client(None).request("GET", "credits/balance")


class EntryPointTests(unittest.TestCase):
    def test_module_entry_point_emits_dry_run_request(self):
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "reelkit",
                "create",
                "--prompt",
                "cat",
                "--context-ir",
                "off",
                "--dry-run",
            ],
            cwd=SOURCE_ROOT,
            env=subprocess_env(),
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertEqual(result.stderr, "")
        self.assertIs(json.loads(result.stdout)["body"]["context_ir_enabled"], False)

    def test_module_entry_point_preserves_failure_exit_code(self):
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "reelkit",
                "create",
                "--prompt",
                "cat",
                "--duration",
                "31",
                "--dry-run",
            ],
            cwd=SOURCE_ROOT,
            env=subprocess_env(),
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("duration", result.stderr)
        self.assertEqual(result.stdout, "")


if __name__ == "__main__":
    unittest.main()
