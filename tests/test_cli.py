import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from thoughtsnap_engineer.brief import parse_brief
from thoughtsnap_engineer.errors import BriefValidationError, WorkspaceError
from thoughtsnap_engineer.generator import create_workspace
from thoughtsnap_engineer.schema import load_schema, validate
from thoughtsnap_engineer.serialization import read
from thoughtsnap_engineer.validator import validate_workspace, workspace_status

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "examples" / "sample-product-brief.md"


class PlanningCliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def generate(self, brief: Path = SAMPLE, root: Path | None = None) -> Path:
        return create_workspace(brief, root or self.root, False, False)

    def altered_brief(self, old: str, new: str) -> Path:
        path = self.root / "brief.md"
        path.write_text(SAMPLE.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")
        return path

    def test_01_valid_brief_generates_complete_workspace(self) -> None:
        workspace = self.generate()
        self.assertTrue(validate_workspace(workspace, False)["valid"])
        self.assertEqual(len(list(workspace.rglob("*"))), 20)

    def test_02_missing_required_field_fails_clearly(self) -> None:
        brief = self.altered_brief("# Product Name\n\nPorchlight Checklist\n\n", "")
        with self.assertRaisesRegex(BriefValidationError, "product name"):
            parse_brief(brief)

    def test_03_unknown_architecture_value_is_deferred(self) -> None:
        brief = self.altered_brief("# Backend Requirement\n\nnot-required", "# Backend Requirement\n\nunknown")
        data = read(self.generate(brief) / "input/normalized-product-brief.yaml")
        backend = next(x for x in data["architecture_decisions"] if x["id"] == "backend")
        self.assertEqual(backend["status"], "deferred")

    def test_04_invalid_enum_fails(self) -> None:
        brief = self.altered_brief("# AI Requirement\n\nnot-required", "# AI Requirement\n\nmaybe")
        with self.assertRaisesRegex(BriefValidationError, "invalid value"):
            parse_brief(brief)

    def test_05_invalid_slug_fails(self) -> None:
        brief = self.altered_brief("porchlight-checklist", "Porchlight Checklist!")
        with self.assertRaisesRegex(BriefValidationError, "kebab-case"):
            parse_brief(brief)

    def test_06_existing_workspace_not_overwritten(self) -> None:
        workspace = self.generate()
        marker = workspace / "marker.txt"; marker.write_text("keep", encoding="utf-8")
        with self.assertRaisesRegex(WorkspaceError, "already exists"):
            self.generate()
        self.assertTrue(marker.exists())

    def test_07_safe_force_requires_confirmation_and_works(self) -> None:
        workspace = self.generate(); marker = workspace / "marker.txt"; marker.write_text("replace", encoding="utf-8")
        with self.assertRaisesRegex(WorkspaceError, "confirm-overwrite"):
            create_workspace(SAMPLE, self.root, True, False)
        self.assertTrue(marker.exists())
        create_workspace(SAMPLE, self.root, True, True)
        self.assertFalse(marker.exists())

    def test_08_generated_yaml_parses(self) -> None:
        workspace = self.generate()
        self.assertIsInstance(read(workspace / "input/normalized-product-brief.yaml"), dict)
        self.assertIsInstance(read(workspace / "planning/app-manifest.yaml"), dict)

    def test_09_generated_json_parses(self) -> None:
        workspace = self.generate()
        for path in list((workspace / "handoffs").glob("*.json")) + list((workspace / "validation").glob("*.json")) + [workspace / "workspace-metadata.json"]:
            self.assertIsInstance(json.loads(path.read_text(encoding="utf-8")), dict)

    def test_10_generated_handoffs_satisfy_schema(self) -> None:
        workspace = self.generate(); schema = load_schema("handoff.schema.json")
        for path in (workspace / "handoffs").glob("*.json"):
            self.assertEqual(validate(read(path), schema), [], path.name)
            profile = path.name.replace("-handoff.json", "-handoff.schema.json")
            self.assertEqual(validate(read(path), load_schema(profile)), [], profile)

    def test_11_app_manifest_satisfies_schema(self) -> None:
        workspace = self.generate()
        self.assertEqual(validate(read(workspace / "planning/app-manifest.yaml"), load_schema("app-manifest-v2.schema.json")), [])

    def test_12_validation_detects_missing_output_file(self) -> None:
        workspace = self.generate(); (workspace / "planning/branch-plan.md").unlink()
        report = validate_workspace(workspace, False)
        self.assertTrue(any(x["code"] == "missing_file" for x in report["errors"]))

    def test_13_validation_detects_malformed_json(self) -> None:
        workspace = self.generate(); (workspace / "handoffs/builder-handoff.json").write_text("{broken", encoding="utf-8")
        report = validate_workspace(workspace, False)
        self.assertTrue(any(x["code"] == "malformed_document" for x in report["errors"]))

    def test_14_validation_reports_unresolved_questions(self) -> None:
        report = validate_workspace(self.generate(), False)
        self.assertTrue(any(x["code"] == "unresolved_questions" for x in report["warnings"]))

    def test_15_status_reports_blockers_correctly(self) -> None:
        status = workspace_status(self.generate())
        self.assertIn("cloudkit-icloud", status["blockers"])
        self.assertIn("reviewer", status["can_proceed"])
        self.assertIn("builder", status["must_wait"])

    def test_16_identical_input_is_deterministic_except_metadata(self) -> None:
        first_root = self.root / "first"; second_root = self.root / "second"
        first = self.generate(root=first_root); second = self.generate(root=second_root)
        excluded = {"workspace-metadata.json", "planning-validation-report.json"}
        for left in first.rglob("*"):
            if not left.is_file() or left.name in excluded: continue
            relative = left.relative_to(first); right = second / relative
            if relative.parts[0] == "handoffs":
                one = read(left); two = read(right); one.pop("created_at"); two.pop("created_at")
                self.assertEqual(one, two, str(relative))
            else:
                self.assertEqual(left.read_bytes(), right.read_bytes(), str(relative))

    def test_17_no_external_network_calls_are_made(self) -> None:
        with mock.patch("socket.create_connection", side_effect=AssertionError("network attempted")), mock.patch("urllib.request.urlopen", side_effect=AssertionError("network attempted")):
            self.generate()

    def test_18_windows_compatible_paths_with_spaces_work(self) -> None:
        spaced_root = self.root / "Windows style workspace root" / "nested"
        workspace = self.generate(root=spaced_root)
        self.assertTrue(workspace.is_dir())
        self.assertTrue(validate_workspace(Path(str(workspace)), False)["valid"])


if __name__ == "__main__":
    unittest.main()
