#!/usr/bin/env python3
"""Thin backward-compatible entrypoint for the Vanadiel Unlocked v2 Troubleshooter.

Launches the Diagnostics & Troubleshooter tab in the thread-safe GUI by default,
or emits structured CLI diagnostics when `--json` or `--cli` is passed.
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if "--json" in args or "--cli" in args or "-h" in args or "--help" in args:
        from vanadiel.cli import main as cli_main

        cleaned = [a for a in args if a != "--cli"]
        return cli_main(["troubleshoot", *cleaned])

    from vanadiel.gui import launch_gui

    return launch_gui(initial_tab="troubleshooter")


if __name__ == "__main__":
    raise SystemExit(main())
