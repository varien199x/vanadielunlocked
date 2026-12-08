"""Thread-safe dark-themed Tkinter GUI for Vanadiel Unlocked v2.

All background work runs on daemon threads and posts typed events onto a
`queue.Queue`. The Tk main thread drains that queue via `root.after(50, ...)` —
no widget or messagebox is ever touched from a worker thread.
"""

from __future__ import annotations

import json
import queue
import sys
import threading
import tkinter as tk
from dataclasses import replace
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Any, Callable

from vanadiel.config import (
    DEFAULT_INSTALL_PATH,
    MOB_DIFFICULTY,
    PRESETS,
    STARTING_GIL,
    XP_RATES,
    InstallConfig,
    SoloBoostConfig,
    get_preset,
)
from vanadiel.landsandboat import InstallReport, StepStatus, install_kit
from vanadiel.pqc_manifest import DEFAULT_MANIFEST_FILENAME, verify_manifest
from vanadiel.preflight import CheckStatus, PreflightReport, run_preflight
from vanadiel.registry import apply_registry_plan, build_registry_plan, elevate_as_admin, is_admin

# Restrained dark instrument palette (slate surfaces + Vana'diel warm brass accent)
PALETTE = {
    "bg": "#111418",
    "surface": "#191E24",
    "surface_alt": "#212830",
    "border": "#2D3642",
    "fg": "#E6ECF2",
    "muted": "#92A0AE",
    "accent": "#C8A96B",
    "accent_active": "#D7BB82",
    "pass": "#3FB978",
    "warn": "#E0A44B",
    "fail": "#E05D5D",
    "skip": "#7C8A99",
}


class VanadielApp:
    """Unified thread-safe Installer, Troubleshooter, and Manifest Verifier UI."""

    def __init__(self, initial_tab: str = "installer") -> None:
        self.root = tk.Tk()
        self.root.title("Vanadiel Unlocked v2 — Solo FFXI / LandSandBoat Kit")
        self.root.geometry("920x740")
        self.root.minsize(820, 640)
        self.root.configure(bg=PALETTE["bg"])

        self._events: queue.Queue[tuple[str, Any]] = queue.Queue()
        self._busy = False
        self._last_report: PreflightReport | None = None

        self._load_icon()
        self._configure_styles()

        # Shared state variables
        self.target_var = tk.StringVar(value=str(DEFAULT_INSTALL_PATH))
        self.preset_var = tk.StringVar(value="solo-relaxed")
        self.xp_var = tk.StringVar(value="4x (Fast)")
        self.mob_var = tk.StringVar(value="Trivial (4x weaker)")
        self.gil_var = tk.StringVar(value="100,000 (Comfortable)")
        self.solo_boost_var = tk.BooleanVar(value=True)
        self.clone_lsb_var = tk.BooleanVar(value=False)
        self.apply_reg_var = tk.BooleanVar(value=is_admin())
        self.dry_run_var = tk.BooleanVar(value=False)
        self.progress_var = tk.DoubleVar(value=0.0)
        self.status_var = tk.StringVar(value="Ready.")
        self.manifest_path_var = tk.StringVar(
            value=str(DEFAULT_INSTALL_PATH / DEFAULT_MANIFEST_FILENAME)
        )

        self._build_layout()
        self._select_initial_tab(initial_tab)
        self.root.after(50, self._drain_events)

    def _load_icon(self) -> None:
        candidates = [
            Path(__file__).resolve().parent.parent / "installer" / "ffxi_icon.ico",
            Path(getattr(sys, "_MEIPASS", "")) / "ffxi_icon.ico",
        ]
        for icon in candidates:
            if icon.is_file():
                try:
                    self.root.iconbitmap(str(icon))
                    return
                except tk.TclError:
                    return

    def _configure_styles(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        style.configure(".", background=PALETTE["bg"], foreground=PALETTE["fg"], font=("Segoe UI", 10))
        style.configure("TFrame", background=PALETTE["bg"])
        style.configure("Card.TFrame", background=PALETTE["surface"], relief="flat")
        style.configure("TLabel", background=PALETTE["bg"], foreground=PALETTE["fg"])
        style.configure("Card.TLabel", background=PALETTE["surface"], foreground=PALETTE["fg"])
        style.configure("Muted.TLabel", background=PALETTE["bg"], foreground=PALETTE["muted"], font=("Segoe UI", 9))
        style.configure("CardMuted.TLabel", background=PALETTE["surface"], foreground=PALETTE["muted"], font=("Segoe UI", 9))
        style.configure("Title.TLabel", background=PALETTE["bg"], foreground=PALETTE["fg"], font=("Segoe UI", 16, "bold"))
        style.configure("Section.TLabel", background=PALETTE["surface"], foreground=PALETTE["accent"], font=("Segoe UI", 10, "bold"))

        style.configure(
            "TNotebook",
            background=PALETTE["bg"],
            borderwidth=0,
            tabmargins=(0, 0, 0, 0),
        )
        style.configure(
            "TNotebook.Tab",
            background=PALETTE["surface"],
            foreground=PALETTE["muted"],
            padding=(16, 8),
            borderwidth=0,
            font=("Segoe UI", 10),
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", PALETTE["surface_alt"])],
            foreground=[("selected", PALETTE["accent"])],
        )

        style.configure(
            "TButton",
            background=PALETTE["surface_alt"],
            foreground=PALETTE["fg"],
            bordercolor=PALETTE["border"],
            padding=(12, 6),
        )
        style.map(
            "TButton",
            background=[("active", PALETTE["border"]), ("disabled", PALETTE["surface"])],
            foreground=[("disabled", PALETTE["skip"])],
        )
        style.configure(
            "Accent.TButton",
            background=PALETTE["accent"],
            foreground="#111418",
            font=("Segoe UI", 10, "bold"),
            padding=(16, 7),
        )
        style.map(
            "Accent.TButton",
            background=[("active", PALETTE["accent_active"]), ("disabled", PALETTE["surface_alt"])],
            foreground=[("disabled", PALETTE["skip"])],
        )

        style.configure(
            "TEntry",
            fieldbackground=PALETTE["surface_alt"],
            foreground=PALETTE["fg"],
            insertcolor=PALETTE["fg"],
            bordercolor=PALETTE["border"],
        )
        style.configure(
            "TCombobox",
            fieldbackground=PALETTE["surface_alt"],
            background=PALETTE["surface_alt"],
            foreground=PALETTE["fg"],
            arrowcolor=PALETTE["accent"],
        )
        style.map("TCombobox", fieldbackground=[("readonly", PALETTE["surface_alt"])])
        style.configure(
            "Card.TCheckbutton",
            background=PALETTE["surface"],
            foreground=PALETTE["fg"],
        )
        style.map("Card.TCheckbutton", background=[("active", PALETTE["surface"])])
        style.configure(
            "Horizontal.TProgressbar",
            troughcolor=PALETTE["surface_alt"],
            background=PALETTE["accent"],
            borderwidth=0,
            thickness=6,
        )

    def _build_layout(self) -> None:
        container = ttk.Frame(self.root, padding=18)
        container.pack(fill=tk.BOTH, expand=True)

        # Header bar
        header = ttk.Frame(container)
        header.pack(fill=tk.X, pady=(0, 12))

        title_col = ttk.Frame(header)
        title_col.pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Label(title_col, text="VANADIEL UNLOCKED v2", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            title_col,
            text="Offline Solo FFXI LandSandBoat Kit  |  CNSA 2.0 ML-DSA-87 + SHA-384 Integrity",
            style="Muted.TLabel",
        ).pack(anchor="w", pady=(2, 0))

        admin_state = "ADMIN" if is_admin() else "STANDARD USER"
        admin_color = PALETTE["pass"] if is_admin() else PALETTE["warn"]
        badge_frame = ttk.Frame(header)
        badge_frame.pack(side=tk.RIGHT)
        tk.Label(
            badge_frame,
            text=admin_state,
            bg=PALETTE["surface_alt"],
            fg=admin_color,
            font=("Consolas", 9, "bold"),
            padx=10,
            pady=4,
        ).pack(side=tk.RIGHT)
        if not is_admin() and sys.platform == "win32":
            ttk.Button(
                badge_frame,
                text="Restart as Admin",
                command=self._on_restart_admin,
            ).pack(side=tk.RIGHT, padx=(0, 8))

        # Target path bar shared across tabs
        path_card = ttk.Frame(container, style="Card.TFrame", padding=12)
        path_card.pack(fill=tk.X, pady=(0, 12))
        ttk.Label(path_card, text="Kit Root Path", style="CardMuted.TLabel").pack(anchor="w")
        path_row = ttk.Frame(path_card, style="Card.TFrame")
        path_row.pack(fill=tk.X, pady=(4, 0))
        ttk.Entry(path_row, textvariable=self.target_var).pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Button(path_row, text="Browse...", command=self._browse_target).pack(side=tk.LEFT, padx=(8, 0))

        # Tabs
        self.notebook = ttk.Notebook(container)
        self.notebook.pack(fill=tk.BOTH, expand=True)

        self.tab_setup = ttk.Frame(self.notebook, padding=(0, 12, 0, 0))
        self.tab_diag = ttk.Frame(self.notebook, padding=(0, 12, 0, 0))
        self.tab_manifest = ttk.Frame(self.notebook, padding=(0, 12, 0, 0))

        self.notebook.add(self.tab_setup, text="Setup & Presets")
        self.notebook.add(self.tab_diag, text="Diagnostics & Troubleshooter")
        self.notebook.add(self.tab_manifest, text="ML-DSA-87 Integrity")

        self._build_setup_tab()
        self._build_diag_tab()
        self._build_manifest_tab()

        # Footer progress & status
        footer = ttk.Frame(container)
        footer.pack(fill=tk.X, pady=(10, 0))
        ttk.Progressbar(
            footer,
            variable=self.progress_var,
            maximum=100,
            style="Horizontal.TProgressbar",
        ).pack(fill=tk.X)
        status_row = ttk.Frame(footer)
        status_row.pack(fill=tk.X, pady=(6, 0))
        ttk.Label(status_row, textvariable=self.status_var, style="Muted.TLabel").pack(side=tk.LEFT)
        ttk.Button(status_row, text="Close", command=self.root.destroy).pack(side=tk.RIGHT)

    def _build_setup_tab(self) -> None:
        cfg_card = ttk.Frame(self.tab_setup, style="Card.TFrame", padding=14)
        cfg_card.pack(fill=tk.X)

        ttk.Label(cfg_card, text="SOLO BALANCE PRESET & OVERRIDES", style="Section.TLabel").pack(anchor="w", pady=(0, 8))

        grid = ttk.Frame(cfg_card, style="Card.TFrame")
        grid.pack(fill=tk.X)
        grid.columnconfigure(1, weight=1)
        grid.columnconfigure(3, weight=1)

        ttk.Label(grid, text="Preset:", style="Card.TLabel").grid(row=0, column=0, sticky="w", padx=(0, 8), pady=4)
        preset_box = ttk.Combobox(
            grid, textvariable=self.preset_var, values=list(PRESETS.keys()), state="readonly"
        )
        preset_box.grid(row=0, column=1, sticky="ew", padx=(0, 18), pady=4)
        preset_box.bind("<<ComboboxSelected>>", self._on_preset_selected)

        ttk.Label(grid, text="XP Rate:", style="Card.TLabel").grid(row=0, column=2, sticky="w", padx=(0, 8), pady=4)
        ttk.Combobox(
            grid, textvariable=self.xp_var, values=list(XP_RATES.keys()), state="readonly"
        ).grid(row=0, column=3, sticky="ew", pady=4)

        ttk.Label(grid, text="Mob Difficulty:", style="Card.TLabel").grid(row=1, column=0, sticky="w", padx=(0, 8), pady=4)
        ttk.Combobox(
            grid, textvariable=self.mob_var, values=list(MOB_DIFFICULTY.keys()), state="readonly"
        ).grid(row=1, column=1, sticky="ew", padx=(0, 18), pady=4)

        ttk.Label(grid, text="Starting Gil:", style="Card.TLabel").grid(row=1, column=2, sticky="w", padx=(0, 8), pady=4)
        ttk.Combobox(
            grid, textvariable=self.gil_var, values=list(STARTING_GIL.keys()), state="readonly"
        ).grid(row=1, column=3, sticky="ew", pady=4)

        toggles = ttk.Frame(cfg_card, style="Card.TFrame")
        toggles.pack(fill=tk.X, pady=(10, 0))
        ttk.Checkbutton(
            toggles,
            text="Enable SoloBoost LandSandBoat Lua module (modules/custom/lua/solo_boost.lua)",
            variable=self.solo_boost_var,
            style="Card.TCheckbutton",
        ).pack(anchor="w", pady=2)
        ttk.Checkbutton(
            toggles,
            text="Clone LandSandBoat repository via git if missing",
            variable=self.clone_lsb_var,
            style="Card.TCheckbutton",
        ).pack(anchor="w", pady=2)
        ttk.Checkbutton(
            toggles,
            text="Apply Windows HKLM COM / ThreadingModel=Apartment registry keys (requires Admin)",
            variable=self.apply_reg_var,
            style="Card.TCheckbutton",
        ).pack(anchor="w", pady=2)
        ttk.Checkbutton(
            toggles,
            text="Dry-run mode (preview all steps without modifying disk or registry)",
            variable=self.dry_run_var,
            style="Card.TCheckbutton",
        ).pack(anchor="w", pady=2)

        actions = ttk.Frame(self.tab_setup)
        actions.pack(fill=tk.X, pady=(10, 8))
        self.install_btn = ttk.Button(
            actions,
            text="Generate & Sign Kit",
            style="Accent.TButton",
            command=self._on_install,
        )
        self.install_btn.pack(side=tk.LEFT)
        self.preflight_btn = ttk.Button(
            actions,
            text="Run Preflight Checks",
            command=self._on_run_diagnostics,
        )
        self.preflight_btn.pack(side=tk.LEFT, padx=(10, 0))

        self.setup_log = self._make_log_box(self.tab_setup)
        self._append_log(
            self.setup_log,
            "Ready. Choose a preset and click 'Generate & Sign Kit' to write upstream-safe Lua "
            "overrides, the solo_boost.lua module, launchers, and an ML-DSA-87 manifest.",
            "muted",
        )

    def _build_diag_tab(self) -> None:
        bar = ttk.Frame(self.tab_diag)
        bar.pack(fill=tk.X, pady=(0, 8))

        self.diag_run_btn = ttk.Button(
            bar,
            text="Run Diagnostics",
            style="Accent.TButton",
            command=self._on_run_diagnostics,
        )
        self.diag_run_btn.pack(side=tk.LEFT)

        self.fix_reg_btn = ttk.Button(
            bar,
            text="Apply FFXI Registry Fixes",
            command=self._on_apply_registry_fix,
        )
        self.fix_reg_btn.pack(side=tk.LEFT, padx=(10, 0))

        self.export_diag_btn = ttk.Button(
            bar,
            text="Export JSON Report",
            command=self._on_export_diag,
        )
        self.export_diag_btn.pack(side=tk.RIGHT)

        self.diag_log = self._make_log_box(self.tab_diag)
        self._append_log(
            self.diag_log,
            "Click 'Run Diagnostics' to inspect OS, VC++ x86, DirectPlay, MariaDB, Git, "
            "FFXI DLLs, LandSandBoat binaries, COM ThreadingModel, TCP ports, and manifest integrity.",
            "muted",
        )

    def _build_manifest_tab(self) -> None:
        card = ttk.Frame(self.tab_manifest, style="Card.TFrame", padding=12)
        card.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(card, text="KIT MANIFEST PATH (ML-DSA-87 + SHA-384)", style="Section.TLabel").pack(anchor="w")
        row = ttk.Frame(card, style="Card.TFrame")
        row.pack(fill=tk.X, pady=(6, 0))
        ttk.Entry(row, textvariable=self.manifest_path_var).pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Button(row, text="Browse...", command=self._browse_manifest).pack(side=tk.LEFT, padx=(8, 0))
        self.verify_btn = ttk.Button(
            row,
            text="Verify Signature & Hashes",
            style="Accent.TButton",
            command=self._on_verify_manifest,
        )
        self.verify_btn.pack(side=tk.LEFT, padx=(8, 0))

        self.manifest_log = self._make_log_box(self.tab_manifest)
        self._append_log(
            self.manifest_log,
            "Verifies the FIPS 204 ML-DSA-87 signature and SHA-384 digest of every generated "
            "Lua config, SoloBoost module, DB bootstrap script, and launcher.",
            "muted",
        )

    def _make_log_box(self, parent: ttk.Frame) -> tk.Text:
        frame = ttk.Frame(parent, style="Card.TFrame", padding=2)
        frame.pack(fill=tk.BOTH, expand=True)

        text = tk.Text(
            frame,
            bg=PALETTE["surface"],
            fg=PALETTE["fg"],
            insertbackground=PALETTE["fg"],
            selectbackground=PALETTE["border"],
            relief="flat",
            wrap=tk.WORD,
            font=("Consolas", 10),
            padx=10,
            pady=8,
            state=tk.DISABLED,
        )
        scroll = ttk.Scrollbar(frame, orient=tk.VERTICAL, command=text.yview)
        text.configure(yscrollcommand=scroll.set)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        text.tag_configure("pass", foreground=PALETTE["pass"])
        text.tag_configure("warn", foreground=PALETTE["warn"])
        text.tag_configure("fail", foreground=PALETTE["fail"])
        text.tag_configure("skip", foreground=PALETTE["skip"])
        text.tag_configure("muted", foreground=PALETTE["muted"])
        text.tag_configure("accent", foreground=PALETTE["accent"], font=("Consolas", 10, "bold"))
        return text

    def _select_initial_tab(self, tab_name: str) -> None:
        mapping = {"installer": 0, "troubleshooter": 1, "manifest": 2}
        self.notebook.select(mapping.get(tab_name, 0))

    def _append_log(self, widget: tk.Text, message: str, tag: str | None = None) -> None:
        widget.configure(state=tk.NORMAL)
        if tag:
            widget.insert(tk.END, message + "\n", tag)
        else:
            widget.insert(tk.END, message + "\n")
        widget.see(tk.END)
        widget.configure(state=tk.DISABLED)

    def _clear_log(self, widget: tk.Text) -> None:
        widget.configure(state=tk.NORMAL)
        widget.delete("1.0", tk.END)
        widget.configure(state=tk.DISABLED)

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        state = tk.DISABLED if busy else tk.NORMAL
        for btn in (self.install_btn, self.preflight_btn, self.diag_run_btn, self.fix_reg_btn, self.verify_btn):
            btn.configure(state=state)

    def _run_in_worker(self, fn: Callable[[], None]) -> None:
        if self._busy:
            return
        self._set_busy(True)
        thread = threading.Thread(target=self._worker_wrapper, args=(fn,), daemon=True)
        thread.start()

    def _worker_wrapper(self, fn: Callable[[], None]) -> None:
        try:
            fn()
        except Exception as exc:  # noqa: BLE001 - surfaced safely to UI thread
            self._events.put(("error", str(exc)))
        finally:
            self._events.put(("done", None))

    def _drain_events(self) -> None:
        try:
            while True:
                kind, payload = self._events.get_nowait()
                self._handle_event(kind, payload)
        except queue.Empty:
            pass
        if self.root.winfo_exists():
            self.root.after(50, self._drain_events)

    def _handle_event(self, kind: str, payload: Any) -> None:
        if kind == "progress":
            pct, msg = payload
            self.progress_var.set(pct)
            self.status_var.set(msg)
        elif kind == "log":
            target_box, msg, tag = payload
            widget = {
                "setup": self.setup_log,
                "diag": self.diag_log,
                "manifest": self.manifest_log,
            }[target_box]
            self._append_log(widget, msg, tag)
        elif kind == "install_report":
            report: InstallReport = payload
            if report.manifest_path:
                self.manifest_path_var.set(report.manifest_path)
            self._render_install_report(report)
        elif kind == "diag_report":
            report_d: PreflightReport = payload
            self._last_report = report_d
            self._render_diag_report(report_d)
        elif kind == "manifest_result":
            self._render_manifest_result(payload)
        elif kind == "info":
            title, msg = payload
            messagebox.showinfo(title, msg, parent=self.root)
        elif kind == "error":
            self.status_var.set(f"Error: {payload}")
            messagebox.showerror("Operation Failed", str(payload), parent=self.root)
        elif kind == "done":
            self._set_busy(False)

    def _on_preset_selected(self, _event: Any = None) -> None:
        preset = get_preset(self.preset_var.get())
        for label, val in XP_RATES.items():
            if val == preset.exp_rate:
                self.xp_var.set(label)
        for label, vals in MOB_DIFFICULTY.items():
            if vals["hp"] == preset.mob_hp_multiplier:
                self.mob_var.set(label)
        for label, val in STARTING_GIL.items():
            if val == preset.start_gil:
                self.gil_var.set(label)
        self.solo_boost_var.set(preset.solo_boost.enabled)

    def _browse_target(self) -> None:
        chosen = filedialog.askdirectory(initialdir=self.target_var.get(), parent=self.root)
        if chosen:
            self.target_var.set(chosen)
            self.manifest_path_var.set(str(Path(chosen) / DEFAULT_MANIFEST_FILENAME))

    def _browse_manifest(self) -> None:
        chosen = filedialog.askopenfilename(
            title="Select kit-manifest.pqc.json",
            filetypes=[("PQC Manifest", "*.json"), ("All files", "*.*")],
            parent=self.root,
        )
        if chosen:
            self.manifest_path_var.set(chosen)

    def _on_restart_admin(self) -> None:
        if elevate_as_admin():
            self.root.destroy()
        else:
            messagebox.showerror("Elevation Failed", "Could not relaunch with Administrator privileges.", parent=self.root)

    def _build_config_from_ui(self) -> InstallConfig:
        base_preset = get_preset(self.preset_var.get())
        mob = MOB_DIFFICULTY[self.mob_var.get()]
        boost = replace(base_preset.solo_boost, enabled=self.solo_boost_var.get())
        custom_preset = replace(
            base_preset,
            exp_rate=XP_RATES[self.xp_var.get()],
            mob_hp_multiplier=mob["hp"],
            mob_stat_multiplier=mob["stat"],
            start_gil=STARTING_GIL[self.gil_var.get()],
            solo_boost=boost,
        )
        return InstallConfig(
            install_path=Path(self.target_var.get().strip() or str(DEFAULT_INSTALL_PATH)),
            preset=custom_preset,
            clone_landsandboat=self.clone_lsb_var.get(),
        )

    def _on_install(self) -> None:
        try:
            config = self._build_config_from_ui()
        except ValueError as exc:
            messagebox.showerror("Invalid Configuration", str(exc), parent=self.root)
            return

        dry_run = self.dry_run_var.get()
        apply_reg = self.apply_reg_var.get()
        self._clear_log(self.setup_log)
        self._append_log(self.setup_log, f"Starting kit setup -> {config.install_path} (preset: {config.preset.name})", "accent")

        def work() -> None:
            report = install_kit(
                config,
                dry_run=dry_run,
                apply_registry=apply_reg,
                progress_cb=lambda pct, msg: self._events.put(("progress", (pct, msg))),
            )
            self._events.put(("install_report", report))

        self._run_in_worker(work)

    def _render_install_report(self, report: InstallReport) -> None:
        tag_map = {
            StepStatus.DONE: "pass",
            StepStatus.SKIPPED: "skip",
            StepStatus.ACTION_REQUIRED: "warn",
            StepStatus.FAILED: "fail",
        }
        for step in report.steps:
            self._append_log(
                self.setup_log,
                f"[{step.status.value:<15}] {step.step}: {step.message}",
                tag_map[step.status],
            )
        self._append_log(self.setup_log, "-" * 72, "muted")
        overall_tag = "pass" if report.overall_status == "READY" else "warn" if report.overall_status != "FAILED" else "fail"
        self._append_log(self.setup_log, f"Overall status: {report.overall_status}", overall_tag)
        if report.public_key_sha384:
            self._append_log(
                self.setup_log,
                f"ML-DSA-87 manifest: {report.manifest_path} (pubkey SHA-384 {report.public_key_sha384[:24]}...)",
                "accent",
            )
        self.status_var.set(f"Setup finished: {report.overall_status}")

    def _on_run_diagnostics(self) -> None:
        target = Path(self.target_var.get().strip() or str(DEFAULT_INSTALL_PATH))
        self.notebook.select(1)
        self._clear_log(self.diag_log)
        self._append_log(self.diag_log, f"Running preflight & troubleshooter diagnostics for {target}...", "accent")

        def work() -> None:
            self._events.put(("progress", (25, "Inspecting environment and registry...")))
            report = run_preflight(target)
            self._events.put(("progress", (100, "Diagnostics complete.")))
            self._events.put(("diag_report", report))

        self._run_in_worker(work)

    def _render_diag_report(self, report: PreflightReport) -> None:
        tag_map = {
            CheckStatus.PASS: "pass",
            CheckStatus.WARN: "warn",
            CheckStatus.FAIL: "fail",
            CheckStatus.SKIP: "skip",
        }
        for chk in report.checks:
            self._append_log(self.diag_log, f"[{chk.status.value:<4}] {chk.name}: {chk.summary}", tag_map[chk.status])
            if chk.remediation and chk.status in (CheckStatus.WARN, CheckStatus.FAIL):
                self._append_log(self.diag_log, f"       Fix: {chk.remediation}", "muted")
        counts = report.summary_counts()
        self._append_log(self.diag_log, "-" * 72, "muted")
        self._append_log(
            self.diag_log,
            f"Summary: {counts['PASS']} pass | {counts['WARN']} warn | {counts['FAIL']} fail | {counts['SKIP']} skip",
            "accent",
        )

    def _on_apply_registry_fix(self) -> None:
        target = Path(self.target_var.get().strip() or str(DEFAULT_INSTALL_PATH))
        if not is_admin():
            messagebox.showwarning(
                "Administrator Required",
                "Applying HKLM COM / ThreadingModel=Apartment keys requires Administrator privileges.",
                parent=self.root,
            )
            return
        if not messagebox.askyesno(
            "Confirm Registry Update",
            f"Write FFXI COM CLSIDs, ThreadingModel='Apartment', and PlayOnline InstallFolder keys for:\n{target}?",
            parent=self.root,
        ):
            return

        def work() -> None:
            self._events.put(("progress", (40, "Writing FFXI COM registry keys...")))
            ops = build_registry_plan(target / "FINAL FANTASY XI", target / "SquareEnix" / "PlayOnlineViewer")
            results = apply_registry_plan(ops, dry_run=False)
            ok = sum(1 for r in results if r.applied)
            for res in results:
                tag = "pass" if res.applied else "fail"
                detail = res.error or res.operation.value_data
                self._events.put(("log", ("diag", f"[{'OK' if res.applied else 'FAIL'}] {res.operation.description}: {detail}", tag)))
            self._events.put(("progress", (100, f"Registry update complete ({ok}/{len(results)} applied).")))

        self._run_in_worker(work)

    def _on_export_diag(self) -> None:
        if self._last_report is None:
            messagebox.showinfo("No Report", "Run Diagnostics before exporting.", parent=self.root)
            return
        filename = filedialog.asksaveasfilename(
            defaultextension=".json",
            initialfile="vanadiel_diagnostics.json",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")],
            parent=self.root,
        )
        if filename:
            Path(filename).write_text(self._last_report.to_json() + "\n", encoding="utf-8")
            self.status_var.set(f"Exported diagnostics to {filename}")

    def _on_verify_manifest(self) -> None:
        manifest_path = Path(self.manifest_path_var.get().strip())
        self._clear_log(self.manifest_log)
        self._append_log(self.manifest_log, f"Verifying ML-DSA-87 manifest: {manifest_path}", "accent")

        def work() -> None:
            self._events.put(("progress", (50, "Verifying ML-DSA-87 signature and SHA-384 digests...")))
            res = verify_manifest(manifest_path)
            self._events.put(("progress", (100, "Manifest verification finished.")))
            self._events.put(("manifest_result", res))

        self._run_in_worker(work)

    def _render_manifest_result(self, res: Any) -> None:
        verdict_tag = "pass" if res.valid else "fail"
        self._append_log(self.manifest_log, f"VERDICT: {'VALID' if res.valid else 'INVALID'}", verdict_tag)
        self._append_log(
            self.manifest_log,
            f"Signature ({res.algorithm or 'unknown'}): {'VALID' if res.signature_valid else 'INVALID'}",
            "pass" if res.signature_valid else "fail",
        )
        if res.public_key_fingerprint:
            self._append_log(self.manifest_log, f"Public key SHA-384: {res.public_key_fingerprint}", "muted")
        for rel in res.checked_files:
            self._append_log(self.manifest_log, f"[OK] {rel}", "pass")
        for rel in res.missing_files:
            self._append_log(self.manifest_log, f"[MISSING] {rel}", "fail")
        for rel in res.tampered_files:
            self._append_log(self.manifest_log, f"[TAMPERED] {rel}", "fail")
        for err in res.errors:
            self._append_log(self.manifest_log, f"ERROR: {err}", "fail")

    def run(self) -> None:
        self.root.mainloop()


def launch_gui(initial_tab: str = "installer") -> int:
    """Launch the Vanadiel Unlocked v2 desktop GUI."""
    app = VanadielApp(initial_tab=initial_tab)
    app.run()
    return 0
