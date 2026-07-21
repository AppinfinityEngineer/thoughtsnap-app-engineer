import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from thoughtsnap_engineer.discovery.analysis import duplicate_candidates
from thoughtsnap_engineer.discovery.catalogue import merge_candidates
from thoughtsnap_engineer.discovery.service import discover_repositories, discovery_status
from thoughtsnap_engineer.discovery.validation import validate_catalogue, validate_report
from thoughtsnap_engineer.errors import DiscoveryError

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
EXPO = FIXTURES / "expo-iap-app"
FASTAPI = FIXTURES / "fastapi-mongodb"
SWIFT = FIXTURES / "swift-storekit"
DUPLICATE = FIXTURES / "duplicate-onboarding"


class RepositoryDiscoveryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.output = self.root / "discovery output"

    def tearDown(self) -> None:
        self.temp.cleanup()

    def discover(self, repositories=None, **kwargs):
        return discover_repositories(repositories or [EXPO], output_root=self.output, **kwargs)

    def document(self, repo: str, filename: str):
        return json.loads((self.output / "reports" / repo / filename).read_text(encoding="utf-8"))

    def test_01_valid_local_repository_scan(self) -> None:
        result = self.discover()
        self.assertEqual(result["repositories"][0]["repository_id"], "expo-iap-app")
        self.assertTrue(validate_report(self.output / "reports" / "expo-iap-app")["valid"])

    def test_02_missing_repository_path(self) -> None:
        with self.assertRaisesRegex(DiscoveryError, "does not exist"):
            self.discover([self.root / "missing"])

    def test_03_file_path_is_not_directory(self) -> None:
        path = self.root / "file.py"
        path.write_text("print('safe')", encoding="utf-8")
        with self.assertRaisesRegex(DiscoveryError, "not a directory"):
            self.discover([path])

    def test_04_multiple_repositories(self) -> None:
        result = self.discover([EXPO, FASTAPI])
        self.assertEqual(len(result["reports"]), 2)

    def test_05_secret_bearing_files_are_excluded(self) -> None:
        self.discover()
        index = self.document("expo-iap-app", "evidence/file-index.json")
        self.assertNotIn(".env.test", [item["path"] for item in index["files"]])
        self.assertIn({"path": ".env.test", "reason": "secret_bearing_file"}, index["excluded"])
        serialized = json.dumps(index)
        self.assertNotIn("SAFE_PLACEHOLDER", serialized)

    def test_06_node_modules_are_excluded(self) -> None:
        repo = self.root / "repo"
        shutil.copytree(EXPO, repo)
        path = repo / "node_modules" / "unsafe" / "index.js"
        path.parent.mkdir(parents=True)
        path.write_text("export const shouldNotRead = true", encoding="utf-8")
        self.discover([repo])
        index = self.document("repo", "evidence/file-index.json")
        self.assertIn({"path": "node_modules/", "reason": "excluded_directory"}, index["excluded"])

    def test_07_git_objects_are_excluded(self) -> None:
        repo = self.root / "repo"
        shutil.copytree(EXPO, repo)
        obj = repo / ".git" / "objects" / "aa" / "object"
        obj.parent.mkdir(parents=True)
        obj.write_bytes(b"private object bytes")
        self.discover([repo])
        index = self.document("repo", "evidence/file-index.json")
        self.assertIn({"path": ".git/", "reason": "excluded_directory"}, index["excluded"])

    def test_08_large_files_are_excluded(self) -> None:
        repo = self.root / "repo"
        shutil.copytree(EXPO, repo)
        (repo / "large.ts").write_text("x" * 101, encoding="utf-8")
        self.discover([repo], max_file_size=100)
        index = self.document("repo", "evidence/file-index.json")
        self.assertIn({"path": "large.ts", "reason": "maximum_file_size"}, index["excluded"])

    def test_09_expo_detection(self) -> None:
        self.discover()
        names = {item["name"] for item in self.document("expo-iap-app", "technology-profile.json")["detections"]}
        self.assertIn("expo", names)

    def test_10_react_native_detection(self) -> None:
        self.discover()
        names = {item["name"] for item in self.document("expo-iap-app", "technology-profile.json")["detections"]}
        self.assertIn("react-native", names)

    def test_11_typescript_detection(self) -> None:
        self.discover()
        profile = self.document("expo-iap-app", "technology-profile.json")
        self.assertIn("typescript", {item["name"] for item in profile["languages"]})

    def test_12_fastapi_detection(self) -> None:
        self.discover([FASTAPI])
        names = {item["name"] for item in self.document("fastapi-mongodb", "technology-profile.json")["detections"]}
        self.assertIn("fastapi", names)

    def test_13_mongodb_detection(self) -> None:
        self.discover([FASTAPI])
        names = {item["name"] for item in self.document("fastapi-mongodb", "technology-profile.json")["detections"]}
        self.assertIn("mongodb", names)

    def test_14_storekit_and_iap_detection(self) -> None:
        self.discover([EXPO, SWIFT])
        for repo in ("expo-iap-app", "swift-storekit"):
            names = {item["name"] for item in self.document(repo, "technology-profile.json")["detections"]}
            self.assertIn("storekit", names)

    def test_15_eas_configuration_detection(self) -> None:
        self.discover()
        names = {item["name"] for item in self.document("expo-iap-app", "technology-profile.json")["detections"]}
        self.assertIn("eas", names)

    def test_16_github_actions_detection(self) -> None:
        self.discover()
        names = {item["name"] for item in self.document("expo-iap-app", "technology-profile.json")["detections"]}
        self.assertIn("github-actions", names)

    def test_17_test_framework_detection(self) -> None:
        self.discover()
        names = {item["name"] for item in self.document("expo-iap-app", "technology-profile.json")["detections"]}
        self.assertIn("jest", names)

    def test_18_component_evidence_contains_source_paths(self) -> None:
        self.discover()
        components = self.document("expo-iap-app", "reusable-components.json")["components"]
        onboarding = next(item for item in components if item["category"] == "onboarding")
        self.assertTrue(onboarding["source_paths"])
        self.assertEqual(onboarding["source_paths"], onboarding["evidence"]["source_paths"])

    def test_19_candidate_defaults_to_discovered(self) -> None:
        self.discover()
        components = self.document("expo-iap-app", "reusable-components.json")["components"]
        self.assertTrue(components)
        self.assertEqual({item["status"] for item in components}, {"discovered"})

    def test_20_existing_report_is_not_overwritten_by_default(self) -> None:
        self.discover()
        marker = self.output / "reports" / "expo-iap-app" / "marker.txt"
        marker.write_text("keep", encoding="utf-8")
        with self.assertRaisesRegex(DiscoveryError, "already exists"):
            self.discover()
        self.assertTrue(marker.exists())

    def test_21_confirmed_overwrite_works(self) -> None:
        self.discover()
        marker = self.output / "reports" / "expo-iap-app" / "marker.txt"
        marker.write_text("replace", encoding="utf-8")
        with self.assertRaisesRegex(DiscoveryError, "confirm-overwrite"):
            self.discover(force=True)
        self.discover(force=True, confirmed=True)
        self.assertFalse(marker.exists())

    def test_22_generated_json_satisfies_schemas(self) -> None:
        self.discover([EXPO, FASTAPI])
        self.assertTrue(validate_report(self.output / "reports" / "expo-iap-app")["valid"])
        self.assertTrue(validate_report(self.output / "reports" / "fastapi-mongodb")["valid"])
        self.assertTrue(validate_catalogue(self.output)["valid"])

    def test_23_duplicates_are_confidence_based(self) -> None:
        self.discover([EXPO, DUPLICATE])
        candidates = self.document("expo-iap-app", "duplication-candidates.json")["candidates"]
        self.assertTrue(candidates)
        self.assertTrue(all(item["certainty"] == "potential_duplicate" for item in candidates))
        self.assertTrue(all(0 < item["confidence_score"] <= 1 for item in candidates))

    def test_24_source_repository_files_are_not_changed(self) -> None:
        before = {path.relative_to(EXPO): hashlib.sha256(path.read_bytes()).hexdigest() for path in EXPO.rglob("*") if path.is_file()}
        self.discover()
        after = {path.relative_to(EXPO): hashlib.sha256(path.read_bytes()).hexdigest() for path in EXPO.rglob("*") if path.is_file()}
        self.assertEqual(before, after)

    def test_25_no_external_network_calls(self) -> None:
        with mock.patch("socket.create_connection", side_effect=AssertionError("network attempted")), mock.patch("urllib.request.urlopen", side_effect=AssertionError("network attempted")):
            self.discover()

    def test_26_windows_paths_with_spaces_work(self) -> None:
        repo = self.root / "Windows repositories" / "Expo App"
        shutil.copytree(EXPO, repo)
        result = self.discover([Path(str(repo))], names=["Friendly Expo"])
        self.assertEqual(result["repositories"][0]["repository_id"], "friendly-expo")

    def test_27_catalogue_merge_avoids_exact_duplicates_and_preserves_review(self) -> None:
        self.discover()
        candidate = self.document("expo-iap-app", "reusable-components.json")["components"][0]
        reviewed = dict(candidate)
        reviewed["status"] = "approved"
        reviewed["review"] = {"reviewer": "owner"}
        result = merge_candidates({"components": [reviewed], "history": []}, [candidate, candidate])
        matching = [item for item in result["components"] if item["component_id"] == candidate["component_id"]]
        self.assertEqual(len(matching), 1)
        self.assertEqual(matching[0]["status"], "approved")

    def test_28_builder_standard_requires_catalogue_inspection(self) -> None:
        text = (ROOT / "agents" / "builder.md").read_text(encoding="utf-8").lower()
        self.assertIn("reusable-component catalogue", text)
        self.assertIn("approved", text)
        self.assertIn("licen", text)

    def test_29_dry_run_writes_nothing(self) -> None:
        result = self.discover(dry_run=True)
        self.assertTrue(result["dry_run"])
        self.assertFalse(self.output.exists())

    def test_30_latest_status_validates_all_reports(self) -> None:
        self.discover([EXPO, FASTAPI])
        status = discovery_status(self.output / "reports" / "latest")
        self.assertTrue(status["valid"])
        self.assertEqual(len(status["reports"]), 2)

    def test_31_output_root_inside_source_repository_is_rejected(self) -> None:
        with self.assertRaisesRegex(DiscoveryError, "outside every scanned repository"):
            discover_repositories([EXPO], output_root=EXPO / "discovery")
        self.assertFalse((EXPO / "discovery").exists())


if __name__ == "__main__":
    unittest.main()
