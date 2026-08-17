# RepoMetria

RepoMetria is a small, local-only repository inspector with a minimal graphical interface and CLI. It scans one local repository, presents the existing report information, and exports a deterministic Markdown overview. It is read-only with respect to the repository being scanned and uses no network, database, cloud service, or external AI API.

**Status:** v0.2 is complete. RepoMetria is intentionally bounded rather than an expanding repository-management platform.

## Requirements

- Python 3.10 or newer

## Install

From this project directory:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
```

## Graphical interface

Launch RepoMetria:

```bash
repometria
```

Choose a local repository, select **Scan**, review its structure and complete report, then select **Export Markdown**. Exports must be saved outside the scanned repository.

## Command-line interface

Run RepoMetria from a directory outside the repository you want to inspect:

```bash
mkdir -p /tmp/repometria-output
cd /tmp/repometria-output
repometria scan /path/to/repo
```

The command creates `REPOMETRIA_REPORT.md` in the current directory. RepoMetria refuses to place the report inside the scanned repository, preserving the read-only boundary.

The report includes:

- repository name and scanned path;
- a directory/file tree limited to four levels;
- total and per-extension file counts;
- recognized project, configuration, workflow, and test files;
- TODO, FIXME, and HACK occurrences with locations;
- the ten largest files;
- language and technology signals supported by files that exist;
- a short deterministic structural summary;
- any non-fatal permission or read warnings encountered during the scan.

Generated and vendor directories such as `.git`, `node_modules`, `dist`, `build`, `vendor`, `__pycache__`, and common virtual-environment/cache directories are excluded. Symbolic links are not followed.

## Architecture

```text
scanner + report model
        ├── CLI
        └── Tkinter GUI
```

The CLI and graphical interface use the same scanner and Markdown renderer. The GUI is a thin local shell; it does not duplicate or alter scanner behaviour.

## Deliberate boundaries

- The inspected repository is never modified.
- Reports must be exported outside the inspected repository.
- Symbolic links are not followed.
- Generated and vendor directories are excluded.
- Technology signals are inferred only from files that exist.
- There is no account, network service, repository history, AI analysis, or background monitoring.

## Development approach

Wei Xian defined the product scope, read-only safety boundary, acceptance criteria, and stopping condition. AI-assisted development supported implementation and iteration. Behaviour was reviewed against real repositories, focused tests, and an explicit no-modification acceptance check.

## Test

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```
