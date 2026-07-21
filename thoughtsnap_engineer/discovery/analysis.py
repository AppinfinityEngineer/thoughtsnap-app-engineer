"""Transparent static heuristics for repository technology and reuse discovery."""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import PurePosixPath
from typing import Any

from .scanner import repository_slug

TECHNOLOGY_RULES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("expo", "framework", ("expo", "app.json", "app.config.ts", "app.config.js")),
    ("react-native", "framework", ("react-native",)),
    ("typescript", "language", ("typescript", "tsconfig.json")),
    ("fastapi", "framework", ("fastapi", "from fastapi", "import fastapi")),
    ("mongodb", "database", ("mongodb", "pymongo", "motor.motor_asyncio", "motor")),
    ("storekit", "purchases", ("storekit", "react-native-iap", "expo-iap", "revenuecat", "purchases")),
    ("eas", "delivery", ("eas.json", "eas build", "eas submit")),
    ("github-actions", "delivery", (".github/workflows/", "workflow_dispatch", "actions/checkout")),
    ("render", "hosting", ("render.yaml", "render.yml", "render.com")),
    ("cloudkit", "sync", ("cloudkit", "ubiquitycontainer", "icloud")),
    ("pytest", "testing", ("pytest",)),
    ("jest", "testing", ("jest", "@testing-library/react-native")),
    ("vitest", "testing", ("vitest",)),
    ("xctest", "testing", ("xctest",)),
    ("expo-router", "navigation", ("expo-router",)),
    ("react-navigation", "navigation", ("@react-navigation",)),
    ("async-storage", "persistence", ("@react-native-async-storage", "asyncstorage")),
    ("firebase-analytics", "analytics", ("@react-native-firebase/analytics", "firebase analytics")),
    ("segment", "analytics", ("@segment/analytics", "analytics-python", "segment")),
    ("amplitude", "analytics", ("amplitude",)),
    ("sentry", "error-monitoring", ("sentry",)),
)

CATEGORY_RULES: dict[str, tuple[str, ...]] = {
    "onboarding": ("onboarding", "onboard", "welcome flow"),
    "paywall": ("paywall", "subscription screen", "purchase screen"),
    "purchases": ("storekit", "react-native-iap", "expo-iap", "revenuecat", "restorepurchase", "restore_purchase", "entitlement"),
    "analytics": ("analytics", "trackevent", "track_event", "amplitude", "segment"),
    "liveops": ("liveops", "remote config", "remoteconfig", "feature flag", "kill switch"),
    "networking": ("apiclient", "api_client", "httpclient", "networkclient", "axios", "urlsession"),
    "authentication": ("authentication", "authservice", "auth_service", "oauth", "signin", "login"),
    "persistence": ("repository", "asyncstorage", "userdefaults", "coredata", "sqlite", "persist"),
    "sync": ("cloudkit", "icloud", "syncservice", "sync_service", "ubiquitycontainer"),
    "error-handling": ("errorboundary", "errorhandler", "exception_handler", "errorresponse"),
    "user-states": ("emptystate", "loadingstate", "errorstate", "failurestate", "retrystate"),
    "accessibility": ("accessibilitylabel", "accessibilityhint", "accessibilityrole", "voiceover", "dynamic type"),
    "navigation": ("expo-router", "@react-navigation", "navigationstack", "navigationcontainer"),
    "design-system": ("design-system", "design_system", "/components/ui/", "/theme/", "designtoken", "themeprovider"),
    "backend": ("fastapi", "apirouter", "uvicorn"),
    "mongodb": ("motor.motor_asyncio", "pymongo", "mongodb", "create_index"),
    "deployment": ("render.yaml", "render.yml", "dockerfile", "eas.json"),
    "ci": (".github/workflows/", "workflow_dispatch", "actions/checkout"),
    "testing": ("pytest", "jest", "vitest", "xctest", "mock", "fixture", "spy"),
    "release": ("app review", "testflight", "eas submit", "release notes"),
}


def _corpus(files: list[dict[str, Any]]) -> str:
    return "\n".join(f"{item['path']}\n{item['text']}" for item in files).lower()


def _package_dependencies(files: list[dict[str, Any]]) -> list[str]:
    dependencies: set[str] = set()
    for item in files:
        path = item["path"]
        text = item["text"]
        if path.endswith("package.json"):
            try:
                package = json.loads(text)
            except json.JSONDecodeError:
                continue
            for section in ("dependencies", "devDependencies", "peerDependencies"):
                value = package.get(section, {})
                if isinstance(value, dict):
                    dependencies.update(str(name) for name in value)
        elif PurePosixPath(path).name in {"requirements.txt", "pyproject.toml", "Podfile", "Package.swift"}:
            for technology, _, needles in TECHNOLOGY_RULES:
                if any(needle in text.lower() for needle in needles):
                    dependencies.add(technology)
    return sorted(dependencies)


def technology_profile(scan: dict[str, Any]) -> dict[str, Any]:
    files = scan["files"]
    corpus = _corpus(files)
    dependencies = _package_dependencies(files)
    language_counts = Counter(item["language"] for item in files)
    detections: list[dict[str, Any]] = []
    for name, kind, needles in TECHNOLOGY_RULES:
        paths = sorted({
            item["path"] for item in files
            if any(needle in (item["path"] + "\n" + item["text"]).lower() for needle in needles)
        })
        if paths or any(needle in corpus for needle in needles):
            detections.append({"name": name, "kind": kind, "evidence_paths": paths[:20]})
    package_managers = []
    names = {PurePosixPath(item["path"]).name for item in files}
    for manager, markers in {
        "npm": {"package-lock.json"}, "yarn": {"yarn.lock"}, "pnpm": {"pnpm-lock.yaml"},
        "pip": {"requirements.txt"}, "python-project": {"pyproject.toml"},
        "swift-package-manager": {"Package.swift"}, "cocoapods": {"Podfile"},
    }.items():
        if names.intersection(markers):
            package_managers.append(manager)
    return {
        "schema_version": "1.0.0",
        "languages": [{"name": name, "file_count": count} for name, count in sorted(language_counts.items())],
        "package_managers": sorted(package_managers),
        "dependencies": dependencies,
        "detections": sorted(detections, key=lambda item: item["name"]),
    }


def _category_matches(files: list[dict[str, Any]], needles: tuple[str, ...]) -> list[dict[str, Any]]:
    matches = []
    for item in files:
        haystack = (item["path"] + "\n" + item["text"]).lower()
        if any(needle in haystack for needle in needles):
            matches.append(item)
    return matches


def reusable_components(
    scan: dict[str, Any], profile: dict[str, Any], repository_name: str, repository_id: str
) -> list[dict[str, Any]]:
    files = scan["files"]
    technologies = [item["name"] for item in profile["detections"]]
    test_paths = sorted(item["path"] for item in files if re.search(r"(^|/)(tests?|__tests__)/|\.(test|spec)\.", item["path"], re.I))
    config_names = {"package.json", "pyproject.toml", "eas.json", "render.yaml", "render.yml", "app.json", "app.config.ts", "app.config.js"}
    config_paths = sorted(item["path"] for item in files if PurePosixPath(item["path"]).name in config_names or item["path"].startswith(".github/workflows/"))
    candidates: list[dict[str, Any]] = []
    for category, needles in CATEGORY_RULES.items():
        matches = _category_matches(files, needles)
        if not matches:
            continue
        source_paths = sorted(item["path"] for item in matches)[:30]
        symbols = sorted({symbol for item in matches for symbol in item["symbols"]})[:50]
        associated_tests = sorted({path for path in test_paths if category.replace("-", "") in path.lower().replace("-", "").replace("_", "")})
        if not associated_tests and category == "testing":
            associated_tests = test_paths[:20]
        dependency_refs = sorted({dependency for dependency in profile["dependencies"] if dependency.lower() in "\n".join(item["text"].lower() for item in matches)})
        evidence_strength = min(1.0, 0.35 + min(len(source_paths), 4) * 0.1 + (0.2 if symbols else 0) + (0.15 if associated_tests else 0))
        coupling = bool(config_paths) and category in {"purchases", "analytics", "deployment", "ci", "release", "authentication"}
        difficulty = "high" if category in {"purchases", "sync", "backend", "mongodb"} else "medium" if coupling else "low"
        risks = []
        if not associated_tests:
            risks.append("No category-specific automated test evidence was detected.")
        if coupling:
            risks.append("Implementation appears coupled to repository configuration and requires reviewed adaptation.")
        risks.append("Static discovery cannot establish licence, production behaviour, or correctness.")
        candidate_id = f"{repository_id}-{category}"
        candidates.append({
            "schema_version": "1.0.0",
            "component_id": candidate_id,
            "name": f"{repository_name} {category.replace('-', ' ')} candidate",
            "category": category,
            "status": "discovered",
            "source_repository": repository_id,
            "source_paths": source_paths,
            "technology": technologies,
            "confidence_score": round(evidence_strength, 2),
            "maturity": "tested" if associated_tests else "unverified",
            "test_coverage_evidence": associated_tests,
            "production_usage_evidence": [],
            "dependencies": dependency_refs,
            "secrets_or_configuration_dependencies": [path for path in config_paths if path in source_paths or coupling][:20],
            "portability": "requires_adaptation" if coupling or difficulty == "high" else "potentially_portable",
            "extraction_difficulty": difficulty,
            "standards_compatibility": "needs_review",
            "risks": risks,
            "recommended_action": "needs_review",
            "rationale": "File-level names, symbols, and dependency references indicate a possible reusable implementation; owner or Reviewer approval is required before reuse.",
            "evidence": {
                "source_paths": source_paths,
                "symbols": symbols,
                "test_paths": associated_tests,
                "dependency_references": dependency_refs,
                "configuration_references": [path for path in config_paths if path in source_paths or coupling][:20],
            },
        })
    return sorted(candidates, key=lambda item: item["component_id"])


def risks_and_gaps(profile: dict[str, Any], candidates: list[dict[str, Any]]) -> dict[str, Any]:
    detected = {item["name"] for item in profile["detections"]}
    gaps = []
    if not any(candidate["test_coverage_evidence"] for candidate in candidates):
        gaps.append({"id": "no-associated-tests", "severity": "medium", "detail": "No category-specific automated test evidence was detected."})
    if "storekit" in detected and not any(candidate["category"] == "purchases" for candidate in candidates):
        gaps.append({"id": "iap-without-candidate", "severity": "high", "detail": "Purchase technology was detected without a reusable purchase candidate."})
    gaps.append({"id": "approval-required", "severity": "info", "detail": "All newly discovered candidates remain unapproved until owner or Reviewer review."})
    return {"schema_version": "1.0.0", "risks_and_gaps": gaps}


def duplicate_candidates(repositories: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Compare safe metadata only; similarity is always reported as probabilistic."""
    by_filename: dict[str, list[tuple[str, str]]] = defaultdict(list)
    by_symbol: dict[str, list[tuple[str, str]]] = defaultdict(list)
    by_hash: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for repository in repositories:
        repository_id = repository["repository_id"]
        for item in repository["scan"]["files"]:
            by_filename[PurePosixPath(item["path"]).name.lower()].append((repository_id, item["path"]))
            by_hash[item["content_hash"]].append((repository_id, item["path"]))
            for symbol in item["symbols"]:
                by_symbol[symbol.lower()].append((repository_id, item["path"]))
    findings: list[dict[str, Any]] = []
    seen: set[tuple[str, tuple[tuple[str, str], ...]]] = set()
    for method, groups, score in (("normalized_content_hash", by_hash, 0.95), ("exported_symbol_name", by_symbol, 0.7), ("file_name", by_filename, 0.55)):
        for value, evidence in sorted(groups.items()):
            repositories_present = {repo for repo, _ in evidence}
            if len(repositories_present) < 2 or (method == "file_name" and value in {"package.json", "readme.md", "__init__.py"}):
                continue
            evidence_tuple = tuple(sorted(set(evidence)))
            key = (method, evidence_tuple)
            if key in seen:
                continue
            seen.add(key)
            findings.append({
                "schema_version": "1.0.0",
                "duplication_id": f"dup-{len(findings) + 1:04d}",
                "method": method,
                "match_value": value if method != "normalized_content_hash" else "matching normalized content hash",
                "confidence_score": score,
                "certainty": "potential_duplicate",
                "repositories": sorted(repositories_present),
                "evidence": [{"repository": repo, "path": path} for repo, path in evidence_tuple],
                "rationale": "Safe static similarity evidence suggests review; it does not prove equivalent behaviour or suitability.",
            })
    return findings
