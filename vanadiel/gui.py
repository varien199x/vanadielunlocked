"""Thread-safe Tkinter GUI for Vanadiel Unlocked v2 — Chiral Library v2 Design System.

Applies the Chiral Library v2 architectural design tokens:
  - Obsidian ground (#080b10), smoked panels (#0d121a), recessed fields (#06090e)
  - Subtle hairline borders (#223042), elevated top highlight (#384c66)
  - Strict flat 0px square geometry with 3x3px corner registration nubs
  - Azure (#38bdf8 / #163f63), Mint (#22d3a6), Amber (#f5a623), Crimson (#ff4d5a)

All background work runs on daemon threads and posts typed events onto a
`queue.Queue`. The Tk main thread drains that queue via `root.after(50, ...)` —
no widget or messagebox is ever touched from a worker thread.
"""

from __future__ import annotations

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
    get_preset,
)
from vanadiel.landsandboat import InstallReport, StepStatus, install_kit
from vanadiel.pqc_manifest import DEFAULT_MANIFEST_FILENAME, verify_manifest
from vanadiel.preflight import CheckStatus, PreflightReport, run_preflight
from vanadiel.registry import apply_registry_plan, build_registry_plan, elevate_as_admin, is_admin

# Chiral Library v2 Architectural Design System Tokens
PALETTE: dict[str, str] = {
    "ground": "#080b10",
    "panel": "#0d121a",
    "field": "#06090e",
    "border": "#223042",
    "highlight": "#384c66",
    "ink_primary": "#eef4fb",
    "ink_secondary": "#dfe7f1",
    "ink_muted": "#9cb0c7",
    "ink_dim": "#8094ab",
    "azure": "#38bdf8",
    "azure_fill": "#163f63",
    "azure_hover": "#1d4f7c",
    "mint": "#22d3a6",
    "amber": "#f5a623",
    "crimson": "#ff4d5a",
}

FONT_DISPLAY = ("Segoe UI", 14, "bold")
FONT_LABEL = ("Segoe UI", 9)
FONT_LABEL_BOLD = ("Segoe UI", 9, "bold")
FONT_MONO = ("Consolas", 9)
FONT_MONO_BOLD = ("Consolas", 9, "bold")
FONT_MONO_SM = ("Consolas", 8)


class VanadielApp:
    """Unified thread-safe Installer, Troubleshooter, and Manifest Verifier UI."""

    def __init__(self, initial_tab: str = "installer") -> None:
        self.root = tk.Tk()
        self.root.title("VANADIEL UNLOCKED // v2.0 — Solo FFXI LandSandBoat Kit")
        self.root.geometry("960x760")
        self.root.minsize(840, 650)
        self.root.configure(bg=PALETTE["ground"])

        self._events: queue.Queue[tuple[str, Any]] = queue.Queue()
        self._busy = False
        self._last_report: PreflightReport | None = None
        self._active_tab = "installer"
        self._tab_frames: dict[str, tk.Frame] = {}
        self._tab_buttons: dict[str, tuple[tk.Button, tk.Frame]] = {}
        self._action_buttons: list[tk.Button] = []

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
        self.status_var = tk.StringVar(value="READY // IDLE")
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

        style.configure(
            "Chiral.TCombobox",
            fieldbackground=PALETTE["field"],
            background=PALETTE["panel"],
            foreground=PALETTE["ink_primary"],
            arrowcolor=PALETTE["azure"],
            bordercolor=PALETTE["border"],
            lightcolor=PALETTE["border"],
            darkcolor=PALETTE["border"],
            relief="flat",
            borderwidth=1,
            padding=(6, 4),
            font=FONT_MONO,
        )
        style.map(
            "Chiral.TCombobox",
            fieldbackground=[("readonly", PALETTE["field"])],
            foreground=[("readonly", PALETTE["ink_primary"])],
            bordercolor=[("focus", PALETTE["azure"]), ("hover", PALETTE["highlight"])],
        )

        # Style dropdown listbox colors for combobox popdowns
        self.root.option_add("*TCombobox*Listbox.background", PALETTE["field"])
        self.root.option_add("*TCombobox*Listbox.foreground", PALETTE["ink_primary"])
        self.root.option_add("*TCombobox*Listbox.selectBackground", PALETTE["azure_fill"])
        self.root.option_add("*TCombobox*Listbox.selectForeground", PALETTE["ink_primary"])
        self.root.option_add("*TCombobox*Listbox.font", FONT_MONO)

        style.configure(
            "Chiral.Horizontal.TProgressbar",
            troughcolor=PALETTE["field"],
            background=PALETTE["azure"],
            bordercolor=PALETTE["border"],
            lightcolor=PALETTE["azure"],
            darkcolor=PALETTE["azure"],
            relief="flat",
            borderwidth=1,
            thickness=5,
        )

        style.configure(
            "Chiral.Vertical.TScrollbar",
            background=PALETTE["panel"],
            troughcolor=PALETTE["field"],
            bordercolor=PALETTE["border"],
            arrowcolor=PALETTE["ink_dim"],
            relief="flat",
            borderwidth=0,
        )

    # ------------------------------------------------------------------
    # Architectural Primitives (flat 0px panels, hairlines, buttons)
    # ------------------------------------------------------------------

    def _make_panel(self, parent: tk.Widget, *, pad: int = 12) -> tuple[tk.Frame, tk.Frame]:
        """Create a smoked flat panel with 1px hairline border + top highlight edge."""
        outer = tk.Frame(
            parent,
            bg=PALETTE["panel"],
            bd=0,
            relief="flat",
            highlightthickness=1,
            highlightbackground=PALETTE["border"],
            highlightcolor=PALETTE["border"],
        )
        # 1px elevated top highlight rule
        tk.Frame(outer, bg=PALETTE["highlight"], height=1, bd=0).pack(fill=tk.X, side=tk.TOP)
        inner = tk.Frame(outer, bg=PALETTE["panel"], bd=0, padx=pad, pady=pad)
        inner.pack(fill=tk.BOTH, expand=True)
        return outer, inner

    def _make_entry(self, parent: tk.Widget, textvariable: tk.StringVar) -> tk.Entry:
        """Create a recessed flat 0px monospace entry."""
        return tk.Entry(
            parent,
            textvariable=textvariable,
            bg=PALETTE["field"],
            fg=PALETTE["ink_primary"],
            insertbackground=PALETTE["azure"],
            selectbackground=PALETTE["azure_fill"],
            selectforeground=PALETTE["ink_primary"],
            relief="flat",
            bd=0,
            highlightthickness=1,
            highlightbackground=PALETTE["border"],
            highlightcolor=PALETTE["azure"],
            font=FONT_MONO,
        )

    def _make_button(
        self,
        parent: tk.Widget,
        text: str,
        command: Callable[[], None],
        *,
        primary: bool = False,
        track_busy: bool = True,
    ) -> tk.Button:
        """Create a strict flat 0px square button with Chiral border framing."""
        bg = PALETTE["azure_fill"] if primary else PALETTE["panel"]
        hover_bg = PALETTE["azure_hover"] if primary else "#151e2b"
        fg = PALETTE["ink_primary"] if primary else PALETTE["ink_secondary"]
        border = PALETTE["azure"] if primary else PALETTE["border"]
        font = FONT_MONO_BOLD if primary else FONT_MONO

        frame = tk.Frame(
            parent,
            bg=border,
            bd=0,
            padx=1,
            pady=1,
            relief="flat",
        )
        btn = tk.Button(
            frame,
            text=text.upper(),
            command=command,
            bg=bg,
            fg=fg,
            activebackground=hover_bg,
            activeforeground=PALETTE["ink_primary"],
            disabledforeground=PALETTE["ink_dim"],
            relief="flat",
            bd=0,
            highlightthickness=0,
            padx=14,
            pady=6,
            font=font,
            cursor="hand2",
        )
        btn.pack(fill=tk.BOTH, expand=True)
        btn._outer_frame = frame  # type: ignore[attr-defined]

        def _on_enter(_evt: Any) -> None:
            if str(btn.cget("state")) != "disabled":
                btn.configure(bg=hover_bg)
                if not primary:
                    frame.configure(bg=PALETTE["highlight"])

        def _on_leave(_evt: Any) -> None:
            btn.configure(bg=bg)
            frame.configure(bg=border)

        btn.bind("<Enter>", _on_enter)
        btn.bind("<Leave>", _on_leave)
        if track_busy:
            self._action_buttons.append(btn)
        return btn

    def _pack_btn(self, btn: tk.Button, **pack_kwargs: Any) -> None:
        outer: tk.Frame = btn._outer_frame  # type: ignore[attr-defined]
        outer.pack(**pack_kwargs)

    def _make_checkbox(
        self, parent: tk.Widget, text: str, variable: tk.BooleanVar
    ) -> tk.Checkbutton:
        return tk.Checkbutton(
            parent,
            text=text,
            variable=variable,
            bg=PALETTE["panel"],
            fg=PALETTE["ink_secondary"],
            activebackground=PALETTE["panel"],
            activeforeground=PALETTE["ink_primary"],
            selectcolor=PALETTE["field"],
            highlightthickness=0,
            bd=0,
            relief="flat",
            font=FONT_LABEL,
            anchor="w",
        )

    def _make_registration_bar(self, parent: tk.Widget, *, nub_color: str) -> tk.Canvas:
        """Render a 1px architectural hairline with 3x3px corner registration nubs."""
        canvas = tk.Canvas(
            parent,
            height=5,
            bg=PALETTE["panel"],
            bd=0,
            highlightthickness=0,
        )

        def _redraw(event: Any) -> None:
            w = max(event.width, 10)
            canvas.delete("all")
            # Horizontal hairline across center
            canvas.create_line(0, 2, w, 2, fill=PALETTE["border"], width=1)
            # 3x3px registration nubs at left and right corners
            canvas.create_rectangle(0, 1, 3, 4, fill=nub_color, outline="")
            canvas.create_rectangle(w - 3, 1, w, 4, fill=nub_color, outline="")

        canvas.bind("<Configure>", _redraw)
        return canvas

    def _make_telemetry_console(
        self, parent: tk.Widget, column_header: str
    ) -> tk.Text:
        """Create a recessed flat monospace telemetry console with hairline framing."""
        shell = tk.Frame(
            parent,
            bg=PALETTE["field"],
            bd=0,
            relief="flat",
            highlightthickness=1,
            highlightbackground=PALETTE["border"],
            highlightcolor=PALETTE["border"],
        )
        shell.pack(fill=tk.BOTH, expand=True)

        # Elevated top highlight + telemetry header strip
        tk.Frame(shell, bg=PALETTE["highlight"], height=1, bd=0).pack(fill=tk.X)
        hdr = tk.Frame(shell, bg=PALETTE["panel"], padx=10, pady=5)
        hdr.pack(fill=tk.X)
        tk.Label(
            hdr,
            text=column_header,
            bg=PALETTE["panel"],
            fg=PALETTE["ink_dim"],
            font=FONT_MONO_SM,
            anchor="w",
        ).pack(side=tk.LEFT)
        tk.Frame(shell, bg=PALETTE["border"], height=1, bd=0).pack(fill=tk.X)

        body = tk.Frame(shell, bg=PALETTE["field"], bd=0)
        body.pack(fill=tk.BOTH, expand=True)

        text = tk.Text(
            body,
            bg=PALETTE["field"],
            fg=PALETTE["ink_secondary"],
            insertbackground=PALETTE["azure"],
            selectbackground=PALETTE["azure_fill"],
            selectforeground=PALETTE["ink_primary"],
            relief="flat",
            bd=0,
            highlightthickness=0,
            wrap=tk.WORD,
            font=FONT_MONO,
            padx=10,
            pady=8,
            state=tk.DISABLED,
        )
        scroll = ttk.Scrollbar(
            body,
            orient=tk.VERTICAL,
            command=text.yview,
            style="Chiral.Vertical.TScrollbar",
        )
        text.configure(yscrollcommand=scroll.set)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        text.tag_configure("pass", foreground=PALETTE["mint"])
        text.tag_configure("warn", foreground=PALETTE["amber"])
        text.tag_configure("fail", foreground=PALETTE["crimson"])
        text.tag_configure("skip", foreground=PALETTE["ink_dim"])
        text.tag_configure("muted", foreground=PALETTE["ink_muted"])
        text.tag_configure("accent", foreground=PALETTE["azure"], font=FONT_MONO_BOLD)
        return text

    # ------------------------------------------------------------------
    # Layout Construction
    # ------------------------------------------------------------------

    def _build_layout(self) -> None:
        container = tk.Frame(self.root, bg=PALETTE["ground"], padx=16, pady=14)
        container.pack(fill=tk.BOTH, expand=True)

        # 1. Architectural Top Header Bar with 3x3px corner registration nubs
        header_shell = tk.Frame(
            container,
            bg=PALETTE["panel"],
            bd=0,
            relief="flat",
            highlightthickness=1,
            highlightbackground=PALETTE["border"],
        )
        header_shell.pack(fill=tk.X, pady=(0, 10))

        # Top highlight + corner registration canvas strip
        tk.Frame(header_shell, bg=PALETTE["highlight"], height=1, bd=0).pack(fill=tk.X)
        self._make_registration_bar(header_shell, nub_color=PALETTE["azure"]).pack(
            fill=tk.X, padx=1, pady=(2, 0)
        )

        header_body = tk.Frame(header_shell, bg=PALETTE["panel"], padx=14, pady=10)
        header_body.pack(fill=tk.X)

        title_col = tk.Frame(header_body, bg=PALETTE["panel"])
        title_col.pack(side=tk.LEFT, fill=tk.X, expand=True)
        tk.Label(
            title_col,
            text="V A N A D I E L   U N L O C K E D",
            bg=PALETTE["panel"],
            fg=PALETTE["ink_primary"],
            font=FONT_DISPLAY,
            anchor="w",
        ).pack(anchor="w")
        tk.Label(
            title_col,
            text="REV 2.0  //  OFFLINE SOLO FFXI LANDSANDBOAT KIT  //  CNSA 2.0 ML-DSA-87 + SHA-384",
            bg=PALETTE["panel"],
            fg=PALETTE["ink_muted"],
            font=FONT_MONO_SM,
            anchor="w",
        ).pack(anchor="w", pady=(3, 0))

        right_col = tk.Frame(header_body, bg=PALETTE["panel"])
        right_col.pack(side=tk.RIGHT)

        elevated = is_admin()
        badge_fg = PALETTE["mint"] if elevated else PALETTE["amber"]
        badge_text = "PRIVILEGE: ADMIN" if elevated else "PRIVILEGE: STANDARD"
        badge_box = tk.Frame(
            right_col,
            bg=PALETTE["field"],
            highlightthickness=1,
            highlightbackground=badge_fg,
            padx=10,
            pady=4,
        )
        badge_box.pack(side=tk.RIGHT)
        tk.Label(
            badge_box,
            text=badge_text,
            bg=PALETTE["field"],
            fg=badge_fg,
            font=FONT_MONO_BOLD,
        ).pack()

        if not elevated and sys.platform == "win32":
            elev_btn = self._make_button(
                right_col, "Elevate UAC", self._on_restart_admin, primary=False, track_busy=False
            )
            self._pack_btn(elev_btn, side=tk.RIGHT, padx=(0, 8))

        self._make_registration_bar(header_shell, nub_color=PALETTE["highlight"]).pack(
            fill=tk.X, padx=1, pady=(0, 2)
        )

        # 2. Shared Target Root Path Panel
        path_outer, path_inner = self._make_panel(container, pad=10)
        path_outer.pack(fill=tk.X, pady=(0, 10))
        tk.Label(
            path_inner,
            text="KIT TARGET ROOT DIRECTORY",
            bg=PALETTE["panel"],
            fg=PALETTE["ink_dim"],
            font=FONT_MONO_SM,
        ).pack(anchor="w")
        path_row = tk.Frame(path_inner, bg=PALETTE["panel"])
        path_row.pack(fill=tk.X, pady=(5, 0))
        self._make_entry(path_row, self.target_var).pack(
            side=tk.LEFT, fill=tk.X, expand=True, ipady=5
        )
        browse_btn = self._make_button(
            path_row, "Browse...", self._browse_target, primary=False, track_busy=False
        )
        self._pack_btn(browse_btn, side=tk.LEFT, padx=(8, 0))

        # 3. Architectural Flat Tab Strip
        nav_strip = tk.Frame(container, bg=PALETTE["ground"])
        nav_strip.pack(fill=tk.X)

        tab_specs = [
            ("installer", "01  SETUP & PRESETS"),
            ("troubleshooter", "02  DIAGNOSTICS & TROUBLESHOOTER"),
            ("manifest", "03  ML-DSA-87 INTEGRITY"),
        ]
        for tab_key, label in tab_specs:
            holder = tk.Frame(nav_strip, bg=PALETTE["ground"])
            holder.pack(side=tk.LEFT, padx=(0, 4))
            btn = tk.Button(
                holder,
                text=label,
                command=lambda k=tab_key: self._select_initial_tab(k),
                bg=PALETTE["panel"],
                fg=PALETTE["ink_muted"],
                activebackground=PALETTE["panel"],
                activeforeground=PALETTE["ink_primary"],
                relief="flat",
                bd=0,
                highlightthickness=1,
                highlightbackground=PALETTE["border"],
                padx=14,
                pady=7,
                font=FONT_MONO_BOLD,
                cursor="hand2",
            )
            btn.pack(fill=tk.X)
            indicator = tk.Frame(holder, bg=PALETTE["border"], height=2, bd=0)
            indicator.pack(fill=tk.X)
            self._tab_buttons[tab_key] = (btn, indicator)

        # Hairline divider below tab strip
        tk.Frame(container, bg=PALETTE["border"], height=1, bd=0).pack(fill=tk.X, pady=(0, 10))

        # 4. Tab Content Stage
        self._stage = tk.Frame(container, bg=PALETTE["ground"])
        self._stage.pack(fill=tk.BOTH, expand=True)

        self.tab_setup = tk.Frame(self._stage, bg=PALETTE["ground"])
        self.tab_diag = tk.Frame(self._stage, bg=PALETTE["ground"])
        self.tab_manifest = tk.Frame(self._stage, bg=PALETTE["ground"])

        self._tab_frames = {
            "installer": self.tab_setup,
            "troubleshooter": self.tab_diag,
            "manifest": self.tab_manifest,
        }

        self._build_setup_tab()
        self._build_diag_tab()
        self._build_manifest_tab()

        # 5. Footer Telemetry Progress & Status Bar
        tk.Frame(container, bg=PALETTE["border"], height=1, bd=0).pack(fill=tk.X, pady=(10, 8))
        footer = tk.Frame(container, bg=PALETTE["ground"])
        footer.pack(fill=tk.X)

        ttk.Progressbar(
            footer,
            variable=self.progress_var,
            maximum=100,
            style="Chiral.Horizontal.TProgressbar",
        ).pack(fill=tk.X)

        status_row = tk.Frame(footer, bg=PALETTE["ground"])
        status_row.pack(fill=tk.X, pady=(8, 0))
        tk.Label(
            status_row,
            textvariable=self.status_var,
            bg=PALETTE["ground"],
            fg=PALETTE["ink_muted"],
            font=FONT_MONO_SM,
            anchor="w",
        ).pack(side=tk.LEFT)
        close_btn = self._make_button(
            status_row, "Close", self.root.destroy, primary=False, track_busy=False
        )
        self._pack_btn(close_btn, side=tk.RIGHT)

    def _build_setup_tab(self) -> None:
        cfg_outer, cfg_inner = self._make_panel(self.tab_setup, pad=12)
        cfg_outer.pack(fill=tk.X)

        tk.Label(
            cfg_inner,
            text="SOLO BALANCE PRESET & LANDSANDBOAT OVERRIDES",
            bg=PALETTE["panel"],
            fg=PALETTE["azure"],
            font=FONT_MONO_BOLD,
        ).pack(anchor="w", pady=(0, 8))

        grid = tk.Frame(cfg_inner, bg=PALETTE["panel"])
        grid.pack(fill=tk.X)
        grid.columnconfigure(1, weight=1)
        grid.columnconfigure(3, weight=1)

        tk.Label(grid, text="PRESET", bg=PALETTE["panel"], fg=PALETTE["ink_muted"], font=FONT_MONO_SM).grid(
            row=0, column=0, sticky="w", padx=(0, 10), pady=4
        )
        preset_box = ttk.Combobox(
            grid,
            textvariable=self.preset_var,
            values=list(PRESETS.keys()),
            state="readonly",
            style="Chiral.TCombobox",
        )
        preset_box.grid(row=0, column=1, sticky="ew", padx=(0, 18), pady=4)
        preset_box.bind("<<ComboboxSelected>>", self._on_preset_selected)

        tk.Label(grid, text="XP RATE", bg=PALETTE["panel"], fg=PALETTE["ink_muted"], font=FONT_MONO_SM).grid(
            row=0, column=2, sticky="w", padx=(0, 10), pady=4
        )
        ttk.Combobox(
            grid,
            textvariable=self.xp_var,
            values=list(XP_RATES.keys()),
            state="readonly",
            style="Chiral.TCombobox",
        ).grid(row=0, column=3, sticky="ew", pady=4)

        tk.Label(grid, text="MOB TUNING", bg=PALETTE["panel"], fg=PALETTE["ink_muted"], font=FONT_MONO_SM).grid(
            row=1, column=0, sticky="w", padx=(0, 10), pady=4
        )
        ttk.Combobox(
            grid,
            textvariable=self.mob_var,
            values=list(MOB_DIFFICULTY.keys()),
            state="readonly",
            style="Chiral.TCombobox",
        ).grid(row=1, column=1, sticky="ew", padx=(0, 18), pady=4)

        tk.Label(grid, text="START GIL", bg=PALETTE["panel"], fg=PALETTE["ink_muted"], font=FONT_MONO_SM).grid(
            row=1, column=2, sticky="w", padx=(0, 10), pady=4
        )
        ttk.Combobox(
            grid,
            textvariable=self.gil_var,
            values=list(STARTING_GIL.keys()),
            state="readonly",
            style="Chiral.TCombobox",
        ).grid(row=1, column=3, sticky="ew", pady=4)

        tk.Frame(cfg_inner, bg=PALETTE["border"], height=1, bd=0).pack(fill=tk.X, pady=(10, 8))

        toggles = tk.Frame(cfg_inner, bg=PALETTE["panel"])
        toggles.pack(fill=tk.X)
        self._make_checkbox(
            toggles,
            "Enable SoloBoost LandSandBoat Lua module (modules/custom/lua/solo_boost.lua)",
            self.solo_boost_var,
        ).pack(anchor="w", pady=1)
        self._make_checkbox(
            toggles,
            "Clone LandSandBoat repository via git if missing",
            self.clone_lsb_var,
        ).pack(anchor="w", pady=1)
        self._make_checkbox(
            toggles,
            "Apply Windows HKLM COM / ThreadingModel=Apartment registry keys (requires Admin)",
            self.apply_reg_var,
        ).pack(anchor="w", pady=1)
        self._make_checkbox(
            toggles,
            "Dry-run mode (preview all steps without modifying disk or registry)",
            self.dry_run_var,
        ).pack(anchor="w", pady=1)

        actions = tk.Frame(self.tab_setup, bg=PALETTE["ground"])
        actions.pack(fill=tk.X, pady=(10, 10))
        self.install_btn = self._make_button(
            actions, "Generate & Sign Kit", self._on_install, primary=True
        )
        self._pack_btn(self.install_btn, side=tk.LEFT)

        self.preflight_btn = self._make_button(
            actions, "Run Preflight Checks", self._on_run_diagnostics, primary=False
        )
        self._pack_btn(self.preflight_btn, side=tk.LEFT, padx=(10, 0))

        self.setup_log = self._make_telemetry_console(
            self.tab_setup,
            "TELEMETRY LOG  //  STATUS           | STEP                | DETAIL",
        )
        self._append_log(
            self.setup_log,
            "STANDBY: Select a solo preset and click GENERATE & SIGN KIT to emit upstream-safe "
            "Lua overrides, solo_boost.lua module, health-checked launchers, and an ML-DSA-87 manifest.",
            "muted",
        )

    def _build_diag_tab(self) -> None:
        bar = tk.Frame(self.tab_diag, bg=PALETTE["ground"])
        bar.pack(fill=tk.X, pady=(0, 10))

        self.diag_run_btn = self._make_button(
            bar, "Run Diagnostics", self._on_run_diagnostics, primary=True
        )
        self._pack_btn(self.diag_run_btn, side=tk.LEFT)

        self.fix_reg_btn = self._make_button(
            bar, "Apply FFXI Registry Fixes", self._on_apply_registry_fix, primary=False
        )
        self._pack_btn(self.fix_reg_btn, side=tk.LEFT, padx=(10, 0))

        self.export_diag_btn = self._make_button(
            bar, "Export JSON Report", self._on_export_diag, primary=False, track_busy=False
        )
        self._pack_btn(self.export_diag_btn, side=tk.RIGHT)

        self.diag_log = self._make_telemetry_console(
            self.tab_diag,
            "DIAGNOSTICS TABLE  //  STATE  | SUBSYSTEM                         | OBSERVATION",
        )
        self._append_log(
            self.diag_log,
            "STANDBY: Click RUN DIAGNOSTICS to inspect OS, VC++ x86, DirectPlay, MariaDB, Git, "
            "FFXI DLLs, LandSandBoat binaries, COM ThreadingModel, TCP ports, and ML-DSA-87 integrity.",
            "muted",
        )

    def _build_manifest_tab(self) -> None:
        outer, inner = self._make_panel(self.tab_manifest, pad=12)
        outer.pack(fill=tk.X, pady=(0, 10))

        tk.Label(
            inner,
            text="CNSA 2.0 KIT MANIFEST VERIFICATION (FIPS 204 ML-DSA-87 + SHA-384)",
            bg=PALETTE["panel"],
            fg=PALETTE["azure"],
            font=FONT_MONO_BOLD,
        ).pack(anchor="w")

        row = tk.Frame(inner, bg=PALETTE["panel"])
        row.pack(fill=tk.X, pady=(8, 0))
        self._make_entry(row, self.manifest_path_var).pack(
            side=tk.LEFT, fill=tk.X, expand=True, ipady=5
        )
        browse_m = self._make_button(
            row, "Browse...", self._browse_manifest, primary=False, track_busy=False
        )
        self._pack_btn(browse_m, side=tk.LEFT, padx=(8, 0))

        self.verify_btn = self._make_button(
            row, "Verify Signature & Hashes", self._on_verify_manifest, primary=True
        )
        self._pack_btn(self.verify_btn, side=tk.LEFT, padx=(8, 0))

        self.manifest_log = self._make_telemetry_console(
            self.tab_manifest,
            "INTEGRITY VERIFIER  //  FIPS 204 ML-DSA-87 (2592B PK / 4627B SIG) + SHA-384",
        )
        self._append_log(
            self.manifest_log,
            "STANDBY: Verifies the ML-DSA-87 signature and SHA-384 digest of every generated "
            "Lua config, SoloBoost module, DB bootstrap script, and launcher.",
            "muted",
        )

    # ------------------------------------------------------------------
    # Tab & Console Helpers
    # ------------------------------------------------------------------

    def _select_initial_tab(self, tab_name: str) -> None:
        key = tab_name if tab_name in self._tab_frames else "installer"
        self._active_tab = key
        for name, frame in self._tab_frames.items():
            frame.pack_forget()
            btn, indicator = self._tab_buttons[name]
            if name == key:
                btn.configure(
                    bg=PALETTE["azure_fill"],
                    fg=PALETTE["ink_primary"],
                    highlightbackground=PALETTE["azure"],
                )
                indicator.configure(bg=PALETTE["azure"])
            else:
                btn.configure(
                    bg=PALETTE["panel"],
                    fg=PALETTE["ink_muted"],
                    highlightbackground=PALETTE["border"],
                )
                indicator.configure(bg=PALETTE["border"])
        self._tab_frames[key].pack(fill=tk.BOTH, expand=True)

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
        for btn in self._action_buttons:
            btn.configure(state=state)

    # ------------------------------------------------------------------
    # Thread-Safe Queue Worker Pattern (ZERO cross-thread UI access)
    # ------------------------------------------------------------------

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
            self.status_var.set(msg.upper())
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
            self.status_var.set(f"ERROR // {payload}")
            messagebox.showerror("Operation Failed", str(payload), parent=self.root)
        elif kind == "done":
            self._set_busy(False)

    # ------------------------------------------------------------------
    # User Actions
    # ------------------------------------------------------------------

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
            messagebox.showerror(
                "Elevation Failed",
                "Could not relaunch with Administrator privileges.",
                parent=self.root,
            )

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
        self._append_log(
            self.setup_log,
            f"EXEC // KIT SETUP -> {config.install_path}  (PRESET: {config.preset.name.upper()})",
            "accent",
        )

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
                f"[{step.status.value:<15}]  {step.step:<18} | {step.message}",
                tag_map[step.status],
            )
        self._append_log(self.setup_log, "-" * 84, "skip")
        overall_tag = (
            "pass"
            if report.overall_status == "READY"
            else "warn"
            if report.overall_status != "FAILED"
            else "fail"
        )
        self._append_log(self.setup_log, f"OVERALL STATUS   : {report.overall_status}", overall_tag)
        if report.public_key_sha384:
            self._append_log(
                self.setup_log,
                f"ML-DSA-87 SIGNED : {report.manifest_path}  (PK SHA-384 {report.public_key_sha384[:24]}...)",
                "accent",
            )
        self.status_var.set(f"SETUP COMPLETE // {report.overall_status}")

    def _on_run_diagnostics(self) -> None:
        target = Path(self.target_var.get().strip() or str(DEFAULT_INSTALL_PATH))
        self._select_initial_tab("troubleshooter")
        self._clear_log(self.diag_log)
        self._append_log(self.diag_log, f"SCAN // DIAGNOSTICS TARGET -> {target}", "accent")

        def work() -> None:
            self._events.put(("progress", (25, "Inspecting environment, ports, and COM registry...")))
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
            self._append_log(
                self.diag_log,
                f"[{chk.status.value:<4}]  {chk.name:<34} | {chk.summary}",
                tag_map[chk.status],
            )
            if chk.remediation and chk.status in (CheckStatus.WARN, CheckStatus.FAIL):
                self._append_log(self.diag_log, f"        FIX -> {chk.remediation}", "muted")
        counts = report.summary_counts()
        self._append_log(self.diag_log, "-" * 84, "skip")
        self._append_log(
            self.diag_log,
            f"SUMMARY // PASS:{counts['PASS']}  WARN:{counts['WARN']}  FAIL:{counts['FAIL']}  SKIP:{counts['SKIP']}",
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
            ops = build_registry_plan(
                target / "FINAL FANTASY XI", target / "SquareEnix" / "PlayOnlineViewer"
            )
            results = apply_registry_plan(ops, dry_run=False)
            ok = sum(1 for r in results if r.applied)
            for res in results:
                tag = "pass" if res.applied else "fail"
                detail = res.error or res.operation.value_data
                state_lbl = "DONE" if res.applied else "FAIL"
                self._events.put(
                    (
                        "log",
                        (
                            "diag",
                            f"[{state_lbl:<4}]  {res.operation.description:<34} | {detail}",
                            tag,
                        ),
                    )
                )
            self._events.put(
                ("progress", (100, f"Registry update complete ({ok}/{len(results)} applied)."))
            )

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
            self.status_var.set(f"EXPORTED DIAGNOSTICS // {filename}")

    def _on_verify_manifest(self) -> None:
        manifest_path = Path(self.manifest_path_var.get().strip())
        self._clear_log(self.manifest_log)
        self._append_log(self.manifest_log, f"VERIFY // ML-DSA-87 MANIFEST -> {manifest_path}", "accent")

        def work() -> None:
            self._events.put(("progress", (50, "Verifying ML-DSA-87 signature and SHA-384 digests...")))
            res = verify_manifest(manifest_path)
            self._events.put(("progress", (100, "Manifest verification finished.")))
            self._events.put(("manifest_result", res))

        self._run_in_worker(work)

    def _render_manifest_result(self, res: Any) -> None:
        verdict_tag = "pass" if res.valid else "fail"
        self._append_log(
            self.manifest_log, f"VERDICT     : {'VALID' if res.valid else 'INVALID'}", verdict_tag
        )
        self._append_log(
            self.manifest_log,
            f"SIGNATURE   : {res.algorithm or 'UNKNOWN'} -> {'VALID' if res.signature_valid else 'INVALID'}",
            "pass" if res.signature_valid else "fail",
        )
        if res.public_key_fingerprint:
            self._append_log(
                self.manifest_log, f"PK SHA-384  : {res.public_key_fingerprint}", "muted"
            )
        self._append_log(self.manifest_log, "-" * 84, "skip")
        for rel in res.checked_files:
            self._append_log(self.manifest_log, f"[VALID   ]  {rel}", "pass")
        for rel in res.missing_files:
            self._append_log(self.manifest_log, f"[MISSING ]  {rel}", "fail")
        for rel in res.tampered_files:
            self._append_log(self.manifest_log, f"[TAMPERED]  {rel}", "fail")
        for err in res.errors:
            self._append_log(self.manifest_log, f"[ERROR   ]  {err}", "fail")

    def run(self) -> None:
        self.root.mainloop()


def launch_gui(initial_tab: str = "installer") -> int:
    """Launch the Vanadiel Unlocked v2 desktop GUI."""
    app = VanadielApp(initial_tab=initial_tab)
    app.run()
    return 0
