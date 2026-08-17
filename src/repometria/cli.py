"""Command-line interface for RepoMetria."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

from .report import write_report
from .scanner import scan_repository


REPORT_NAME = "REPOMETRIA_REPORT.md"
TREE_DEPTH = 4


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="repometria",
        description="Inspect a local repository in the CLI or graphical interface.",
    )
    subparsers = parser.add_subparsers(dest="command")
    scan_parser = subparsers.add_parser("scan", help="scan a repository or folder")
    scan_parser.add_argument("repository_path", help="path to the repository or folder")
    subparsers.add_parser("gui", help="open the graphical interface")
    return parser


def _is_within(path: Path, directory: Path) -> bool:
    try:
        path.relative_to(directory)
        return True
    except ValueError:
        return False


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.command in {None, "gui"}:
        from .gui import launch_gui

        return launch_gui()

    try:
        root = Path(args.repository_path).expanduser().resolve(strict=True)
    except (OSError, RuntimeError) as error:
        print(f"repometria: invalid repository path: {error}", file=sys.stderr)
        return 2

    if not root.is_dir():
        print(f"repometria: path is not a directory: {root}", file=sys.stderr)
        return 2

    output_path = (Path.cwd() / REPORT_NAME).resolve()
    if _is_within(output_path, root):
        print(
            "repometria: refusing to write the report inside the repository being scanned; "
            "run the command from a directory outside the target repository",
            file=sys.stderr,
        )
        return 2

    result = scan_repository(root, tree_depth=TREE_DEPTH)
    try:
        write_report(result, output_path, tree_depth=TREE_DEPTH)
    except OSError as error:
        print(f"repometria: could not write {output_path}: {error}", file=sys.stderr)
        return 1

    print(f"RepoMetria report written to {output_path}")
    if result.warnings:
        print(
            f"Scan completed with {len(result.warnings)} warning(s); see the report for details.",
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
