"""Evidence-led architecture decisions with explicit deferral."""

from typing import Any

from .constants import SCHEMA_VERSION


def build_decisions(brief: dict[str, Any]) -> list[dict[str, Any]]:
    text = " ".join(str(v) for v in brief.values()).lower()
    backend = brief["backend_requirement"]
    auth = brief["authentication_requirement"]
    ai = brief["ai_requirement"]
    monetisation = brief["monetisation_model"]
    local = any(word in text for word in ("local-first", "offline", "on-device", "on device"))
    cloud = any(word in text for word in ("cloud sync", "icloud", "cloudkit", "optional sync"))
    analytics = "analytics" in text
    sensitive = any(word in text for word in ("sensitive", "health", "location", "personal data", "private"))

    def item(identifier: str, status: str, rationale: str, evidence: str, risks: list[str], impact: str) -> dict[str, Any]:
        return {"id": identifier, "status": status, "rationale": rationale,
                "evidence": [evidence], "risks": risks, "downstream_impact": impact}

    direct = lambda value: "required" if value == "required" else "not_required" if value == "not-required" else "deferred"
    decisions = [
        item("react-native-expo", "required" if brief["target_platform"] != "unknown" else "deferred",
             "Repository mobile default fits the stated mobile target." if brief["target_platform"] != "unknown" else "The target platform must be resolved first.",
             f"Target platform: {brief['target_platform']}", ["Native capabilities may require a development build."], "Builder uses React Native, Expo, and strict TypeScript once approved."),
        item("local-first", "required" if local else "deferred", "The brief explicitly expects useful device-local or offline behaviour." if local else "The brief does not establish a storage and offline model.",
             f"Data/privacy and journey: {brief['data_and_privacy_expectations']}", ["Data loss or conflict if persistence semantics are incomplete."], "Builder defines local persistence, backup, deletion, and recovery."),
        item("backend", direct(backend), "Preserve the brief's explicit backend requirement without inferring infrastructure.", f"Backend requirement: {backend}", ["Shared or trusted features would require this decision to be revisited."] if backend == "not-required" else ["Deferred backend choice can block shared or trusted features."], "Infrastructure may proceed only when required and approved."),
        item("fastapi", "required" if backend == "required" else "not_required" if backend == "not-required" else "deferred", "FastAPI is the repository default only for a justified backend.", f"Backend requirement: {backend}", ["Adding FastAPI without a justified backend would create avoidable operations."] if backend == "not-required" else ["Framework selection remains blocked while backend need is unknown."], "Builder adds no backend when not required."),
        item("mongodb-atlas", "approval_required" if backend == "required" else "not_required" if backend == "not-required" else "deferred", "Atlas is conditional on a shared server-side data model and needs separate confirmation.", f"Backend requirement: {backend}", ["Unnecessary shared storage increases privacy and operational cost."], "Infrastructure must not provision Atlas without an approved data model."),
        item("cloudkit-icloud", "approval_required" if cloud else "not_required", "Optional Apple cloud sync is a product and privacy choice." if cloud else "No CloudKit or iCloud requirement is stated.", f"Brief cloud-sync evidence: {'present' if cloud else 'absent'}", ["Account availability, conflicts, deletion, and platform scope need definition."], "Builder keeps sync behind an interface; Infrastructure does not provision it."),
        item("authentication", direct(auth), "Preserve the stated authentication requirement.", f"Authentication requirement: {auth}", ["Future account-owned or shared data would require this decision to be revisited."] if auth == "not-required" else ["An unresolved identity model blocks account-owned data flows."], "Builder implements no identity flow until this is required."),
        item("ai-provider-proxy", direct(ai), "AI and any provider/proxy must be justified by the product brief.", f"AI requirement: {ai}", ["Future AI scope would require privacy, cost, latency, and secret-handling review."] if ai == "not-required" else ["Provider choice affects privacy, cost, latency, and secret handling."], "No AI integration or credentials may be created while deferred or not required."),
        item("analytics", "required" if analytics else "deferred", "The brief requests analytics." if analytics else "Analytics scope and events are not specified.", f"Analytics evidence: {'present' if analytics else 'absent'}", ["Event collection can exceed user expectations without minimisation."], "Builder uses a typed, privacy-reviewed event contract only when defined."),
        item("liveops", "not_required", "No dynamic remote configuration need is established.", "No LiveOps requirement in the brief.", ["Adding remote configuration would create unnecessary policy and failure risk."], "Builder uses static safe defaults for v1."),
        item("subscription-iap", "required" if monetisation in {"subscription", "one-time-purchase"} else "not_required" if monetisation == "free" else "deferred",
             "Digital paid access uses App Store-compliant IAP.", f"Monetisation model: {monetisation}", ["Pricing, entitlement, restore, and disclosures need approval and testing."], "Builder plans an entitlement boundary; Release requires configured products."),
        item("offline-behaviour", "required" if local else "deferred", "Offline behaviour follows the local-first expectation." if local else "The brief does not state offline behaviour.", f"Local/offline evidence: {'present' if local else 'absent'}", ["Unclear offline writes can cause silent data loss."], "Acceptance criteria cover offline, reconnection, and recovery."),
        item("sensitive-data", "required" if sensitive else "not_required", "The brief indicates private or sensitive information." if sensitive else "No sensitive data category is stated; data minimisation still applies.", brief["data_and_privacy_expectations"], ["Classification may change after privacy review."], "Reviewer verifies storage, logging, retention, and deletion."),
        item("infrastructure", "approval_required" if backend == "required" or cloud else "not_required" if backend == "not-required" else "deferred", "Infrastructure follows only approved backend or sync needs.", f"Backend={backend}; optional cloud sync={'yes' if cloud else 'no'}", ["Provisioning before approval violates the operating model."], "Infrastructure handoff is blocked or no-op until requirements and gates allow work."),
        item("release-approval-gates", "approval_required", "Existing Engineering OS gates remain mandatory and distinct.", "Repository release and approval standards.", ["One approval cannot be reused for another gate."], "TestFlight, production, paid changes, destructive actions, App Review, and public release remain pending."),
    ]
    return decisions


def questions_for(brief: dict[str, Any], decisions: list[dict[str, Any]]) -> list[dict[str, str]]:
    questions: list[dict[str, str]] = []
    for field in ("target_platform", "monetisation_model", "backend_requirement", "authentication_requirement", "ai_requirement"):
        if brief[field] == "unknown":
            questions.append({"id": f"Q-{len(questions)+1:03d}", "field": field, "question": f"What should the {field.replace('_', ' ')} be?", "blocking": "yes"})
    for decision in decisions:
        if decision["id"] != "release-approval-gates" and decision["status"] in {"deferred", "approval_required"} and not any(q["field"] == decision["id"] for q in questions):
            questions.append({"id": f"Q-{len(questions)+1:03d}", "field": decision["id"], "question": f"Resolve or approve the {decision['id'].replace('-', ' ')} decision and record evidence.", "blocking": "yes"})
    return questions
