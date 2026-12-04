import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from reelkit import Client, CLIError, build_payload, main, make_parser, validate_payload
from reelkit.domain.images import validate_image_payload


class ModelTests(unittest.TestCase):
    def payload(self, *flags):
        return build_payload(make_parser().parse_args(["create", "--prompt", "boat", *flags]))

    def test_model_specific_resolution_and_duration_boundaries(self):
        for model, resolution, maximum in (
            ("seedance-2.0-mini", "720p", 15),
            ("seedance-2.0-fast", "480p", 15),
            ("seedance-2.0", "4k", 15),
            ("seedance-2.5", "1080p", 30),
        ):
            for duration in (4, maximum):
                with self.subTest(model=model, duration=duration):
                    body = self.payload(
                        "--model", model, "--resolution", resolution, "--duration", str(duration)
                    )
                    self.assertEqual(body["duration"], duration)
            for duration in (3, maximum + 1):
                with self.subTest(model=model, invalid=duration), self.assertRaises(CLIError):
                    self.payload("--model", model, "--duration", str(duration))
        for model, resolution in (
            ("seedance-2.0-mini", "1080p"),
            ("seedance-2.0-fast", "4k"),
            ("seedance-2.5", "4k"),
            ("MiniMax-H3", "720p"),
        ):
            with self.subTest(model=model, resolution=resolution), self.assertRaises(CLIError):
                self.payload("--model", model, "--resolution", resolution)

    def test_seedance_rejects_h3_only_features_and_watermark(self):
        for flags in (["--context-ir", "off"], ["--fast-mode"]):
            with self.assertRaises(CLIError):
                self.payload("--model", "seedance-2.0", *flags)
        body = self.payload("--model", "seedance-2.0")
        for command in ("optimize", "regenerate"):
            with self.assertRaisesRegex(CLIError, "only supports"):
                validate_payload(command, body)
        body["aigc_watermark"] = False
        validate_payload("create", body)
        body["aigc_watermark"] = True
        with self.assertRaisesRegex(CLIError, "aigc_watermark"):
            validate_payload("create", body)

    def test_seedance_multimodal_and_json_input(self):
        body = self.payload(
            "--model",
            "seedance-2.5",
            "--first-frame",
            "https://cdn.test/first.png",
            "--image",
            "https://cdn.test/ref.png",
            "--video",
            "https://cdn.test/ref.mp4",
        )
        self.assertEqual(body["ratio"], "16:9")
        self.assertEqual(len(body["content"]), 4)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "request.json"
            path.write_text(json.dumps(body), encoding="utf-8")
            args = make_parser().parse_args(["create", "--json", str(path)])
            self.assertEqual(build_payload(args), body)
            with self.assertRaisesRegex(CLIError, "cannot be combined"):
                build_payload(
                    make_parser().parse_args(
                        ["create", "--json", str(path), "--model", "MiniMax-H3"]
                    )
                )


class ImageTests(unittest.TestCase):
    def test_image_size_area_and_ratio_boundaries(self):
        for size in ("1024x640", "5000x4000", "1536x512", "512x1536", "5472x3072"):
            with self.subTest(size=size):
                validate_image_payload({"prompt": "boat", "size": size})
        for size in ("1024x639", "5001x4000", "1537x512", "512x1537", "0x1000", "20X30"):
            with self.subTest(size=size), self.assertRaises(CLIError):
                validate_image_payload({"prompt": "boat", "size": size})

    def test_image_prompt_and_encoding_parameters(self):
        validate_image_payload({"prompt": "x" * 2000, "output_compression": 0})
        validate_image_payload({"prompt": "x", "output_format": "jpg", "output_compression": 100})
        for fields in (
            {"prompt": "x" * 2001},
            {"prompt": " "},
            {"output_compression": True},
            {"output_compression": -1},
            {"output_format": "gif"},
            {"enhance_prompt": "false"},
            {"size": "1024x1024", "area": "1K"},
            {"model": "MiniMax-H3"},
        ):
            with self.subTest(fields=fields), self.assertRaises(CLIError):
                validate_image_payload({"prompt": "boat", **fields})

    def test_image_reference_sources_and_limits(self):
        images = [
            {"image_url": "https://cdn.test/image.png"},
            {"image_url": "mm_file://123"},
            {"image_url": "data:image/png;base64,aW1hZ2U="},
        ]
        validate_image_payload({"prompt": "boat", "images": images})
        invalid = [
            [*images, images[0]],
            [{"image_url": "/tmp/image.png"}],
            [{"image_url": "data:image/png;base64,???"}],
            [{"image_url": "mm_file://"}],
            [None],
            None,
        ]
        for references in invalid:
            with self.subTest(references=references), self.assertRaises(CLIError):
                validate_image_payload({"prompt": "boat", "images": references})

    def test_image_payload_files_and_raw_json_conflicts(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "prompt.txt"
            path.write_text("湖面上的纸船", encoding="utf-8")
            body = build_payload(
                make_parser().parse_args(
                    ["image", "create", "--prompt-file", str(path), "--no-enhance-prompt"]
                )
            )
            self.assertEqual(body["prompt"], "湖面上的纸船")
            self.assertIs(body["enhance_prompt"], False)
            path.write_text(json.dumps(body), encoding="utf-8")
            args = make_parser().parse_args(["image", "create", "--json", str(path)])
            self.assertEqual(build_payload(args), body)
            with self.assertRaisesRegex(CLIError, "cannot be combined"):
                build_payload(
                    make_parser().parse_args(
                        ["image", "create", "--json", str(path), "--size", "1024x1024"]
                    )
                )

    def test_image_dry_run_never_requires_auth_or_uses_network(self):
        stdout, stderr = io.StringIO(), io.StringIO()
        key = "54dd2d8e-81df-40cb-beb4-e7472fe00d95"
        with (
            patch.object(Client, "request", side_effect=AssertionError("network used")),
            contextlib.redirect_stdout(stdout),
            contextlib.redirect_stderr(stderr),
        ):
            code = main(
                ["image", "create", "--prompt", "boat", "--dry-run", "--idempotency-key", key]
            )
        self.assertEqual(code, 0, stderr.getvalue())
        preview = json.loads(stdout.getvalue())
        self.assertTrue(preview["url"].endswith("/image_generation"))
        self.assertEqual(preview["headers"], {"Idempotency-Key": key})
        self.assertNotIn("Authorization", preview["headers"])


if __name__ == "__main__":
    unittest.main()
