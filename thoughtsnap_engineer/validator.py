"""Workspace integrity, schema, reference, and planning-state validation."""

from datetime import datetime, timezone
from pathlib import Path
from typing import Any
import re

from .constants import DECISION_IDS, REQUIRED_FILES, SCHEMA_VERSION
from .errors import WorkspaceError
from .schema import load_schema, validate
from .serialization import read, write

SCHEMA_FILES = {
    "input/normalized-product-brief.yaml": "normalized-product-brief.schema.json",
    "planning/app-manifest.yaml": "app-manifest-v2.schema.json",
    "workspace-metadata.json": "workspace-metadata.schema.json",
    "handoffs/builder-handoff.json": "handoff.schema.json",
    "handoffs/infrastructure-handoff.json": "handoff.schema.json",
    "handoffs/app-marketing-handoff.json": "handoff.schema.json",
    "handoffs/reviewer-handoff.json": "handoff.schema.json",
}

HANDOFF_PROFILES = {
    "handoffs/builder-handoff.json": ("builder-handoff.schema.json", "builder"),
    "handoffs/infrastructure-handoff.json": ("infrastructure-handoff.schema.json", "infrastructure"),
    "handoffs/app-marketing-handoff.json": ("app-marketing-handoff.schema.json", "app-marketing"),
    "handoffs/reviewer-handoff.json": ("reviewer-handoff.schema.json", "reviewer"),
}


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def validate_workspace(workspace: Path, write_report: bool = True) -> dict[str, Any]:
    if not workspace.is_dir():
        raise WorkspaceError(f"Workspace directory not found: {workspace}")
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    parsed: dict[str, Any] = {}
    for relative in REQUIRED_FILES:
        if not (workspace / relative).is_file():
            errors.append({"code": "missing_file", "path": relative, "message": f"Required output file is missing: {relative}"})
    for relative, schema_name in SCHEMA_FILES.items():
        path = workspace / relative
        if not path.is_file(): continue
        try:
            data = read(path); parsed[relative] = data
        except (ValueError, UnicodeError) as exc:
            errors.append({"code": "malformed_document", "path": relative, "message": str(exc)})
            continue
        for message in validate(data, load_schema(schema_name)):
            errors.append({"code": "schema_violation", "path": relative, "message": message})
        if relative in HANDOFF_PROFILES:
            profile, expected_agent = HANDOFF_PROFILES[relative]
            for message in validate(data, load_schema(profile)):
                errors.append({"code": "schema_violation", "path": relative, "message": message})
            if data.get("to_agent") != expected_agent:
                errors.append({"code": "schema_violation", "path": relative, "message": f"$.to_agent: expected '{expected_agent}' for this handoff profile"})

    normalized = parsed.get("input/normalized-product-brief.yaml", {})
    decisions = normalized.get("architecture_decisions", []) if isinstance(normalized, dict) else []
    for message in validate(decisions, load_schema("architecture-decisions.schema.json")):
        errors.append({"code": "schema_violation", "path": "input/normalized-product-brief.yaml#/architecture_decisions", "message": message})
    decision_ids = [d.get("id") for d in decisions if isinstance(d, dict)]
    if decision_ids != list(DECISION_IDS):
        errors.append({"code": "decision_set", "path": "input/normalized-product-brief.yaml#/architecture_decisions", "message": "Architecture decisions must contain the complete ordered Phase 2 decision set exactly once."})
    questions_text = _read_text(workspace / "planning/unresolved-questions.md", errors)
    for field in ("target_platform", "monetisation_model", "backend_requirement", "authentication_requirement", "ai_requirement"):
        if normalized.get(field) == "unknown" and field not in questions_text:
            errors.append({"code": "untracked_unknown", "path": "planning/unresolved-questions.md", "message": f"Unknown field '{field}' is not represented as an unresolved question."})
    deferred = [d for d in decisions if d.get("status") in {"deferred", "approval_required"}]
    for decision in deferred:
        if decision.get("id") == "release-approval-gates":
            continue
        if decision.get("id", "") not in questions_text:
            errors.append({"code": "untracked_decision", "path": "planning/unresolved-questions.md", "message": f"Decision '{decision.get('id')}' requires a question or approval record."})
    if deferred:
        warnings.append({"code": "open_architecture_decisions", "path": "planning/architecture-decision-record.md", "message": f"{len(deferred)} architecture decision(s) remain deferred or approval-required."})
    if questions_text and "No unresolved questions." not in questions_text:
        warnings.append({"code": "unresolved_questions", "path": "planning/unresolved-questions.md", "message": "Unresolved questions remain; implementation handoffs stay blocked."})

    manifest = parsed.get("planning/app-manifest.yaml", {})
    metadata = parsed.get("workspace-metadata.json", {})
    if isinstance(manifest, dict) and isinstance(normalized, dict) and manifest.get("app", {}).get("id") != normalized.get("working_slug"):
        errors.append({"code": "reference_mismatch", "path": "planning/app-manifest.yaml", "message": "Manifest app.id does not match normalized working_slug."})
    if isinstance(manifest, dict) and manifest.get("architecture", {}).get("decisions") != decision_ids:
        errors.append({"code": "reference_mismatch", "path": "planning/app-manifest.yaml", "message": "Manifest architecture decision references do not match the normalized decision set."})
    for relative in SCHEMA_FILES:
        if not relative.startswith("handoffs/") or relative not in parsed: continue
        handoff = parsed[relative]
        if handoff.get("app_id") != normalized.get("working_slug"):
            errors.append({"code": "reference_mismatch", "path": relative, "message": "handoff app_id does not match the normalized brief."})
        if handoff.get("manifest_revision") != metadata.get("manifest_revision"):
            errors.append({"code": "reference_mismatch", "path": relative, "message": "handoff manifest_revision does not match workspace metadata."})
    gates = manifest.get("approvals", {}).get("gates", {}) if isinstance(manifest, dict) else {}
    required_gates = {"testflight_build", "production_provisioning", "paid_tier_change", "destructive_action", "app_review_submission", "public_release"}
    if set(gates) != required_gates:
        errors.append({"code": "approval_gates", "path": "planning/app-manifest.yaml", "message": "All six distinct Engineering OS approval gates are required."})

    report = {"schema_version": SCHEMA_VERSION, "validated_at": _now(), "workspace": str(workspace.resolve()),
              "valid": not errors, "error_count": len(errors), "warning_count": len(warnings),
              "errors": errors, "warnings": warnings,
              "checks": {"required_files": not any(e["code"] == "missing_file" for e in errors), "schemas": not any(e["code"] in {"malformed_document", "schema_violation"} for e in errors), "internal_references": not any(e["code"] == "reference_mismatch" for e in errors), "approval_gates": not any(e["code"] == "approval_gates" for e in errors), "unknowns_tracked": not any(e["code"].startswith("untracked") for e in errors)}}
    report_schema_errors = validate(report, load_schema("validation-report.schema.json"))
    for message in report_schema_errors:
        report["errors"].append({"code": "report_schema", "path": "validation/planning-validation-report.json", "message": message})
    report["error_count"] = len(report["errors"]); report["valid"] = not report["errors"]
    if write_report:
        write(workspace / "validation/planning-validation-report.json", report)
        summary = ["# Planning Validation Summary", "", f"Result: **{'PASS' if report['valid'] else 'FAIL'}**", "", f"Errors: {report['error_count']}", f"Warnings: {report['warning_count']}"]
        if errors: summary += ["", "## Errors", ""] + [f"- `{e['code']}` {e['message']}" for e in errors]
        if warnings: summary += ["", "## Blockers and warnings", ""] + [f"- `{w['code']}` {w['message']}" for w in warnings]
        (workspace / "validation/planning-validation-summary.md").write_text("\n".join(summary) + "\n", encoding="utf-8", newline="\n")
    return report


def _read_text(path: Path, errors: list[dict[str, str]]) -> str:
    if not path.is_file(): return ""
    try: return path.read_text(encoding="utf-8")
    except UnicodeError as exc:
        errors.append({"code": "malformed_document", "path": str(path), "message": str(exc)}); return ""


def workspace_status(workspace: Path) -> dict[str, Any]:
    report = validate_workspace(workspace, write_report=False)
    normalized_path = workspace / "input/normalized-product-brief.yaml"
    normalized = read(normalized_path) if normalized_path.is_file() else {}
    decisions = normalized.get("architecture_decisions", []) if isinstance(normalized, dict) else []
    questions = (workspace / "planning/unresolved-questions.md").read_text(encoding="utf-8") if (workspace / "planning/unresolved-questions.md").is_file() else ""
    blockers = list(dict.fromkeys(re.findall(r"\([^,]+", questions)))
    blockers = [item[1:] for item in blockers]
    return {"slug": normalized.get("working_slug", workspace.name), "valid": report["valid"], "blockers": blockers,
            "approval_requirements": [d["id"] for d in decisions if d.get("status") == "approval_required"],
            "can_proceed": ["reviewer"] if blockers or not report["valid"] else ["builder", "reviewer", "app-marketing"],
            "must_wait": ["builder", "infrastructure", "app-marketing"] if blockers else ["infrastructure"]}
