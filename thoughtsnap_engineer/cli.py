"""Command-line interface for planning workspace generation and inspection."""

import argparse
import sys
from pathlib import Path

from .errors import EngineerError
from .generator import create_workspace
from .validator import validate_workspace, workspace_status


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="python -m thoughtsnap_engineer", description="Create and validate ThoughtSnap Labs planning workspaces. No services are contacted or provisioned.")
    commands = root.add_subparsers(dest="command", required=True)
    new = commands.add_parser("new", help="create a planning workspace from a Markdown product brief")
    new.add_argument("--brief", required=True, type=Path, help="path to the Markdown product brief")
    new.add_argument("--workspace-root", type=Path, default=Path("workspaces"), help="parent output directory (default: workspaces)")
    new.add_argument("--force", action="store_true", help="replace an existing workspace; also requires --confirm-overwrite")
    new.add_argument("--confirm-overwrite", action="store_true", help="confirm deliberate replacement when used with --force")
    validate_cmd = commands.add_parser("validate", help="validate required files, schemas, references, gates, and unknown tracking")
    validate_cmd.add_argument("--workspace", required=True, type=Path, help="planning workspace directory")
    status = commands.add_parser("status", help="show blockers, approvals, and downstream agent readiness")
    status.add_argument("--workspace", required=True, type=Path, help="planning workspace directory")
    return root


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        if args.command == "new":
            workspace = create_workspace(args.brief, args.workspace_root, args.force, args.confirm_overwrite)
            report = validate_workspace(workspace, write_report=False)
            print(f"Created planning workspace: {workspace}")
            print(f"Validation: {'PASS' if report['valid'] else 'FAIL'} ({report['error_count']} error(s), {report['warning_count']} warning(s))")
            return 0 if report["valid"] else 2
        if args.command == "validate":
            report = validate_workspace(args.workspace, write_report=True)
            print(f"Validation: {'PASS' if report['valid'] else 'FAIL'}")
            print(f"Errors: {report['error_count']}; warnings/blockers: {report['warning_count']}")
            for issue in report["errors"]: print(f"ERROR [{issue['code']}] {issue['path']}: {issue['message']}")
            for issue in report["warnings"]: print(f"WARN  [{issue['code']}] {issue['path']}: {issue['message']}")
            return 0 if report["valid"] else 2
        status = workspace_status(args.workspace)
        print(f"Workspace: {status['slug']}")
        print(f"Validation: {'valid' if status['valid'] else 'invalid'}")
        print("Blockers: " + (", ".join(status["blockers"]) or "none"))
        print("Approval requirements: " + (", ".join(status["approval_requirements"]) or "none"))
        print("Can proceed: " + ", ".join(status["can_proceed"]))
        print("Must wait: " + ", ".join(status["must_wait"]))
        return 0
    except (EngineerError, OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
