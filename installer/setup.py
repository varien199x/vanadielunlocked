#!/usr/bin/env python3
"""Thin backward-compatible entrypoint for the Vanadiel Unlocked v2 Installer.

Launches the thread-safe dark-themed GUI by default, or delegates to the CLI
when `--cli` (or any CLI subcommand) is supplied.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Allow running directly as `python installer/setup.py` from any working dir
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] == "--cli":
        from vanadiel.cli import main as cli_main

        return cli_main(args[1:] or ["install", "--help"])
    if args and args[0] in ("preflight", "install", "verify-manifest", "troubleshoot", "gui", "-h", "--help"):
        from vanadiel.cli import main as cli_main

        return cli_main(args)

    from vanadiel.gui import launch_gui

    return launch_gui(initial_tab="installer")


if __name__ == "__main__":
    raise SystemExit(main())
