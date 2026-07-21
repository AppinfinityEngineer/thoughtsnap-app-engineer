"""Markdown product brief parsing and normalization."""

import re
from pathlib import Path
from typing import Any

from .constants import HEADING_ALIASES, REQUIRED_BRIEF_FIELDS, SCHEMA_VERSION
from .errors import BriefValidationError

SLUG_RE = re.compile(r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$")
LIST_FIELDS = {"core_user_journey", "v1_features", "explicit_exclusions"}
ENUMS = {
    "target_platform": {"ios", "android", "ios-and-android", "unknown"},
    "monetisation_model": {"free", "one-time-purchase", "subscription", "unknown"},
    "backend_requirement": {"required", "not-required", "unknown"},
    "authentication_requirement": {"required", "not-required", "unknown"},
    "ai_requirement": {"required", "not-required", "unknown"},
}


def _heading_key(text: str) -> str | None:
    clean = re.sub(r"[*_`]", "", text).strip().lower().rstrip(":")
    return HEADING_ALIASES.get(clean)


def parse_brief(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise BriefValidationError(f"Product brief not found: {path}")
    sections: dict[str, list[str]] = {}
    current: str | None = None
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        match = re.match(r"^#{1,6}\s+(.+?)\s*$", line)
        if match:
            current = _heading_key(match.group(1))
            if current:
                sections.setdefault(current, [])
            continue
        if current is not None:
            sections[current].append(line.rstrip())

    missing = [name for name in REQUIRED_BRIEF_FIELDS if not _content(sections.get(name, []))]
    if missing:
        readable = ", ".join(name.replace("_", " ") for name in missing)
        raise BriefValidationError(f"Product brief is missing required field(s): {readable}. Add each as a Markdown heading with a value.")

    result: dict[str, Any] = {"schema_version": SCHEMA_VERSION}
    for field in REQUIRED_BRIEF_FIELDS:
        content = _content(sections[field])
        if field in LIST_FIELDS:
            values = [re.sub(r"^[-*+]\s+|^\d+[.)]\s+", "", x).strip() for x in content if x.strip()]
            result[field] = values
        else:
            result[field] = " ".join(x.strip() for x in content if x.strip())

    if not SLUG_RE.fullmatch(result["working_slug"]):
        raise BriefValidationError("working slug must use lowercase kebab-case (for example, sample-focus-app)")
    for field, allowed in ENUMS.items():
        value = result[field].lower()
        if value not in allowed:
            raise BriefValidationError(f"{field.replace('_', ' ')} has invalid value '{result[field]}'; expected one of: {', '.join(sorted(allowed))}")
        result[field] = value
    return result


def _content(lines: list[str]) -> list[str]:
    return [line for line in lines if line.strip()]
