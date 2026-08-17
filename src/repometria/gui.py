"""Minimal Tkinter interface for the existing RepoMetria core."""

from __future__ import annotations

from pathlib import Path
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, ttk

from .report import render_report, write_report
from .scanner import ScanResult, scan_repository


REPORT_NAME = "REPOMETRIA_REPORT.md"
TREE_DEPTH = 4


def output_is_inside_repository(output_path: Path, repository: Path) -> bool:
    """Return whether an export would violate the read-only repository boundary."""
    try:
        output_path.resolve().relative_to(repository.resolve())
        return True
    except ValueError:
        return False


class RepoMetriaApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.result: ScanResult | None = None
        self.repository_path = tk.StringVar()
        self.status = tk.StringVar(value="Choose a repository to begin.")
        self.metric_values = {
            "Files": tk.StringVar(value="—"),
            "File types": tk.StringVar(value="—"),
            "Markers": tk.StringVar(value="—"),
            "Signals": tk.StringVar(value="—"),
        }

        root.title("RepoMetria")
        root.geometry("960x680")
        root.minsize(720, 500)
        self._build_interface()

    def _build_interface(self) -> None:
        container = ttk.Frame(self.root, padding=16)
        container.pack(fill="both", expand=True)

        ttk.Label(container, text="RepoMetria", font=("TkDefaultFont", 20, "bold")).pack(
            anchor="w"
        )
        ttk.Label(
            container,
            text="Local, read-only repository structure report",
        ).pack(anchor="w", pady=(0, 14))

        chooser = ttk.Frame(container)
        chooser.pack(fill="x")
        ttk.Entry(chooser, textvariable=self.repository_path, state="readonly").pack(
            side="left", fill="x", expand=True
        )
        ttk.Button(chooser, text="Choose Repository…", command=self.choose_repository).pack(
            side="left", padx=(8, 0)
        )
        self.scan_button = ttk.Button(chooser, text="Scan", command=self.run_scan)
        self.scan_button.pack(side="left", padx=(8, 0))
        self.export_button = ttk.Button(
            chooser, text="Export Markdown…", command=self.export_report, state="disabled"
        )
        self.export_button.pack(side="left", padx=(8, 0))

        metrics = ttk.Frame(container)
        metrics.pack(fill="x", pady=14)
        for column, (label, value) in enumerate(self.metric_values.items()):
            card = ttk.LabelFrame(metrics, text=label, padding=(12, 8))
            card.grid(row=0, column=column, padx=(0, 8), sticky="ew")
            metrics.columnconfigure(column, weight=1)
            ttk.Label(card, textvariable=value, font=("TkDefaultFont", 16, "bold")).pack()

        notebook = ttk.Notebook(container)
        notebook.pack(fill="both", expand=True)

        structure_tab = ttk.Frame(notebook, padding=8)
        report_tab = ttk.Frame(notebook, padding=8)
        notebook.add(structure_tab, text="Structure")
        notebook.add(report_tab, text="Full Report")

        self.tree = ttk.Treeview(structure_tab, show="tree")
        tree_scroll = ttk.Scrollbar(structure_tab, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=tree_scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        tree_scroll.pack(side="right", fill="y")

        self.report_view = scrolledtext.ScrolledText(
            report_tab, wrap="word", font=("TkFixedFont", 11), state="disabled"
        )
        self.report_view.pack(fill="both", expand=True)

        ttk.Label(container, textvariable=self.status).pack(anchor="w", pady=(10, 0))

    def choose_repository(self) -> None:
        selected = filedialog.askdirectory(title="Choose a repository or folder")
        if selected:
            self.repository_path.set(selected)
            self.status.set("Ready to scan.")

    def run_scan(self) -> None:
        selected = self.repository_path.get()
        if not selected:
            messagebox.showerror("RepoMetria", "Choose a repository first.")
            return

        try:
            repository = Path(selected).expanduser().resolve(strict=True)
            if not repository.is_dir():
                raise NotADirectoryError(f"Not a directory: {repository}")
            self.scan_button.configure(state="disabled")
            self.status.set("Scanning…")
            self.root.update_idletasks()
            result = scan_repository(repository, tree_depth=TREE_DEPTH)
        except (OSError, RuntimeError) as error:
            messagebox.showerror("Scan failed", str(error))
            self.status.set("Scan failed.")
            return
        finally:
            self.scan_button.configure(state="normal")

        self.result = result
        self._show_result(result)
        self.export_button.configure(state="normal")
        warning_text = (
            f" Scan completed with {len(result.warnings)} warning(s)."
            if result.warnings
            else " Scan completed successfully."
        )
        self.status.set(f"{result.root.name}:{warning_text}")

    def _show_result(self, result: ScanResult) -> None:
        self.metric_values["Files"].set(str(len(result.files)))
        self.metric_values["File types"].set(str(len(result.extension_counts)))
        self.metric_values["Markers"].set(str(len(result.comment_markers)))
        self.metric_values["Signals"].set(str(len(result.technology_signals)))

        self.tree.delete(*self.tree.get_children())
        root_id = self.tree.insert("", "end", text=f"{result.root.name}/", open=True)
        directory_ids: dict[Path, str] = {Path(): root_id}
        for relative_path, is_directory in result.tree_entries:
            parent_id = directory_ids.get(relative_path.parent, root_id)
            label = f"{relative_path.name}/" if is_directory else relative_path.name
            item_id = self.tree.insert(parent_id, "end", text=label, open=True)
            if is_directory:
                directory_ids[relative_path] = item_id

        report = render_report(result, tree_depth=TREE_DEPTH)
        self.report_view.configure(state="normal")
        self.report_view.delete("1.0", "end")
        self.report_view.insert("1.0", report)
        self.report_view.configure(state="disabled")

    def export_report(self) -> None:
        if self.result is None:
            return

        selected = filedialog.asksaveasfilename(
            title="Export RepoMetria report",
            initialfile=REPORT_NAME,
            defaultextension=".md",
            filetypes=(("Markdown", "*.md"), ("All files", "*.*")),
        )
        if not selected:
            return

        output_path = Path(selected).expanduser()
        if output_is_inside_repository(output_path, self.result.root):
            messagebox.showerror(
                "Export blocked",
                "Choose a location outside the scanned repository to preserve its read-only boundary.",
            )
            return

        try:
            write_report(self.result, output_path, tree_depth=TREE_DEPTH)
        except OSError as error:
            messagebox.showerror("Export failed", str(error))
            return

        self.status.set(f"Exported Markdown to {output_path}")


def launch_gui() -> int:
    try:
        root = tk.Tk()
    except tk.TclError as error:
        print(f"repometria: could not open the graphical interface: {error}", file=sys.stderr)
        return 1
    RepoMetriaApp(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(launch_gui())
