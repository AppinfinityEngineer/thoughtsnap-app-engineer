"""Orchestration for read-only discovery reports and combined catalogue outputs."""

from __future__ import annotations

import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..constants import DISCOVERY_SCHEMA_VERSION, ENGINE_VERSION
from ..errors import DiscoveryError
from ..serialization import read, write
from .analysis import duplicate_candidates, reusable_components, risks_and_gaps, technology_profile
from .catalogue import build_catalogue
from .scanner import repository_slug, scan_repository, validate_repository
from .validation import validate_catalogue, validate_document, validate_report


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _report_documents(item: dict[str, Any], duplicates: list[dict[str, Any]], generated_at: str) -> dict[str, Any]:
    scan = item["scan"]
    repository_id = item["repository_id"]
    metadata = {
        "schema_version": DISCOVERY_SCHEMA_VERSION,
        "engine_version": ENGINE_VERSION,
        "report_id": f"discovery-{repository_id}",
        "generated_at": generated_at,
        "repository_id": repository_id,
        "source_repository_read_only": True,
        "external_network_calls": False,
        "approval_status": "unreviewed",
    }
    summary = {
        "schema_version": DISCOVERY_SCHEMA_VERSION,
        "repository": {
            "id": repository_id,
            "name": item["repository_name"],
            "path": scan["root"],
        },
        "scan": {
            "included_file_count": len(scan["files"]),
            "excluded_path_count": len(scan["excluded"]),
            "maximum_file_size": scan["max_file_size"],
            "ignore_patterns": scan["ignore_patterns"],
            "source_modified": False,
            "network_accessed": False,
        },
        "candidate_count": len(item["components"]),
        "duplication_candidate_count": len(duplicates),
    }
    file_index = {
        "schema_version": DISCOVERY_SCHEMA_VERSION,
        "files": [{key: value for key, value in file.items() if key != "text"} for file in scan["files"]],
        "excluded": scan["excluded"],
    }
    component_evidence = {
        "schema_version": DISCOVERY_SCHEMA_VERSION,
        "components": [
            {"component_id": component["component_id"], "evidence": component["evidence"]}
            for component in item["components"]
        ],
    }
    return {
        "report-metadata.json": metadata,
        "repository-summary.json": summary,
        "technology-profile.json": item["profile"],
        "reusable-components.json": {"schema_version": DISCOVERY_SCHEMA_VERSION, "components": item["components"]},
        "duplication-candidates.json": {"schema_version": DISCOVERY_SCHEMA_VERSION, "candidates": duplicates},
        "risks-and-gaps.json": item["risks"],
        "evidence/file-index.json": file_index,
        "evidence/component-evidence.json": component_evidence,
    }


def _summary_markdown(item: dict[str, Any], duplicates: list[dict[str, Any]]) -> str:
    profile = item["profile"]
    technologies = ", ".join(detection["name"] for detection in profile["detections"]) or "none"
    lines = [
        f"# Discovery Summary: {item['repository_name']}", "",
        "This report was produced by local, read-only static analysis. It is not reuse approval.", "",
        f"- Repository: `{item['scan']['root']}`",
        f"- Included text files: {len(item['scan']['files'])}",
        f"- Excluded paths: {len(item['scan']['excluded'])}",
        f"- Detected technologies: {technologies}",
        f"- Reusable candidates: {len(item['components'])}",
        f"- Potential duplication findings: {len(duplicates)}", "",
        "## Candidates", "",
    ]
    if item["components"]:
        for component in item["components"]:
            lines.append(f"- `{component['component_id']}` ({component['category']}): confidence {component['confidence_score']:.2f}, status `discovered`, action `needs_review`.")
    else:
        lines.append("No reusable candidates were detected.")
    lines += ["", "## Safety", "", "Secret-bearing paths, dependency trees, build output, Git object data, oversized files, binaries, caches, and user ignore patterns were excluded. No source file was modified and no external service was contacted."]
    return "\n".join(lines) + "\n"


def _write_registry(output_root: Path, items: list[dict[str, Any]], generated_at: str) -> dict[str, Any]:
    path = output_root / "catalogue" / "repository-registry.json"
    existing = read(path) if path.is_file() else {"repositories": []}
    entries = {entry["repository_id"]: entry for entry in existing.get("repositories", [])}
    for item in items:
        entries[item["repository_id"]] = {
            "repository_id": item["repository_id"],
            "name": item["repository_name"],
            "local_path": item["scan"]["root"],
            "scan_authorization": "explicit_cli_argument",
            "last_scanned_at": generated_at,
            "latest_report": f"reports/{item['repository_id']}",
            "read_only": True,
        }
    registry = {"schema_version": DISCOVERY_SCHEMA_VERSION, "repositories": [entries[key] for key in sorted(entries)]}
    write(path, registry)
    return registry


def discover_repositories(
    repositories: list[Path],
    *,
    names: list[str] | None = None,
    output_root: Path = Path("discovery"),
    ignore_patterns: list[str] | None = None,
    max_file_size: int = 1_000_000,
    dry_run: bool = False,
    force: bool = False,
    confirmed: bool = False,
    allow_system_root: bool = False,
) -> dict[str, Any]:
    if not repositories:
        raise DiscoveryError("At least one --repo path is required")
    friendly_names = names or []
    if len(friendly_names) > len(repositories):
        raise DiscoveryError("More --name values were supplied than --repo values")
    prepared: list[tuple[Path, str, str]] = []
    used_ids: set[str] = set()
    for index, repository in enumerate(repositories):
        resolved = validate_repository(repository, allow_system_root)
        resolved_output = output_root.resolve()
        if not dry_run and (resolved_output == resolved or resolved in resolved_output.parents):
            raise DiscoveryError(f"Output root must be outside every scanned repository to preserve read-only discovery: {resolved_output}")
        name = friendly_names[index] if index < len(friendly_names) else resolved.name
        repository_id = repository_slug(name)
        if repository_id in used_ids:
            raise DiscoveryError(f"Repository names resolve to the same report slug: {repository_id}. Supply distinct --name values.")
        used_ids.add(repository_id)
        report_path = output_root / "reports" / repository_id
        if report_path.exists() and not force:
            raise DiscoveryError(f"Discovery report already exists and was not changed: {report_path}. Use --force --confirm-overwrite to deliberately replace it.")
        if report_path.exists() and force and not confirmed:
            raise DiscoveryError("--force requires --confirm-overwrite before an existing discovery report can be replaced")
        prepared.append((resolved, name, repository_id))
    items: list[dict[str, Any]] = []
    for resolved, name, repository_id in prepared:
        scan = scan_repository(resolved, ignore_patterns=ignore_patterns, max_file_size=max_file_size, allow_system_root=allow_system_root)
        profile = technology_profile(scan)
        components = reusable_components(scan, profile, name, repository_id)
        items.append({
            "repository_name": name, "repository_id": repository_id, "scan": scan,
            "profile": profile, "components": components,
            "risks": risks_and_gaps(profile, components),
        })
    duplicates = duplicate_candidates(items)
    result = {
        "dry_run": dry_run,
        "repositories": [{"repository_id": item["repository_id"], "path": item["scan"]["root"], "candidate_count": len(item["components"])} for item in items],
        "duplication_candidate_count": len(duplicates),
        "output_root": str(output_root.resolve()),
    }
    if dry_run:
        return result
    generated_at = _now()
    reports_root = output_root / "reports"
    reports_root.mkdir(parents=True, exist_ok=True)
    for item in items:
        report_path = reports_root / item["repository_id"]
        if report_path.exists():
            resolved_output = output_root.resolve()
            if report_path.resolve().parent != (resolved_output / "reports"):
                raise DiscoveryError(f"Refusing unsafe report replacement: {report_path}")
            shutil.rmtree(report_path)
        repository_duplicates = [finding for finding in duplicates if item["repository_id"] in finding["repositories"]]
        documents = _report_documents(item, repository_duplicates, generated_at)
        report_path.mkdir(parents=True)
        for relative, document in documents.items():
            write(report_path / relative, document)
        (report_path / "discovery-summary.md").write_text(_summary_markdown(item, repository_duplicates), encoding="utf-8", newline="\n")
        validation = validate_report(report_path)
        if not validation["valid"]:
            raise DiscoveryError("Generated discovery report failed validation: " + "; ".join(validation["errors"]))
    _write_registry(output_root, items, generated_at)
    catalogue = build_catalogue(output_root)
    catalogue_validation = validate_catalogue(output_root)
    if not catalogue_validation["valid"]:
        raise DiscoveryError("Generated discovery catalogue failed validation: " + "; ".join(catalogue_validation["errors"]))
    latest = reports_root / "latest"
    latest.mkdir(exist_ok=True)
    write(latest / "discovery-run.json", {
        "schema_version": DISCOVERY_SCHEMA_VERSION,
        "generated_at": generated_at,
        "reports": [f"../{item['repository_id']}" for item in items],
    })
    result["catalogue_component_count"] = len(catalogue["components"])
    result["reports"] = [str((reports_root / item["repository_id"]).resolve()) for item in items]
    return result


def discovery_status(report_path: Path) -> dict[str, Any]:
    latest_index = report_path / "discovery-run.json"
    if latest_index.is_file():
        index = read(latest_index)
        index_errors = validate_document(index, "discovery-run.schema.json")
        reports = [(report_path / relative).resolve() for relative in index.get("reports", [])]
        validations = [validate_report(path) for path in reports]
        return {"valid": not index_errors and all(item["valid"] for item in validations), "errors": index_errors, "reports": validations, "report": str(report_path.resolve())}
    return validate_report(report_path)
