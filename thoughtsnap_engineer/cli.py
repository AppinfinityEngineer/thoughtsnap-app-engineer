"""Command-line interface for planning workspace generation and inspection."""

import argparse
import sys
from pathlib import Path

from .errors import EngineerError
from .discovery.catalogue import build_catalogue
from .discovery.service import discover_repositories, discovery_status
from .discovery.validation import validate_catalogue
from .generator import create_workspace
from .validator import validate_workspace, workspace_status


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="python -m thoughtsnap_engineer", description="Create planning workspaces and inspect approved local repositories. No services are contacted or provisioned.")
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
    discover = commands.add_parser("discover", help="inspect local source repositories and generate read-only reuse reports")
    discover.add_argument("--repo", required=True, action="append", type=Path, help="local repository path; repeat for multiple repositories")
    discover.add_argument("--name", action="append", help="friendly name corresponding to a --repo; repeat in the same order")
    discover.add_argument("--output-root", type=Path, default=Path("discovery"), help="discovery output root (default: discovery)")
    discover.add_argument("--ignore", action="append", default=[], help="additional path or file glob to exclude; repeat as needed")
    discover.add_argument("--max-file-size", type=int, default=1_000_000, help="largest text file to inspect in bytes (default: 1000000)")
    discover.add_argument("--dry-run", action="store_true", help="scan and summarize without writing reports")
    discover.add_argument("--force", action="store_true", help="replace an existing report; also requires --confirm-overwrite")
    discover.add_argument("--confirm-overwrite", action="store_true", help="confirm deliberate report replacement when used with --force")
    discover.add_argument("--allow-system-root", action="store_true", help="explicitly allow scanning an operating-system root directory")
    catalogue = commands.add_parser("catalogue", help="rebuild the combined reusable-component catalogue from local reports")
    catalogue.add_argument("--output-root", type=Path, default=Path("discovery"), help="discovery output root (default: discovery)")
    discovery_status_cmd = commands.add_parser("discovery-status", help="validate and summarize a discovery report or latest run")
    discovery_status_cmd.add_argument("--report", required=True, type=Path, help="report directory or discovery/reports/latest")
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
        if args.command == "discover":
            result = discover_repositories(
                args.repo, names=args.name, output_root=args.output_root, ignore_patterns=args.ignore,
                max_file_size=args.max_file_size, dry_run=args.dry_run, force=args.force,
                confirmed=args.confirm_overwrite, allow_system_root=args.allow_system_root,
            )
            print(f"Discovery: {'DRY RUN' if result['dry_run'] else 'COMPLETE'}")
            for repository in result["repositories"]:
                print(f"Repository: {repository['repository_id']} ({repository['candidate_count']} candidate(s))")
            print(f"Potential duplication findings: {result['duplication_candidate_count']}")
            if not result["dry_run"]:
                print(f"Catalogue components: {result['catalogue_component_count']}")
                print(f"Output root: {result['output_root']}")
            return 0
        if args.command == "catalogue":
            catalogue = build_catalogue(args.output_root)
            validation = validate_catalogue(args.output_root)
            print(f"Catalogue: {'VALID' if validation['valid'] else 'INVALID'} ({len(catalogue['components'])} component(s))")
            for error in validation["errors"]:
                print(f"ERROR {error}")
            return 0 if validation["valid"] else 2
        if args.command == "discovery-status":
            report = discovery_status(args.report)
            print(f"Discovery report: {'VALID' if report['valid'] else 'INVALID'}")
            validations = report.get("reports", [report])
            for validation in validations:
                print(f"Report: {validation['report']} ({'valid' if validation['valid'] else 'invalid'})")
                for error in validation["errors"]:
                    print(f"ERROR {error}")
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
