"""Combined reusable-component catalogue and repository registry management."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..errors import DiscoveryError
from ..serialization import read, write

REVIEWED_STATUSES = {"under_review", "approved", "rejected", "superseded"}


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def merge_candidates(existing: dict[str, Any] | None, candidates: list[dict[str, Any]]) -> dict[str, Any]:
    previous = existing if isinstance(existing, dict) else {}
    existing_by_id = {item.get("component_id"): item for item in previous.get("components", []) if isinstance(item, dict)}
    merged: dict[str, dict[str, Any]] = dict(existing_by_id)
    history = list(previous.get("history", []))
    unique_candidates = {candidate["component_id"]: candidate for candidate in candidates}
    for component_id in sorted(unique_candidates):
        candidate = unique_candidates[component_id]
        component_id = candidate["component_id"]
        prior = existing_by_id.get(component_id)
        item = dict(candidate)
        if prior and prior.get("status") in REVIEWED_STATUSES:
            item["status"] = prior["status"]
            if "review" in prior:
                item["review"] = prior["review"]
        if prior != item:
            history.append({
                "recorded_at": _now(),
                "component_id": component_id,
                "event": "updated" if prior else "discovered",
                "previous_status": prior.get("status") if prior else None,
                "status": item["status"],
            })
        merged[component_id] = item
    return {
        "schema_version": "1.0.0",
        "updated_at": _now(),
        "approval_policy": "Candidates are not approved automatically. Owner or Reviewer approval is required before Builder reuse.",
        "components": [merged[key] for key in sorted(merged)],
        "history": history,
    }


def catalogue_markdown(catalogue: dict[str, Any]) -> str:
    lines = [
        "# Reusable Component Catalogue", "",
        "Generated from local, read-only repository discovery. Entries are evidence pointers, not permission to copy code.", "",
        "Builder may use only `approved` entries. `discovered` entries require owner or Reviewer review.", "",
        "| Component | Category | Status | Source | Confidence | Recommendation |", "|---|---|---|---|---:|---|",
    ]
    for item in catalogue["components"]:
        lines.append(f"| `{item['component_id']}` | {item['category']} | {item['status']} | `{item['source_repository']}` | {item['confidence_score']:.2f} | {item['recommended_action']} |")
    if not catalogue["components"]:
        lines.append("| _None discovered_ |  |  |  |  |  |")
    return "\n".join(lines) + "\n"


def build_catalogue(output_root: Path) -> dict[str, Any]:
    reports_root = output_root / "reports"
    candidates: list[dict[str, Any]] = []
    if reports_root.is_dir():
        for path in sorted(reports_root.glob("*/reusable-components.json")):
            document = read(path)
            candidates.extend(document.get("components", []))
    catalogue_path = output_root / "catalogue" / "reusable-component-catalogue.json"
    existing = read(catalogue_path) if catalogue_path.is_file() else None
    catalogue = merge_candidates(existing, candidates)
    write(catalogue_path, catalogue)
    markdown_path = output_root / "catalogue" / "reusable-component-catalogue.md"
    markdown_path.write_text(catalogue_markdown(catalogue), encoding="utf-8", newline="\n")
    registry_path = output_root / "catalogue" / "repository-registry.json"
    if not registry_path.is_file():
        write(registry_path, {"schema_version": "1.0.0", "repositories": []})
    return catalogue


def load_catalogue(output_root: Path) -> dict[str, Any]:
    path = output_root / "catalogue" / "reusable-component-catalogue.json"
    if not path.is_file():
        raise DiscoveryError(f"Reusable component catalogue not found: {path}. Run discover or catalogue first.")
    return read(path)
