import contextlib
import io
import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from reelkit import Client, CLIError, build_payload, main, make_parser
from reelkit.domain.storyboard import compile_spec


def scene():
    return {
        "subject": "A fox carrying a lantern",
        "action": "The fox unfolds the lantern",
        "scene": "A pond at dawn",
        "camera": "A slow tracking shot",
        "sound": "Footsteps and wind",
        "music": "N/A",
        "duration": 8,
        "shots": [
            {"start": 0, "end": 3.125, "action": "Unfold the lantern"},
            {"start": 3.125, "end": 8, "action": "Place the lantern on the water"},
        ],
    }


def reference(identifier, role):
    return {
        "id": identifier,
        "role": role,
        "url": f"https://cdn.test/{identifier}",
        "keep": "the intended appearance",
        "ignore": "the original background",
    }


class StoryboardTests(unittest.TestCase):
    def test_blocks_cut_times_and_api_shape(self):
        compiled = compile_spec(scene())
        self.assertEqual(compiled.mode, "T2VA")
        self.assertIn("[Shot 1] Subject: A fox", compiled.prompt)
        self.assertNotIn("[Shot 1] At", compiled.prompt)
        self.assertIn("[Shot 2] At 00:03.125,", compiled.prompt)
        sections = (
            "integrated_multimodal_description:",
            "overall_soundscape:",
            "non_diegetic_music:",
        )
        positions = [compiled.prompt.index(section) for section in sections]
        self.assertEqual(positions, sorted(positions))
        self.assertEqual(compiled.payload["content"], [{"type": "text", "text": compiled.prompt}])
        self.assertNotIn("shots", compiled.payload)
        self.assertEqual(compiled.warnings, [])

    def test_single_shot_and_user_text_are_preserved(self):
        spec = scene()
        del spec["shots"]
        spec["action"] = 'The fox says: <d>[Chinese] 灯亮了！</d> A sign reads "慢行".'
        compiled = compile_spec(spec)
        self.assertIn(spec["action"], compiled.prompt)
        self.assertNotIn("[Shot 2]", compiled.prompt)

    def test_frame_modes_alignment_and_canonical_numbering(self):
        cases = [
            ([reference("first", "first_frame")], "I2VA", "at 0.00 seconds"),
            ([reference("last", "last_frame")], "L2VA", "<Picture 1> (from [Shot 2])"),
            (
                [reference("last", "last_frame"), reference("first", "first_frame")],
                "FL2VA",
                "Picture 2 (from Shot 2) aligns with the 8.00-second",
            ),
        ]
        for references, mode, text in cases:
            with self.subTest(mode=mode):
                spec = scene()
                spec["references"] = references
                compiled = compile_spec(spec)
                self.assertEqual(compiled.mode, mode)
                self.assertIn(text, compiled.prompt.split("\n\n")[0])
                if mode == "FL2VA":
                    self.assertEqual(compiled.payload["content"][1]["role"], "first_frame")

    def test_reference_roles_exclusions_and_full_reference_sections(self):
        spec = scene()
        spec["references"] = [
            reference("hero", "reference_image"),
            reference("motion", "reference_video"),
            reference("voice", "reference_audio"),
        ]
        spec["shots"][0]["references"] = ["hero", "voice"]
        spec["shots"][1]["references"] = ["hero", "motion"]
        compiled = compile_spec(spec)
        self.assertEqual(compiled.mode, "Ref2VA")
        names = (
            "subject_definitions:",
            "summary:",
            "retention_analysis:",
            "detailed_description:",
            "overall_soundscape:",
            "non_diegetic_music:",
        )
        positions = [compiled.prompt.index(name) for name in names]
        self.assertEqual(positions, sorted(positions))
        self.assertIn("<Subject 1> is visible content from <Picture 1>", compiled.prompt)
        self.assertIn("Ignore the original background", compiled.prompt)
        self.assertIn("<Audio 1> (appears in [Shot 1]): reference", compiled.prompt)
        self.assertIn("<Video 1> (appears in [Shot 2])", compiled.prompt)
        for item in compiled.payload["content"][1:]:
            self.assertEqual(set(item), {"type", item["type"], "role"})

    def test_invalid_timelines_are_rejected(self):
        changes = [
            (0, "start", 1),
            (0, "end", 0),
            (0, "end", 9),
            (1, "start", 2),
            (1, "start", 4),
            (1, "end", 7),
            (0, "start", True),
            (0, "end", float("nan")),
            (0, "end", float("inf")),
            (0, "end", 3.1251),
        ]
        for index, field, value in changes:
            with self.subTest(index=index, field=field, value=value):
                spec = scene()
                spec["shots"][index][field] = value
                with self.assertRaises(CLIError):
                    compile_spec(spec)

    def test_mixed_keyframes_are_bound_to_timeline_endpoints(self):
        spec = scene()
        spec["references"] = [
            reference("first", "first_frame"),
            reference("last", "last_frame"),
            reference("hero", "reference_image"),
        ]
        compiled = compile_spec(spec)
        self.assertIn("<Picture 1> (appears in [Shot 1])", compiled.prompt)
        self.assertIn("<Picture 2> (appears in [Shot 2])", compiled.prompt)
        self.assertIn("<Subject 1> (appears in [Shot 1], [Shot 2])", compiled.prompt)
        self.assertIn(
            "By the end of the shot, the action settles into <Picture 2>", compiled.prompt
        )
        spec["shots"][-1]["references"] = ["hero"]
        with self.assertRaisesRegex(CLIError, "frame anchor last"):
            compile_spec(spec)

    def test_unknown_duplicate_and_unresolved_references(self):
        spec = scene()
        spec["references"] = [reference("hero", "reference_image")]
        for ids in (["missing"], ["hero", "hero"], "hero", [None]):
            invalid = deepcopy(spec)
            invalid["shots"][0]["references"] = ids
            with self.subTest(ids=ids), self.assertRaises(CLIError):
                compile_spec(invalid)
        spec["references"].append(reference("hero", "reference_video"))
        with self.assertRaisesRegex(CLIError, "Duplicate"):
            compile_spec(spec)
        with self.assertRaisesRegex(CLIError, "Unknown reference label"):
            compile_spec(dict(scene(), subject="The person in <Subject 9>"))

    def test_missing_reference_duties_and_unknown_fields_fail(self):
        invalid = [
            dict(scene(), duration=8.0),
            dict(scene(), subject=" "),
            dict(scene(), cameras="typo"),
            dict(
                scene(),
                references=[
                    {"id": "hero", "role": "reference_image", "url": "https://cdn.test/hero"}
                ],
            ),
            dict(scene(), references=[reference("hero", "base_video")]),
            dict(scene(), references=[None]),
        ]
        for spec in invalid:
            with self.subTest(spec=spec), self.assertRaises(CLIError):
                compile_spec(spec)

    def test_warnings_are_nonfatal(self):
        spec = scene()
        spec["references"] = [reference("hero", "reference_image")]
        del spec["references"][0]["ignore"]
        for shot in spec["shots"]:
            shot["references"] = []
        compiled = compile_spec(spec)
        self.assertEqual(len(compiled.warnings), 2)
        self.assertIn("not assigned", compiled.warnings[0] + compiled.warnings[1])

    def test_long_video_and_prompt_length_follow_existing_api_rules(self):
        spec = scene()
        del spec["shots"]
        spec["duration"] = 30
        self.assertEqual(compile_spec(spec).payload["duration"], 30)
        with self.assertRaises(CLIError):
            compile_spec(dict(spec, resolution="2K"))
        with self.assertRaises(CLIError):
            compile_spec(dict(spec, action="x" * 10000))


class SpecCLITests(unittest.TestCase):
    def test_offline_commands_and_create_preview_share_compilation(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "scene.json"
            path.write_text(json.dumps(scene()), encoding="utf-8")
            results = []
            for flags in (
                ["prompt", "build"],
                ["prompt", "lint"],
                ["create", "--dry-run"],
            ):
                stdout, stderr = io.StringIO(), io.StringIO()
                with (
                    patch.object(Client, "request", side_effect=AssertionError("network used")),
                    contextlib.redirect_stdout(stdout),
                    contextlib.redirect_stderr(stderr),
                ):
                    code = main([*flags, "--spec", str(path)])
                self.assertEqual(code, 0, stderr.getvalue())
                results.append(json.loads(stdout.getvalue()))
            self.assertTrue(results[1]["valid"])
            self.assertEqual(results[0]["prompt"], results[2]["body"]["content"][0]["text"])
            self.assertEqual(results[2]["body"]["duration"], 8)
            with self.assertRaisesRegex(CLIError, "cannot be combined"):
                build_payload(
                    make_parser().parse_args(["create", "--spec", str(path), "--duration", "5"])
                )

    def test_invalid_lint_emits_json_and_failure_without_network(self):
        for value in ("{", json.dumps(dict(scene(), shots=[]))):
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "scene.json"
                path.write_text(value, encoding="utf-8")
                stdout, stderr = io.StringIO(), io.StringIO()
                with (
                    patch.object(Client, "request", side_effect=AssertionError("network used")),
                    contextlib.redirect_stdout(stdout),
                    contextlib.redirect_stderr(stderr),
                ):
                    code = main(["prompt", "lint", "--spec", str(path)])
                self.assertEqual(code, 1)
                self.assertFalse(json.loads(stdout.getvalue())["valid"])
                self.assertTrue(json.loads(stdout.getvalue())["errors"])
                self.assertIn("Error:", stderr.getvalue())
                stdout, stderr = io.StringIO(), io.StringIO()
                with (
                    patch.object(
                        Client, "request", side_effect=AssertionError("paid request used")
                    ),
                    contextlib.redirect_stdout(stdout),
                    contextlib.redirect_stderr(stderr),
                ):
                    code = main(["create", "--spec", str(path)])
                self.assertEqual(code, 1)
                self.assertEqual(stdout.getvalue(), "")
                self.assertIn("Error:", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
