"""Validation of generated discovery JSON against versioned contracts."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..constants import SCHEMA_ROOT
from ..errors import DiscoveryError
from ..schema import validate
from ..serialization import read

REPORT_SCHEMAS = {
    "report-metadata.json": "discovery-report-metadata.schema.json",
    "repository-summary.json": "repository-summary.schema.json",
    "technology-profile.json": "technology-profile.schema.json",
    "reusable-components.json": "reusable-component-candidate-list.schema.json",
    "duplication-candidates.json": "duplication-candidate-list.schema.json",
    "risks-and-gaps.json": "risk-and-gap-report.schema.json",
    "evidence/file-index.json": "discovery-file-index.schema.json",
    "evidence/component-evidence.json": "component-evidence.schema.json",
}
CATALOGUE_SCHEMAS = {
    "reusable-component-catalogue.json": "reusable-component-catalogue.schema.json",
    "repository-registry.json": "repository-registry.schema.json",
}


def _schema(name: str) -> dict[str, Any]:
    return read(SCHEMA_ROOT / name)


def validate_document(document: Any, schema_name: str) -> list[str]:
    return validate(document, _schema(schema_name))


def validate_report(report_path: Path) -> dict[str, Any]:
    if not report_path.is_dir():
        raise DiscoveryError(f"Discovery report directory not found: {report_path}")
    errors: list[str] = []
    for filename, schema_name in REPORT_SCHEMAS.items():
        path = report_path / filename
        if not path.is_file():
            errors.append(f"missing required report file: {filename}")
            continue
        try:
            errors.extend(f"{filename}: {message}" for message in validate_document(read(path), schema_name))
        except (OSError, ValueError, UnicodeError) as exc:
            errors.append(f"{filename}: {exc}")
    return {"valid": not errors, "errors": errors, "report": str(report_path.resolve())}


def validate_catalogue(output_root: Path) -> dict[str, Any]:
    errors: list[str] = []
    root = output_root / "catalogue"
    for filename, schema_name in CATALOGUE_SCHEMAS.items():
        path = root / filename
        if not path.is_file():
            errors.append(f"missing required catalogue file: {filename}")
            continue
        errors.extend(f"{filename}: {message}" for message in validate_document(read(path), schema_name))
    return {"valid": not errors, "errors": errors, "catalogue": str(root.resolve())}
