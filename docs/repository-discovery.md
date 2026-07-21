# Local Repository Discovery

Phase 3A inventories reusable implementation candidates from local ThoughtSnap Labs source repositories. It performs deterministic, read-only static inspection and writes reports only under the selected discovery output root. It does not modify a scanned repository, execute builds, contact a network or provider, read Git object data, extract packages, or approve reuse.

## Approval and safety model

A repository is approved for a scan when its local path is supplied explicitly with `--repo` by an authorised operator. The path must exist, be a directory, and contain source-repository markers or supported source files. Operating-system roots are rejected unless `--allow-system-root` is deliberately supplied. Symlinks are not followed. The output root must be outside every scanned repository, so even generated reports cannot mutate a source repository.

Discovery automatically excludes `.env` variants, credential and secret files, certificates, keys, provisioning profiles, service configuration likely to contain credentials, `.git`, `node_modules`, `Pods`, build/dist/DerivedData, dependency environments, coverage, caches, unsupported binaries, non-UTF-8 files, and oversized files. Reports contain paths, symbol names, dependency/configuration references, and normalized hashes—not full source files or secret values.

## Commands

From the repository root with Python 3.11 or newer:

```powershell
python -m thoughtsnap_engineer discover --repo "C:\path\to\repo"
python -m thoughtsnap_engineer discover --repo "C:\repo one" --name "Repo One" --repo "C:\repo two" --name "Repo Two"
python -m thoughtsnap_engineer discover --repo "C:\path\to\repo" --ignore "generated/*" --max-file-size 500000 --dry-run
python -m thoughtsnap_engineer discover --repo "C:\path\to\repo" --force --confirm-overwrite
python -m thoughtsnap_engineer catalogue
python -m thoughtsnap_engineer discovery-status --report discovery/reports/latest
```

`--name` values correspond to `--repo` values in order. `--ignore` may be repeated and accepts file or normalized path globs. `--output-root` changes the report/catalogue location. A report is never replaced unless both overwrite flags are present. Dry-run scans and summarizes without writing output.

## Supported analysis

The scanner reads UTF-8 TypeScript, JavaScript, Python, Swift, JSON, YAML, TOML, Markdown, shell, and PowerShell text. Transparent substring and symbol heuristics detect package managers, languages, Expo, React Native, StoreKit/IAP libraries, FastAPI, MongoDB/Motor, Render, EAS, GitHub Actions, test frameworks, analytics, navigation, persistence, CloudKit, API clients, UI/design-system structure, and other reusable categories.

Confidence combines file-path evidence, relevant symbol names, and associated tests. Duplicate findings compare safe normalized hashes, file names, and exported symbol names across repositories. Scores express heuristic confidence only; they do not establish semantic equivalence, quality, production use, licensing, or compatibility.

## Output

```text
discovery/
  reports/<repository-slug>/
    report-metadata.json
    repository-summary.json
    technology-profile.json
    reusable-components.json
    duplication-candidates.json
    risks-and-gaps.json
    discovery-summary.md
    evidence/file-index.json
    evidence/component-evidence.json
  reports/latest/discovery-run.json
  catalogue/reusable-component-catalogue.json
  catalogue/reusable-component-catalogue.md
  catalogue/repository-registry.json
```

All primary JSON outputs validate against `schemas/v1/`. The registry records the explicit CLI authorization basis and read-only posture. Catalogue merges use stable component IDs, avoid exact duplicates, retain source evidence, and preserve reviewed status/history where practical.

## Review lifecycle and Builder use

New candidates always start as `discovered`. Valid states are `discovered`, `under_review`, `approved`, `rejected`, and `superseded`; discovery never sets `approved`. Owner or Reviewer approval is required before Builder reuse. Builder must inspect the catalogue, prefer compatible approved entries, request review for unapproved candidates, explain any new implementation, avoid blind copying, and preserve provenance, licensing, and attribution.

## Limitations

Phase 3A uses lightweight syntax and text heuristics rather than compiler-grade semantic parsing. It cannot prove behaviour, test coverage, production usage, security, accessibility, licence compatibility, or extraction readiness. It scans only explicitly supplied local paths, reads UTF-8 text within the size limit, does not traverse symlinks, and does not resolve remote dependencies or commits. Human review remains mandatory.
