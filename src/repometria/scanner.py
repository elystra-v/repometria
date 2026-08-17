"""Read-only repository scanning for RepoMetria."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import os
from pathlib import Path
import re
import tokenize


IGNORED_DIRECTORIES = {
    ".git",
    ".hg",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".svn",
    ".tox",
    ".venv",
    "__pycache__",
    "build",
    "coverage",
    "dist",
    "env",
    "node_modules",
    "target",
    "vendor",
    "venv",
}

IMPORTANT_EXACT_NAMES = {
    ".editorconfig",
    ".gitignore",
    "cargo.toml",
    "dockerfile",
    "gemfile",
    "go.mod",
    "makefile",
    "package.json",
    "pom.xml",
    "pyproject.toml",
    "requirements.txt",
    "setup.cfg",
    "setup.py",
    "tox.ini",
    "tsconfig.json",
}

TODO_PATTERN = re.compile(r"\b(TODO|FIXME|HACK)\b")

HASH_COMMENT_SUFFIXES = {
    ".cfg",
    ".conf",
    ".ini",
    ".pl",
    ".r",
    ".rb",
    ".sh",
    ".toml",
    ".yaml",
    ".yml",
}
HASH_COMMENT_NAMES = {
    ".env",
    ".gitignore",
    "dockerfile",
    "makefile",
    "requirements.txt",
}
SLASH_COMMENT_SUFFIXES = {
    ".c",
    ".cc",
    ".cpp",
    ".cs",
    ".css",
    ".go",
    ".h",
    ".hpp",
    ".java",
    ".js",
    ".jsx",
    ".kt",
    ".kts",
    ".php",
    ".rs",
    ".scss",
    ".swift",
    ".ts",
    ".tsx",
}


@dataclass(frozen=True)
class FileInfo:
    path: Path
    size: int


@dataclass
class ScanResult:
    root: Path
    files: list[FileInfo]
    tree_entries: list[tuple[Path, bool]]
    extension_counts: Counter[str]
    important_files: list[Path]
    comment_markers: list[tuple[Path, int, str, str]]
    technology_signals: dict[str, list[str]]
    test_directories: list[Path]
    warnings: list[str]


def _extension_label(path: Path) -> str:
    suffixes = [suffix.lower() for suffix in path.suffixes]
    if suffixes[-2:] in ([".tar", ".gz"], [".tar", ".bz2"], [".tar", ".xz"]):
        return "".join(suffixes[-2:])
    return suffixes[-1] if suffixes else "[no extension]"


def _is_important(relative_path: Path) -> bool:
    name = relative_path.name.lower()
    parts = tuple(part.lower() for part in relative_path.parts)
    return (
        name in IMPORTANT_EXACT_NAMES
        or name.startswith("readme")
        or name.startswith("docker-compose.")
        or name.startswith("compose.")
        or name.startswith("requirements-")
        or name.startswith(".eslintrc")
        or name.startswith(".prettierrc")
        or (len(parts) >= 3 and parts[0:2] == (".github", "workflows"))
    )


def _is_probably_text(path: Path) -> bool:
    try:
        with path.open("rb") as stream:
            return b"\0" not in stream.read(8192)
    except OSError:
        raise


def _find_comment_markers(
    path: Path, relative_path: Path
) -> list[tuple[Path, int, str, str]]:
    if not _is_probably_text(path):
        return []

    matches: list[tuple[Path, int, str, str]] = []

    def add_matches(line_number: int, comment: str) -> None:
        for marker_match in TODO_PATTERN.finditer(comment):
            matches.append(
                (
                    relative_path,
                    line_number,
                    marker_match.group(1),
                    comment.strip()[:160],
                )
            )

    if path.suffix.lower() == ".py":
        try:
            with tokenize.open(path) as stream:
                for token in tokenize.generate_tokens(stream.readline):
                    if token.type == tokenize.COMMENT:
                        add_matches(token.start[0], token.string)
        except (IndentationError, SyntaxError, tokenize.TokenError, UnicodeDecodeError):
            pass
        return matches

    suffix = path.suffix.lower()
    name = path.name.lower()
    uses_hash_comments = suffix in HASH_COMMENT_SUFFIXES or name in HASH_COMMENT_NAMES
    uses_slash_comments = suffix in SLASH_COMMENT_SUFFIXES
    uses_html_comments = suffix in {".htm", ".html", ".md", ".markdown", ".xml"}
    uses_sql_comments = suffix == ".sql"
    in_block_comment = False
    in_html_comment = False

    with path.open("r", encoding="utf-8", errors="replace") as stream:
        for line_number, line in enumerate(stream, start=1):
            comments: list[str] = []
            if uses_hash_comments and "#" in line:
                comments.append(line.split("#", 1)[1])
            if uses_slash_comments and "//" in line:
                comments.append(line.split("//", 1)[1])
            if uses_sql_comments and "--" in line:
                comments.append(line.split("--", 1)[1])

            if uses_slash_comments:
                if in_block_comment:
                    comments.append(line.split("*/", 1)[0])
                    in_block_comment = "*/" not in line
                elif "/*" in line:
                    block_text = line.split("/*", 1)[1]
                    comments.append(block_text.split("*/", 1)[0])
                    in_block_comment = "*/" not in block_text

            if uses_html_comments:
                if in_html_comment:
                    comments.append(line.split("-->", 1)[0])
                    in_html_comment = "-->" not in line
                elif "<!--" in line:
                    comment_text = line.split("<!--", 1)[1]
                    comments.append(comment_text.split("-->", 1)[0])
                    in_html_comment = "-->" not in comment_text

            for comment in comments:
                add_matches(line_number, comment)
    return matches


def _technology_signals(files: list[FileInfo]) -> dict[str, list[str]]:
    paths = {info.path.as_posix().lower() for info in files}
    names = {info.path.name.lower() for info in files}
    suffixes = {info.path.suffix.lower() for info in files}
    signals: dict[str, list[str]] = {}

    rules = {
        "Python": ({".py"}, {"pyproject.toml", "requirements.txt", "setup.py"}),
        "JavaScript": ({".js", ".jsx", ".mjs", ".cjs"}, set()),
        "TypeScript": ({".ts", ".tsx"}, {"tsconfig.json"}),
        "Node.js": (set(), {"package.json"}),
        "Docker": (set(), {"dockerfile", "docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml"}),
        "Rust": ({".rs"}, {"cargo.toml"}),
        "Go": ({".go"}, {"go.mod"}),
        "Java": ({".java"}, {"pom.xml", "build.gradle", "build.gradle.kts"}),
        "Ruby": ({".rb"}, {"gemfile"}),
        "PHP": ({".php"}, {"composer.json"}),
        "C/C++": ({".c", ".h", ".cc", ".cpp", ".cxx", ".hpp"}, set()),
        "C#": ({".cs"}, set()),
    }

    for label, (rule_suffixes, rule_names) in rules.items():
        evidence = sorted((suffixes & rule_suffixes) | (names & rule_names))
        if evidence:
            signals[label] = evidence

    workflow_paths = sorted(
        path for path in paths if path.startswith(".github/workflows/")
    )
    if workflow_paths:
        signals["GitHub Actions"] = workflow_paths

    return signals


def scan_repository(root: Path, tree_depth: int = 4) -> ScanResult:
    """Scan *root* without following links or writing to it."""
    files: list[FileInfo] = []
    tree_entries: list[tuple[Path, bool]] = []
    important_files: list[Path] = []
    comment_markers: list[tuple[Path, int, str, str]] = []
    test_directories: list[Path] = []
    warnings: list[str] = []

    def walk(directory: Path, relative_directory: Path) -> None:
        try:
            entries = sorted(os.scandir(directory), key=lambda entry: entry.name.lower())
        except OSError as error:
            display = relative_directory.as_posix() or "."
            warnings.append(f"Could not read directory {display}: {error.strerror or error}")
            return

        for entry in entries:
            relative_path = relative_directory / entry.name
            try:
                is_directory = entry.is_dir(follow_symlinks=False)
                is_file = entry.is_file(follow_symlinks=False)
            except OSError as error:
                warnings.append(
                    f"Could not inspect {relative_path.as_posix()}: {error.strerror or error}"
                )
                continue

            if is_directory:
                if entry.name.lower() in IGNORED_DIRECTORIES:
                    continue
                if len(relative_path.parts) <= tree_depth:
                    tree_entries.append((relative_path, True))
                if entry.name.lower() in {"test", "tests"}:
                    test_directories.append(relative_path)
                walk(Path(entry.path), relative_path)
                continue

            if not is_file:
                continue

            try:
                size = entry.stat(follow_symlinks=False).st_size
            except OSError as error:
                warnings.append(
                    f"Could not stat {relative_path.as_posix()}: {error.strerror or error}"
                )
                continue

            files.append(FileInfo(relative_path, size))
            if len(relative_path.parts) <= tree_depth:
                tree_entries.append((relative_path, False))
            if _is_important(relative_path):
                important_files.append(relative_path)
            try:
                comment_markers.extend(
                    _find_comment_markers(Path(entry.path), relative_path)
                )
            except OSError as error:
                warnings.append(
                    f"Could not read {relative_path.as_posix()}: {error.strerror or error}"
                )

    walk(root, Path())
    files.sort(key=lambda info: info.path.as_posix().lower())
    tree_entries.sort(key=lambda item: item[0].as_posix().lower())
    important_files.sort(key=lambda path: path.as_posix().lower())
    comment_markers.sort(key=lambda item: (item[0].as_posix().lower(), item[1], item[2]))
    test_directories.sort(key=lambda path: path.as_posix().lower())
    extension_counts = Counter(_extension_label(info.path) for info in files)

    return ScanResult(
        root=root,
        files=files,
        tree_entries=tree_entries,
        extension_counts=extension_counts,
        important_files=important_files,
        comment_markers=comment_markers,
        technology_signals=_technology_signals(files),
        test_directories=test_directories,
        warnings=warnings,
    )
