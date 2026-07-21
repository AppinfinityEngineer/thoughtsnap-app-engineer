"""Versioned contracts and repository defaults."""

from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parent
REPOSITORY_ROOT = PACKAGE_ROOT.parent
SCHEMA_ROOT = REPOSITORY_ROOT / "schemas" / "v1"
SCHEMA_VERSION = "1.0.0"
ENGINE_VERSION = "0.3.0"
DISCOVERY_SCHEMA_VERSION = "1.0.0"

REQUIRED_BRIEF_FIELDS = (
    "product_name", "working_slug", "product_summary", "target_user",
    "primary_user_problem", "core_value_proposition", "target_platform",
    "core_user_journey", "v1_features", "monetisation_model",
    "data_and_privacy_expectations", "backend_requirement",
    "authentication_requirement", "ai_requirement", "release_goal",
    "explicit_exclusions",
)

HEADING_ALIASES = {
    "product name": "product_name", "working slug": "working_slug",
    "product summary": "product_summary", "target user": "target_user",
    "primary user problem": "primary_user_problem",
    "core value proposition": "core_value_proposition",
    "target platform": "target_platform", "core user journey": "core_user_journey",
    "v1 features": "v1_features", "monetisation model": "monetisation_model",
    "data and privacy expectations": "data_and_privacy_expectations",
    "backend requirement": "backend_requirement",
    "authentication requirement": "authentication_requirement",
    "ai requirement": "ai_requirement", "release goal": "release_goal",
    "explicit exclusions": "explicit_exclusions",
    "out of scope": "explicit_exclusions",
}

DECISION_IDS = (
    "react-native-expo", "local-first", "backend", "fastapi", "mongodb-atlas",
    "cloudkit-icloud", "authentication", "ai-provider-proxy", "analytics",
    "liveops", "subscription-iap", "offline-behaviour", "sensitive-data",
    "infrastructure", "release-approval-gates",
)

REQUIRED_FILES = (
    "input/original-product-brief.md", "input/normalized-product-brief.yaml",
    "planning/product-specification.md", "planning/architecture-decision-record.md",
    "planning/app-manifest.yaml", "planning/implementation-plan.md",
    "planning/branch-plan.md", "planning/assumptions.md",
    "planning/unresolved-questions.md", "handoffs/builder-handoff.json",
    "handoffs/infrastructure-handoff.json", "handoffs/app-marketing-handoff.json",
    "handoffs/reviewer-handoff.json", "validation/planning-validation-report.json",
    "validation/planning-validation-summary.md", "workspace-metadata.json",
)
