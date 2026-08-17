"""Markdown report rendering for RepoMetria."""

from __future__ import annotations

from pathlib import Path

from .scanner import ScanResult


def _format_size(size: int) -> str:
    value = float(size)
    for unit in ("B", "KiB", "MiB", "GiB"):
        if value < 1024 or unit == "GiB":
            return f"{int(value)} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{size} B"


def _tree(result: ScanResult) -> str:
    lines = [f"{result.root.name}/"]
    for path, is_directory in result.tree_entries:
        indentation = "    " * len(path.parts)
        suffix = "/" if is_directory else ""
        lines.append(f"{indentation}{path.name}{suffix}")
    return "\n".join(lines)


def _summary(result: ScanResult) -> str:
    type_count = len(result.extension_counts)
    if result.extension_counts:
        most_common_type, most_common_count = sorted(
            result.extension_counts.items(), key=lambda item: (-item[1], item[0])
        )[0]
        type_sentence = (
            f"The most common file type is `{most_common_type}` "
            f"with {most_common_count} file(s)."
        )
    else:
        type_sentence = "No files were found."

    if result.technology_signals:
        signal_sentence = "Detected signals: " + ", ".join(result.technology_signals) + "."
    else:
        signal_sentence = "No recognized language or technology signals were detected."

    tests_sentence = (
        f"{len(result.test_directories)} test directory/directories were found."
        if result.test_directories
        else "No conventional test directory was found."
    )
    return (
        f"This repository contains {len(result.files)} file(s) across "
        f"{type_count} file type(s). {type_sentence} {signal_sentence} "
        f"{tests_sentence}"
    )


def render_report(result: ScanResult, tree_depth: int = 4) -> str:
    """Return a deterministic Markdown report for a completed scan."""
    lines = [
        "# RepoMetria Report",
        "",
        "## Repository",
        "",
        f"- **Name:** {result.root.name}",
        f"- **Scanned path:** `{result.root}`",
        "",
        f"## Directory and File Tree (depth {tree_depth})",
        "",
        "```text",
        _tree(result),
        "```",
        "",
        "## File Count",
        "",
        f"**Total files:** {len(result.files)}",
        "",
        "## Files by Extension or Type",
        "",
        "| Type | Count |",
        "| --- | ---: |",
    ]
    for extension, count in sorted(
        result.extension_counts.items(), key=lambda item: (-item[1], item[0])
    ):
        lines.append(f"| `{extension}` | {count} |")
    if not result.extension_counts:
        lines.append("| _None_ | 0 |")

    lines.extend(["", "## Important Project Files", ""])
    if result.important_files:
        lines.extend(f"- `{path.as_posix()}`" for path in result.important_files)
    else:
        lines.append("No recognized important project files were found.")
    if result.test_directories:
        lines.extend(
            f"- `{path.as_posix()}/` (test directory)" for path in result.test_directories
        )

    lines.extend(["", "## TODO, FIXME, and HACK Occurrences", ""])
    if result.comment_markers:
        lines.extend(
            [
                "| Marker | Location | Line text |",
                "| --- | --- | --- |",
            ]
        )
        for path, line_number, marker, text in result.comment_markers:
            safe_text = text.replace("|", "\\|").replace("`", "\\`")
            lines.append(
                f"| {marker} | `{path.as_posix()}:{line_number}` | `{safe_text}` |"
            )
    else:
        lines.append("No TODO, FIXME, or HACK markers were found in readable text files.")

    lines.extend(
        [
            "",
            "## Largest Files",
            "",
            "| File | Size | Bytes |",
            "| --- | ---: | ---: |",
        ]
    )
    largest = sorted(result.files, key=lambda info: (-info.size, info.path.as_posix()))[:10]
    for info in largest:
        lines.append(
            f"| `{info.path.as_posix()}` | {_format_size(info.size)} | {info.size} |"
        )
    if not largest:
        lines.append("| _None_ | 0 B | 0 |")

    lines.extend(["", "## Language and Technology Signals", ""])
    if result.technology_signals:
        for label, evidence in result.technology_signals.items():
            formatted_evidence = ", ".join(f"`{item}`" for item in evidence)
            lines.append(f"- **{label}:** {formatted_evidence}")
    else:
        lines.append("No recognized signals were inferred from the files present.")

    lines.extend(["", "## Deterministic Summary", "", _summary(result)])

    if result.warnings:
        lines.extend(["", "## Scan Warnings", ""])
        lines.extend(f"- {warning}" for warning in result.warnings)

    lines.append("")
    return "\n".join(lines)


def write_report(result: ScanResult, output_path: Path, tree_depth: int = 4) -> None:
    output_path.write_text(render_report(result, tree_depth), encoding="utf-8")
