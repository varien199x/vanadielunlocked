"""Module entrypoint for `python -m vanadiel`."""

from __future__ import annotations

import sys

from vanadiel.cli import main

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
