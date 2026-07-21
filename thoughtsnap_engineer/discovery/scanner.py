"""Safe, deterministic traversal of approved local source repositories."""

from __future__ import annotations

import fnmatch
import hashlib
import os
import re
from pathlib import Path
from typing import Any

from ..errors import DiscoveryError

SOURCE_MARKERS = {
    ".git", "package.json", "pyproject.toml", "requirements.txt", "setup.py",
    "Package.swift", "Podfile", "app.json", "app.config.js", "app.config.ts",
    "Cargo.toml", "go.mod",
}
TEXT_EXTENSIONS = {
    ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".py", ".swift",
    ".json", ".yaml", ".yml", ".toml", ".md", ".sh", ".bash", ".zsh",
    ".ps1", ".psm1", ".txt", ".ini", ".cfg", ".properties", ".gradle",
}
TEXT_NAMES = {
    "Dockerfile", "Podfile", "Gemfile", "Makefile", "Procfile", ".gitignore",
    "eas.json", "render.yaml", "render.yml",
}
IGNORED_DIRECTORIES = {
    ".git", "node_modules", "Pods", "build", "dist", "DerivedData", ".expo",
    ".next", ".nuxt", ".cache", ".pytest_cache", ".mypy_cache", ".ruff_cache",
    "__pycache__", "coverage", ".tox", ".venv", "venv", "vendor",
}
SECRET_SUFFIXES = {
    ".pem", ".key", ".p12", ".pfx", ".cer", ".crt", ".mobileprovision",
    ".provisionprofile", ".keystore", ".jks",
}
SECRET_NAME_PATTERNS = (
    ".env", ".env.*", "credentials*", "secrets*", "*secret*.json",
    "google-services.json", "GoogleService-Info.plist", "auth.json", ".npmrc",
    ".pypirc", "id_rsa*", "id_ed25519*",
)
SYMBOL_PATTERNS = {
    "typescript": re.compile(r"\b(?:export\s+(?:default\s+)?(?:async\s+)?(?:class|function|const|let|var|interface|type|enum)|class|function)\s+([A-Za-z_$][\w$]*)"),
    "javascript": re.compile(r"\b(?:export\s+(?:default\s+)?(?:async\s+)?(?:class|function|const|let|var)|class|function)\s+([A-Za-z_$][\w$]*)"),
    "python": re.compile(r"^\s*(?:async\s+)?(?:def|class)\s+([A-Za-z_]\w*)", re.MULTILINE),
    "swift": re.compile(r"\b(?:class|struct|enum|protocol|actor|func)\s+([A-Za-z_]\w*)"),
}


def repository_slug(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug or "repository"


def validate_repository(path: Path, allow_system_root: bool = False) -> Path:
    if not path.exists():
        raise DiscoveryError(f"Repository path does not exist: {path}")
    if not path.is_dir():
        raise DiscoveryError(f"Repository path is not a directory: {path}")
    resolved = path.resolve()
    if not allow_system_root and resolved == Path(resolved.anchor):
        raise DiscoveryError(f"Refusing to scan operating-system root without --allow-system-root: {resolved}")
    try:
        names = {item.name for item in resolved.iterdir()}
    except OSError as exc:
        raise DiscoveryError(f"Repository cannot be inspected: {resolved}: {exc}") from exc
    if not names.intersection(SOURCE_MARKERS) and not any(
        item.is_file() and item.suffix.lower() in TEXT_EXTENSIONS
        for item in resolved.iterdir()
    ):
        raise DiscoveryError(f"Path does not appear to be a source repository: {resolved}")
    return resolved


def _secret_bearing(name: str) -> bool:
    lower = name.lower()
    if Path(lower).suffix in SECRET_SUFFIXES:
        return True
    return any(fnmatch.fnmatch(lower, pattern.lower()) for pattern in SECRET_NAME_PATTERNS)


def _matches_ignore(relative: str, name: str, patterns: list[str]) -> bool:
    normalized = relative.replace("\\", "/")
    return any(fnmatch.fnmatch(normalized, pattern) or fnmatch.fnmatch(name, pattern) for pattern in patterns)


def _language(path: Path) -> str:
    suffix = path.suffix.lower()
    return {
        ".ts": "typescript", ".tsx": "typescript", ".js": "javascript",
        ".jsx": "javascript", ".mjs": "javascript", ".cjs": "javascript",
        ".py": "python", ".swift": "swift", ".json": "json",
        ".yaml": "yaml", ".yml": "yaml", ".toml": "toml", ".md": "markdown",
        ".sh": "shell", ".bash": "shell", ".zsh": "shell",
        ".ps1": "powershell", ".psm1": "powershell",
    }.get(suffix, "text")


def _symbols(text: str, language: str) -> list[str]:
    pattern = SYMBOL_PATTERNS.get(language)
    return sorted(set(pattern.findall(text)))[:100] if pattern else []


def scan_repository(
    path: Path,
    *,
    ignore_patterns: list[str] | None = None,
    max_file_size: int = 1_000_000,
    allow_system_root: bool = False,
) -> dict[str, Any]:
    """Read eligible text files without following symlinks or mutating the repository."""
    if max_file_size < 1:
        raise DiscoveryError("Maximum file size must be at least 1 byte")
    root = validate_repository(path, allow_system_root)
    patterns = ignore_patterns or []
    files: list[dict[str, Any]] = []
    excluded: list[dict[str, str]] = []
    for current, directory_names, file_names in os.walk(root, topdown=True, followlinks=False):
        current_path = Path(current)
        kept_directories: list[str] = []
        for directory in sorted(directory_names):
            relative = (current_path / directory).relative_to(root).as_posix()
            reason = None
            if directory in IGNORED_DIRECTORIES:
                reason = "excluded_directory"
            elif _secret_bearing(directory):
                reason = "secret_bearing_path"
            elif _matches_ignore(relative, directory, patterns):
                reason = "user_ignore_pattern"
            elif (current_path / directory).is_symlink():
                reason = "symlink"
            if reason:
                excluded.append({"path": relative + "/", "reason": reason})
            else:
                kept_directories.append(directory)
        directory_names[:] = kept_directories
        for filename in sorted(file_names):
            source = current_path / filename
            relative = source.relative_to(root).as_posix()
            reason = None
            if source.is_symlink():
                reason = "symlink"
            elif _secret_bearing(filename):
                reason = "secret_bearing_file"
            elif _matches_ignore(relative, filename, patterns):
                reason = "user_ignore_pattern"
            elif source.suffix.lower() not in TEXT_EXTENSIONS and filename not in TEXT_NAMES:
                reason = "unsupported_or_binary"
            else:
                try:
                    size = source.stat().st_size
                except OSError:
                    reason = "unreadable"
                    size = 0
                if not reason and size > max_file_size:
                    reason = "maximum_file_size"
            if reason:
                excluded.append({"path": relative, "reason": reason})
                continue
            try:
                raw = source.read_bytes()
            except OSError:
                excluded.append({"path": relative, "reason": "unreadable"})
                continue
            if b"\x00" in raw[:8192]:
                excluded.append({"path": relative, "reason": "binary_content"})
                continue
            try:
                text = raw.decode("utf-8-sig")
            except UnicodeDecodeError:
                excluded.append({"path": relative, "reason": "non_utf8_text"})
                continue
            language = _language(source)
            normalized = "\n".join(line.rstrip() for line in text.replace("\r\n", "\n").split("\n")).strip()
            files.append({
                "path": relative,
                "size_bytes": len(raw),
                "language": language,
                "content_hash": "sha256:" + hashlib.sha256(normalized.encode("utf-8")).hexdigest(),
                "symbols": _symbols(text, language),
                "text": text,
            })
    return {
        "root": str(root),
        "files": sorted(files, key=lambda item: item["path"].lower()),
        "excluded": sorted(excluded, key=lambda item: (item["path"].lower(), item["reason"])),
        "max_file_size": max_file_size,
        "ignore_patterns": sorted(patterns),
    }
