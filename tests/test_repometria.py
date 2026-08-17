from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import io
from pathlib import Path
import os
import tempfile
import unittest

from repometria.cli import main
from repometria.gui import output_is_inside_repository
from repometria.report import render_report
from repometria.scanner import scan_repository


class RepoMetriaTests(unittest.TestCase):
    def make_repository(self, parent: Path) -> Path:
        repository = parent / "sample-project"
        (repository / "src").mkdir(parents=True)
        (repository / "tests").mkdir()
        (repository / "node_modules" / "dependency").mkdir(parents=True)
        (repository / ".github" / "workflows").mkdir(parents=True)
        (repository / "README.md").write_text("# Sample\n", encoding="utf-8")
        (repository / "pyproject.toml").write_text(
            "[project]\nname = 'sample'\n", encoding="utf-8"
        )
        (repository / "src" / "app.py").write_text(
            "# TODO: add the entry point\nprint('FIXME is ordinary text')\n",
            encoding="utf-8",
        )
        (repository / "tests" / "test_app.py").write_text(
            "# FIXME: replace placeholder\n", encoding="utf-8"
        )
        (repository / ".github" / "workflows" / "test.yml").write_text(
            "name: test\n", encoding="utf-8"
        )
        (repository / "node_modules" / "dependency" / "ignored.js").write_text(
            "// HACK: ignored vendor file\n", encoding="utf-8"
        )
        return repository

    def test_scan_collects_required_evidence_and_ignores_vendor_directories(self) -> None:
        with tempfile.TemporaryDirectory() as temp_directory:
            repository = self.make_repository(Path(temp_directory))
            result = scan_repository(repository)

        paths = {info.path.as_posix() for info in result.files}
        self.assertEqual(len(result.files), 5)
        self.assertNotIn("node_modules/dependency/ignored.js", paths)
        self.assertEqual(result.extension_counts[".py"], 2)
        self.assertIn(Path("README.md"), result.important_files)
        self.assertIn(Path("tests"), result.test_directories)
        self.assertEqual(
            [(path.as_posix(), line, marker) for path, line, marker, _ in result.comment_markers],
            [("src/app.py", 1, "TODO"), ("tests/test_app.py", 1, "FIXME")],
        )
        self.assertIn("Python", result.technology_signals)
        self.assertIn("GitHub Actions", result.technology_signals)

    def test_report_contains_all_required_sections(self) -> None:
        with tempfile.TemporaryDirectory() as temp_directory:
            repository = self.make_repository(Path(temp_directory))
            report = render_report(scan_repository(repository))

        expected_sections = [
            "## Repository",
            "## Directory and File Tree",
            "## File Count",
            "## Files by Extension or Type",
            "## Important Project Files",
            "## TODO, FIXME, and HACK Occurrences",
            "## Largest Files",
            "## Language and Technology Signals",
            "## Deterministic Summary",
        ]
        for section in expected_sections:
            self.assertIn(section, report)
        self.assertIn("`src/app.py:1`", report)
        self.assertIn("**Total files:** 5", report)

    def test_cli_writes_report_outside_scanned_repository_without_modifying_it(self) -> None:
        with tempfile.TemporaryDirectory() as temp_directory:
            temp_path = Path(temp_directory)
            repository = self.make_repository(temp_path)
            output_directory = temp_path / "output"
            output_directory.mkdir()
            before = sorted(path.relative_to(repository) for path in repository.rglob("*"))
            original_cwd = Path.cwd()
            stdout = io.StringIO()
            try:
                os.chdir(output_directory)
                with redirect_stdout(stdout):
                    exit_code = main(["scan", str(repository)])
            finally:
                os.chdir(original_cwd)

            after = sorted(path.relative_to(repository) for path in repository.rglob("*"))
            report_path = output_directory / "REPOMETRIA_REPORT.md"
            self.assertEqual(exit_code, 0)
            self.assertTrue(report_path.is_file())
            self.assertEqual(before, after)
            self.assertIn(str(report_path), stdout.getvalue())

    def test_cli_rejects_invalid_path(self) -> None:
        stderr = io.StringIO()
        with redirect_stderr(stderr):
            exit_code = main(["scan", "/definitely/not/a/repository"])
        self.assertEqual(exit_code, 2)
        self.assertIn("invalid repository path", stderr.getvalue())

    def test_cli_refuses_output_inside_scanned_repository(self) -> None:
        with tempfile.TemporaryDirectory() as temp_directory:
            repository = self.make_repository(Path(temp_directory))
            original_cwd = Path.cwd()
            stderr = io.StringIO()
            try:
                os.chdir(repository)
                with redirect_stderr(stderr):
                    exit_code = main(["scan", str(repository)])
            finally:
                os.chdir(original_cwd)

        self.assertEqual(exit_code, 2)
        self.assertIn("refusing to write", stderr.getvalue())

    def test_gui_export_boundary_preserves_scanned_repository(self) -> None:
        repository = Path("/tmp/example-repository")
        self.assertTrue(
            output_is_inside_repository(repository / "REPOMETRIA_REPORT.md", repository)
        )
        self.assertFalse(
            output_is_inside_repository(Path("/tmp/REPOMETRIA_REPORT.md"), repository)
        )


if __name__ == "__main__":
    unittest.main()
