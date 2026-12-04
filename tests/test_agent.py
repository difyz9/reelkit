import contextlib
import hashlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock, patch

from reelkit.agent.__main__ import main
from reelkit.agent.bridge import Bridge
from reelkit.agent.credentials import load_credentials, redact
from reelkit.errors import CLIError

ROOT = Path(__file__).resolve().parents[1]
SUBPROCESS_ENV = {
    **os.environ,
    "PYTHONPATH": os.pathsep.join(
        filter(None, [str(ROOT / "src"), os.environ.get("PYTHONPATH", "")])
    ),
}


class AgentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.bridge = Bridge(self.root)
        self.payload = {
            "model": "gpt-image-2-5-flare-text-to-image",
            "input": {"prompt": "A river at dawn", "resolution": "1K", "aspect_ratio": "1:1"},
        }

    def prepare(self):
        return self.bridge.dispatch(
            {
                "operation": "prepare",
                "provider": "kie",
                "command": "create",
                "payload": self.payload,
            }
        )

    def test_offline_prepare_is_immutable_and_survives_restart(self):
        with patch.object(self.bridge, "client", side_effect=AssertionError("network")):
            record = self.prepare()
        self.payload["input"]["prompt"] = "changed"
        restarted = Bridge(self.root)
        saved = restarted.store.get(record["request_id"])
        self.assertEqual(saved["payload"]["input"]["prompt"], "A river at dawn")
        self.assertEqual(saved["status"], "prepared")

    def test_approval_is_required_before_client_or_claim(self):
        record = self.prepare()
        with patch.object(self.bridge, "client") as client:
            for approved in (None, False, "true", 1):
                with self.subTest(approved=approved), self.assertRaises(CLIError):
                    self.bridge.dispatch(
                        {
                            "operation": "submit",
                            "request_id": record["request_id"],
                            "approved": approved,
                        }
                    )
            client.assert_not_called()
        self.assertEqual(self.bridge.store.get(record["request_id"])["status"], "prepared")

    def test_submission_reuse_never_posts_again(self):
        record = self.prepare()
        client = Mock()
        client.create.return_value = {"data": {"taskId": "task-1", "recordId": "wrong-id"}}
        args = {"operation": "submit", "request_id": record["request_id"], "approved": True}
        with patch.object(self.bridge, "client", return_value=client):
            first = self.bridge.dispatch(args)
            second = Bridge(self.root).dispatch(args)
        self.assertEqual(first["task_id"], "task-1")
        self.assertEqual(second, first)
        client.create.assert_called_once_with(record["payload"])

    def test_missing_id_and_submission_errors_block_retry(self):
        for response in ({}, {"data": {}}, {"data": {"taskId": 17}}, CLIError("timeout")):
            with self.subTest(response=response):
                record = self.prepare()
                client = Mock()
                if isinstance(response, Exception):
                    client.create.side_effect = response
                else:
                    client.create.return_value = response
                args = {"operation": "submit", "request_id": record["request_id"], "approved": True}
                with patch.object(self.bridge, "client", return_value=client):
                    with self.assertRaises(CLIError):
                        self.bridge.dispatch(args)
                    self.assertEqual(
                        self.bridge.store.get(record["request_id"])["status"], "unknown"
                    )
                    with self.assertRaises(CLIError):
                        self.bridge.dispatch(args)
                client.create.assert_called_once()

    def test_atomic_claim_allows_only_one_concurrent_submitter(self):
        record = self.prepare()

        def claim(_):
            try:
                self.bridge.store.claim(record["request_id"])
                return True
            except CLIError:
                return False

        with ThreadPoolExecutor(max_workers=8) as pool:
            self.assertEqual(sum(pool.map(claim, range(8))), 1)

    def test_preflight_is_read_only_and_reports_frozen_payload(self):
        record = self.prepare()
        client = Mock()
        client.preflight.return_value = {"credits": 100, "pricingDesc": "3 credits"}
        with patch.object(self.bridge, "client", return_value=client):
            result = self.bridge.dispatch(
                {"operation": "preflight", "request_id": record["request_id"]}
            )
        self.assertEqual(result["request"]["payload"], self.payload)
        self.assertEqual(result["pricing"]["pricingDesc"], "3 credits")
        client.create.assert_not_called()
        self.assertEqual(self.bridge.store.get(record["request_id"])["status"], "prepared")

    def test_prompt_compilation_can_prepare_metaso_offline(self):
        with patch.object(self.bridge, "client", side_effect=AssertionError("network")):
            result = self.bridge.dispatch(
                {
                    "operation": "prompt",
                    "spec": json.loads((ROOT / "examples/scene.json").read_text(encoding="utf-8")),
                }
            )
            record = self.bridge.dispatch(
                {
                    "operation": "prepare",
                    "provider": "metaso",
                    "command": "create",
                    "payload": result["payload"],
                }
            )
        self.assertEqual(record["payload"], result["payload"])
        self.assertIs(record["payload"]["context_ir_enabled"], False)

    def test_payload_limit_counts_utf8_not_ascii_escaping(self):
        self.payload["input"]["prompt"] = "\U0001f600" * 20000
        self.assertEqual(self.prepare()["status"], "prepared")
        self.payload["input"]["input_urls"] = ["https://example.com/" + "x" * 140000]
        with self.assertRaisesRegex(CLIError, "128 KiB"):
            self.prepare()
        with (
            patch(
                "sys.stdin", io.StringIO('{"operation":"doctor","extra":"' + "x" * 262144 + '"}')
            ),
            contextlib.redirect_stdout(io.StringIO()) as stdout,
            contextlib.redirect_stderr(io.StringIO()),
        ):
            self.assertEqual(main(["--root", str(self.root)]), 1)
        self.assertIn("256 KiB", json.loads(stdout.getvalue())["error"])

    def test_invalid_arguments_are_rejected_before_credentials_or_network(self):
        cases = [
            {"operation": []},
            {"operation": "doctor", "extra": 1},
            {"operation": "balance", "provider": ["kie"]},
            {"operation": "query", "request_id": "missing", "wait": "true"},
            {"operation": "query", "request_id": "missing", "interval": 0},
            {"operation": "query", "request_id": "missing", "wait_timeout": float("inf")},
            {
                "operation": "prepare",
                "provider": "kie",
                "command": "create",
                "payload": {1: "invalid-key"},
            },
            {"operation": "doctor", "nested": [{"Authorization": "fake-secret"}]},
            {
                "operation": "prepare",
                "provider": "kie",
                "command": "create",
                "payload": {"KIE_API_KEY": "fake-secret"},
            },
        ]
        with patch("reelkit.agent.bridge.load_credentials") as credentials:
            for args in cases:
                with self.subTest(args=args), self.assertRaises(CLIError):
                    self.bridge.dispatch(args)
            credentials.assert_not_called()

    def test_failed_tasks_raise_and_wait_uses_recorded_task_id(self):
        for provider, command, result in (
            ("kie", "create", {"data": {"state": "fail", "failMsg": "denied"}}),
            ("metaso", "image-create", {"status": "failed", "error_message": "denied"}),
        ):
            with self.subTest(provider=provider):
                record = self.bridge.store.prepare(provider, command, {})
                self.bridge.store.accepted(record["request_id"], "stored-task", {})
                record = self.bridge.store.get(record["request_id"])
                client = Mock()
                client.query.return_value = result
                with patch.object(self.bridge, "client", return_value=client):
                    with self.assertRaisesRegex(CLIError, "denied"):
                        self.bridge.query(record, {})
                    self.bridge.query(record, {"wait": True, "interval": 2, "wait_timeout": 20})
                options = {"task_type": "image"} if provider == "metaso" else {}
                client.wait.assert_called_once_with("stored-task", 2, 20, **options)
                client.create.assert_not_called()

    def test_download_confinement_index_and_no_overwrite_precede_network(self):
        record = self.prepare()
        (self.root / "outputs").mkdir()
        (self.root / "outputs/existing.png").write_bytes(b"keep")
        (self.root / "outputs/escape").symlink_to(self.root)
        cases = [
            {"path": "../outside.png"},
            {"path": "outputs/escape/outside.png"},
            {"path": "outputs/existing.png"},
            {"result_index": True},
            {"result_index": -1},
        ]
        with patch.object(self.bridge, "client") as client:
            for args in cases:
                with self.subTest(args=args), self.assertRaises(CLIError):
                    self.bridge.download(record, args)
            metaso = dict(record, provider="metaso", command="create")
            with self.assertRaises(CLIError):
                self.bridge.download(metaso, {"result_index": 1})
            client.assert_not_called()
        self.assertEqual((self.root / "outputs/existing.png").read_bytes(), b"keep")

    def test_download_preserves_result_index_and_persists_receipt(self):
        record = self.prepare()
        self.bridge.store.accepted(record["request_id"], "stored-task", {})
        record = self.bridge.store.get(record["request_id"])
        task = {"state": "success", "response": {"resultUrls": ["https://example.com/a.png"]}}
        client = Mock()
        client.query.return_value = {"data": task}
        target = self.root / "outputs/nested/image.png"
        client.download.return_value = str(target)
        with patch.object(self.bridge, "client", return_value=client):
            self.bridge.download(record, {"path": "outputs/nested/image.png", "result_index": 2})
        client.download.assert_called_once_with(task, target, 2)
        self.assertEqual(Bridge(self.root).store.get(record["request_id"])["output"], str(target))

    def test_inspection_reports_measured_media_and_hash(self):
        (self.root / "outputs").mkdir()
        data = b"fixture-media"
        (self.root / "outputs/media.mp4").write_bytes(data)
        report = {"format": {"duration": "5.000"}, "streams": [{"width": 768, "height": 1024}]}
        with (
            patch("reelkit.agent.bridge.shutil.which", return_value="/usr/bin/ffprobe"),
            patch("reelkit.agent.bridge.subprocess.run") as run,
        ):
            run.return_value = subprocess.CompletedProcess([], 0, json.dumps(report), "")
            result = self.bridge.inspect({"path": "outputs/media.mp4"})
            self.assertEqual(result["media"], report)
            self.assertEqual(result["size"], len(data))
            self.assertEqual(result["sha256"], hashlib.sha256(data).hexdigest())
            run.return_value = subprocess.CompletedProcess([], 1, "", "invalid media")
            with self.assertRaisesRegex(CLIError, "invalid media"):
                self.bridge.inspect({"path": "outputs/media.mp4"})

    def test_dotenv_is_literal_named_only_and_environment_wins(self):
        (self.root / ".env").write_text(
            "KIE_API_KEY=\"from-file\" # comment\nexport METASO_API_KEY='$(not-executed)'\n"
            'UNRELATED="never loaded"\n',
            encoding="utf-8",
        )
        with patch.dict(os.environ, {"KIE_API_KEY": "environment"}, clear=True):
            load_credentials(self.root)
            self.assertEqual(os.environ["KIE_API_KEY"], "environment")
            self.assertEqual(os.environ["METASO_API_KEY"], "$(not-executed)")
            self.assertNotIn("UNRELATED", os.environ)
            self.assertEqual(redact("environment and $(not-executed)"), "[REDACTED] and [REDACTED]")
        (self.root / ".env").write_text('KIE_API_KEY="unterminated\n', encoding="utf-8")
        with patch.dict(os.environ, {}, clear=True), self.assertRaises(CLIError):
            load_credentials(self.root)

    def test_protocol_has_single_envelope_exit_status_and_redacted_errors(self):
        for args, success in (({"operation": "doctor"}, True), ({"operation": []}, False)):
            result = subprocess.run(
                [sys.executable, "-m", "reelkit.agent", "--root", str(self.root)],
                cwd=ROOT,
                env=SUBPROCESS_ENV,
                input=json.dumps(args),
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual(result.returncode, 0 if success else 1)
            self.assertIs(json.loads(result.stdout)["ok"], success)
        stdout, stderr = io.StringIO(), io.StringIO()
        with (
            patch.dict(os.environ, {"KIE_API_KEY": "fake-test-token"}),
            patch("sys.stdin", io.StringIO('{"operation":"balance","provider":"kie"}')),
            patch(
                "reelkit.agent.__main__.Bridge.dispatch", side_effect=CLIError("fake-test-token")
            ),
            contextlib.redirect_stdout(stdout),
            contextlib.redirect_stderr(stderr),
        ):
            self.assertEqual(main(["--root", str(self.root)]), 1)
        self.assertNotIn("fake-test-token", stdout.getvalue() + stderr.getvalue())
        self.assertIn("[REDACTED]", json.loads(stdout.getvalue())["error"])

    def test_installer_is_repeatable_and_preserves_conflicting_files(self):
        kit = self.root / "agent-kit"
        shutil.copytree(ROOT / "agent-kit", kit)
        spec = importlib.util.spec_from_file_location(
            "install_skill", kit / "scripts/install_skill.py"
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        first = module.install(self.root)
        self.assertEqual(module.install(self.root), first)
        loader = Path(first["extension"])
        loader.write_text("existing user extension", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "overwrite"):
            module.install(self.root)
        self.assertEqual(loader.read_text(), "existing user extension")


if __name__ == "__main__":
    unittest.main()
