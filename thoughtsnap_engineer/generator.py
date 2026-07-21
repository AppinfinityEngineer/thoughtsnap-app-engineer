"""Planning workspace generation."""

import hashlib
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .brief import parse_brief
from .constants import ENGINE_VERSION, SCHEMA_VERSION
from .decisions import build_decisions, questions_for
from .errors import WorkspaceError
from .serialization import write


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _hash(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def create_workspace(brief_path: Path, workspace_root: Path, force: bool, confirmed: bool) -> Path:
    brief_bytes = brief_path.read_bytes() if brief_path.is_file() else b""
    brief = parse_brief(brief_path)
    workspace = workspace_root / brief["working_slug"]
    if workspace.exists():
        if not force:
            raise WorkspaceError(f"Workspace already exists and was not changed: {workspace}. Use --force --confirm-overwrite to deliberately replace it.")
        if not confirmed:
            raise WorkspaceError("--force requires --confirm-overwrite. Review or back up approved planning files before deliberate replacement.")
        root_resolved = workspace_root.resolve()
        workspace_resolved = workspace.resolve()
        if workspace_resolved.parent != root_resolved:
            raise WorkspaceError(f"Refusing overwrite because resolved workspace is not a direct child of the selected workspace root: {workspace_resolved}")
        shutil.rmtree(workspace)
    workspace.mkdir(parents=True)
    created_at = _now()
    decisions = build_decisions(brief)
    questions = questions_for(brief, decisions)
    assumptions = [
        "ThoughtSnap Labs owner is the approval authority until explicitly changed.",
        "React Native, Expo, and strict TypeScript are the mobile implementation default when mobile suitability is confirmed.",
        "No external service, credential, repository, infrastructure, build, submission, or release is created during planning.",
        "Normal commits must never trigger EAS Build; TestFlight execution remains deliberate and separately approved.",
    ]
    manifest = _manifest(brief, decisions)
    metadata = {"schema_version": SCHEMA_VERSION, "engine_version": ENGINE_VERSION,
                "slug": brief["working_slug"], "state": "blocked" if questions else "ready_for_review",
                "created_at": created_at, "brief_digest": _hash(brief_bytes),
                "manifest_revision": _hash((brief["working_slug"] + SCHEMA_VERSION).encode()),
                "approval_status": "pending", "external_actions_performed": False}

    (workspace / "input").mkdir(); (workspace / "planning").mkdir(); (workspace / "handoffs").mkdir(); (workspace / "validation").mkdir()
    (workspace / "input/original-product-brief.md").write_bytes(brief_bytes)
    normalized = dict(brief)
    normalized["architecture_decisions"] = decisions
    write(workspace / "input/normalized-product-brief.yaml", normalized)
    write(workspace / "planning/app-manifest.yaml", manifest)
    write(workspace / "workspace-metadata.json", metadata)
    _write_markdown(workspace, brief, decisions, assumptions, questions)
    for agent in ("builder", "infrastructure", "app-marketing", "reviewer"):
        write(workspace / f"handoffs/{agent}-handoff.json", _handoff(agent, brief, metadata, decisions, questions, created_at))
    write(workspace / "validation/planning-validation-report.json", {})
    (workspace / "validation/planning-validation-summary.md").write_text("# Planning Validation\n\nPending validation.\n", encoding="utf-8")
    from .validator import validate_workspace
    validate_workspace(workspace, write_report=True)
    return workspace


def _status(decisions: list[dict[str, Any]], identifier: str) -> str:
    return next(d["status"] for d in decisions if d["id"] == identifier)


def _manifest(b: dict[str, Any], d: list[dict[str, Any]]) -> dict[str, Any]:
    platform = b["target_platform"]
    money = b["monetisation_model"]
    paid = money in {"subscription", "one-time-purchase"}
    backend_status = _status(d, "backend")
    sync_status = _status(d, "cloudkit-icloud")
    return {
        "manifest_version": 2,
        "app": {"id": b["working_slug"], "name": b["product_name"], "owner": "ThoughtSnap Labs owner", "status": "discovery", "repository": None, "bundle_identifier": None},
        "product": {"problem": b["primary_user_problem"], "audience": [b["target_user"]], "value_proposition": b["core_value_proposition"], "summary": b["product_summary"], "core_journey": b["core_user_journey"], "v1_features": b["v1_features"], "release_goal": b["release_goal"], "success_metrics": [], "non_goals": b["explicit_exclusions"]},
        "platforms": {"mobile": "react-native-expo-typescript" if platform != "unknown" else "deferred", "ios": platform in {"ios", "ios-and-android"}, "android": platform in {"android", "ios-and-android"}, "minimum_ios": None, "minimum_android_api": None},
        "architecture": {"local_first": _status(d, "local-first"), "sync": "cloudkit" if sync_status == "required" else "deferred" if sync_status == "approval_required" else "none", "backend": "fastapi" if backend_status == "required" else "deferred" if backend_status == "deferred" else "none", "authentication": _status(d, "authentication"), "ai": _status(d, "ai-provider-proxy"), "reusable_systems": ["onboarding", "analytics", "release"] + (["paywall"] if paid else []), "decisions": [x["id"] for x in d]},
        "monetisation": {"model": money, "hard_paywall": paid, "iap_required": paid, "entitlement_source": "app-store-local" if paid else "none", "products": []},
        "data": {"classification": "confidential" if _status(d, "sensitive-data") == "required" else "internal", "expectations": b["data_and_privacy_expectations"], "personal_data": [], "analytics": [feature for feature in b["v1_features"] if "analytics" in feature.lower()], "retention": "deferred pending product and privacy review", "deletion": "deferred pending product and privacy review", "residency": None},
        "infrastructure": {"github": True, "render": backend_status == "required", "mongodb_atlas": False, "cloudkit": False, "environments": ["local"], "estimated_monthly_cost": 0},
        "delivery": {"eas_build": True, "eas_submit": True, "expo_updates": True, "update_policy": "Only policy-compliant JS/assets compatible with the installed runtime; staged rollout and rollback required.", "testflight_trigger": "manual", "automatic_eas_on_commit": False},
        "quality": {"required_evals": ["type-and-test-baseline", "architecture-security-review", "accessibility-baseline", "offline-recovery", "privacy-data-alignment", "no-automatic-eas-build", "release-readiness"], "supported_devices": [], "accessibility": True},
        "approvals": {"owner": "ThoughtSnap Labs owner", "gates": {key: {"required": True, "approver": "ThoughtSnap Labs owner", "status": "pending", "evidence": None, "approved_at": None} for key in ("testflight_build", "production_provisioning", "paid_tier_change", "destructive_action", "app_review_submission", "public_release")}},
    }


def _handoff(agent: str, brief: dict[str, Any], meta: dict[str, Any], decisions: list[dict[str, Any]], questions: list[dict[str, str]], created: str) -> dict[str, Any]:
    blocked = bool(questions) or agent == "infrastructure"
    objectives = {"builder": "Implement only after the planning pack and applicable decisions are approved.", "infrastructure": "Confirm that no infrastructure is provisioned until architecture requires and approvals permit it.", "app-marketing": "Draft factual product positioning after product decisions are approved.", "reviewer": "Review the planning pack, decisions, risks, schemas, and approval gates."}
    outputs = {"builder": ["implementation code and tests", "reviewable pull requests", "reviewer handoff"], "infrastructure": ["necessity and approval assessment", "resource inventory only if later authorised", "infrastructure handoff"], "app-marketing": ["fact-checked draft marketing text", "claim and compliance flags", "app-marketing handoff"], "reviewer": ["planning review report", "severity-classified findings", "approval recommendation"]}
    inputs = ["planning/app-manifest.yaml", "planning/architecture-decision-record.md", "planning/product-specification.md"]
    criteria = ["Use the current manifest revision", "Do not expand scope or bypass approval gates", "Return a structured handoff with verification evidence"]
    if agent == "builder":
        inputs.append("discovery/catalogue/reusable-component-catalogue.json")
        criteria.extend(["Inspect the reusable-component catalogue and use only reviewed approved entries", "Document why new implementation is necessary and preserve licensing and attribution"])
    return {"schema_version": SCHEMA_VERSION, "handoff_id": f"HO-PLAN-{agent.upper().replace('-', '_')}", "app_id": brief["working_slug"], "manifest_revision": meta["manifest_revision"], "from_agent": "app-engineer", "to_agent": agent, "status": "blocked" if blocked else "ready", "created_at": created, "scope": objectives[agent], "approval_gate": "planning-approval" if blocked else "none", "objective": objectives[agent], "inputs": inputs, "outputs": outputs[agent], "dependencies": [q["id"] for q in questions], "acceptance_criteria": criteria, "risks": sorted({risk for d in decisions for risk in d["risks"]}), "required_approvals": ["planning approval"] + (["production provisioning"] if agent == "infrastructure" else []), "next_actions": ["Resolve blockers and obtain narrow approval evidence before execution"]}


def _write_markdown(root: Path, b: dict[str, Any], d: list[dict[str, Any]], assumptions: list[str], questions: list[dict[str, str]]) -> None:
    def md(path: str, text: str) -> None: (root / path).write_text(text.rstrip() + "\n", encoding="utf-8", newline="\n")
    md("planning/product-specification.md", f"# Product Specification: {b['product_name']}\n\n## Summary\n\n{b['product_summary']}\n\n## Target user\n\n{b['target_user']}\n\n## Problem and value\n\n{b['primary_user_problem']}\n\n{b['core_value_proposition']}\n\n## Target platform\n\n{b['target_platform']}\n\n## Core journey\n\n" + "\n".join(f"{i}. {x}" for i, x in enumerate(b['core_user_journey'], 1)) + "\n\n## V1 features\n\n" + "\n".join(f"- {x}" for x in b['v1_features']) + f"\n\n## Commercial model\n\n{b['monetisation_model']}\n\n## Data and privacy\n\n{b['data_and_privacy_expectations']}\n\n## Service requirements\n\n- Backend: {b['backend_requirement']}\n- Authentication: {b['authentication_requirement']}\n- AI: {b['ai_requirement']}\n\n## Release goal\n\n{b['release_goal']}\n\n## Explicit exclusions\n\n" + "\n".join(f"- {x}" for x in b['explicit_exclusions']))
    adr = ["# Architecture Decision Record", "", "Statuses: `required`, `not_required`, `deferred`, or `approval_required`."]
    for x in d:
        adr += ["", f"## {x['id']}", "", f"- Status: `{x['status']}`", f"- Rationale: {x['rationale']}", f"- Evidence: {'; '.join(x['evidence'])}", f"- Risks: {'; '.join(x['risks'])}", f"- Downstream impact: {x['downstream_impact']}"]
    md("planning/architecture-decision-record.md", "\n".join(adr))
    md("planning/assumptions.md", "# Assumptions\n\n" + "\n".join(f"- A-{i:03d}: {x}" for i, x in enumerate(assumptions, 1)))
    md("planning/unresolved-questions.md", "# Unresolved Questions\n\n" + ("\n".join(f"- {q['id']} ({q['field']}, blocking={q['blocking']}): {q['question']}" for q in questions) if questions else "No unresolved questions."))
    feature_steps = "\n".join(f"{i + 5}. Implement and verify: {feature}" for i, feature in enumerate(b["v1_features"]))
    tail = len(b["v1_features"]) + 4
    md("planning/implementation-plan.md", "# Implementation Plan\n\nExecution is prohibited until planning approval and blocking questions are resolved.\n\n1. Resolve the unresolved-questions register and record narrow approval evidence.\n2. Approve the product specification, manifest, privacy expectations, and architecture decisions.\n3. Builder inspects the reusable-component catalogue, prefers compatible approved entries, requests review for unapproved candidates, and records why new implementation is necessary plus licensing and attribution considerations.\n4. Builder establishes the Expo/TypeScript project, typed boundaries, local quality baseline, and required user states.\n" + feature_steps + f"\n{tail + 1}. Reviewer verifies architecture, security, privacy, tests, and selected evals.\n{tail + 2}. Visual QA verifies the journey, offline/recovery states, supported devices, and accessibility.\n{tail + 3}. Release prepares a manual, gated TestFlight workflow; no build or submission occurs without approval.\n\nAcceptance: every V1 feature maps to tests and acceptance evidence, all manifest-selected evals pass, every reused component has approval evidence, and every applicable gate has narrow evidence.")
    md("planning/branch-plan.md", "# Branch Plan\n\n- `codex/bootstrap-mobile`: project baseline and CI; depends on planning approval.\n- `codex/local-domain-slice`: local model, persistence, and offline recovery.\n- `codex/product-journey`: core journey and required user states.\n- `codex/monetisation`: IAP and restore only if approved and required.\n- `codex/release-readiness`: manual release configuration after review.\n\nEach branch stays bounded, maps acceptance criteria, passes checks, and uses a reviewed pull request. No branch provisions infrastructure or triggers EAS automatically.")
