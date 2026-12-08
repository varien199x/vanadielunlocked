"""Command-line interface for Vanadiel Unlocked v2."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import replace
from pathlib import Path
from typing import Sequence

from vanadiel.config import DEFAULT_INSTALL_PATH, PRESETS, InstallConfig, get_preset
from vanadiel.landsandboat import StepStatus, install_kit
from vanadiel.pqc_manifest import DEFAULT_MANIFEST_FILENAME, verify_manifest
from vanadiel.preflight import CheckStatus, run_preflight


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="vanadiel",
        description="Vanadiel Unlocked v2 — Offline solo FFXI (LandSandBoat) kit & CNSA 2.0 manifest tool",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # preflight
    p_pre = sub.add_parser("preflight", help="Run structured system & installation preflight checks")
    p_pre.add_argument("--target", type=Path, default=DEFAULT_INSTALL_PATH, help="Kit install root directory")
    p_pre.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output")

    # troubleshoot (alias with identical structured diagnostics + remediation)
    p_tr = sub.add_parser("troubleshoot", help="Run full troubleshooter diagnostics and remediation report")
    p_tr.add_argument("--target", type=Path, default=DEFAULT_INSTALL_PATH, help="Kit install root directory")
    p_tr.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output")

    # install
    p_inst = sub.add_parser("install", help="Generate LandSandBoat overrides, SoloBoost module, launchers, and PQC manifest")
    p_inst.add_argument("--target", type=Path, default=DEFAULT_INSTALL_PATH, help="Target installation directory")
    p_inst.add_argument(
        "--preset",
        choices=sorted(PRESETS.keys()),
        default="solo-relaxed",
        help="Solo gameplay balance preset",
    )
    p_inst.add_argument("--exp-rate", type=float, default=None, help="Override XP rate multiplier")
    p_inst.add_argument("--mob-hp", type=float, default=None, help="Override mob HP multiplier")
    p_inst.add_argument("--mob-stat", type=float, default=None, help="Override mob stat multiplier")
    p_inst.add_argument("--start-gil", type=int, default=None, help="Override starting gil")
    p_inst.add_argument("--no-solo-boost", action="store_true", help="Disable the SoloBoost Lua module")
    p_inst.add_argument("--server-name", default="VanadielUnlocked", help="Server name for settings/main.lua")
    p_inst.add_argument("--mariadb-bin", default=r"C:\Program Files\MariaDB 11.4\bin", help="Path to MariaDB bin directory")
    p_inst.add_argument("--clone-lsb", action="store_true", help="Clone LandSandBoat via git if not present")
    p_inst.add_argument("--apply-registry", action="store_true", help="Apply HKLM Windows COM registry entries (Admin)")
    p_inst.add_argument("--dry-run", action="store_true", help="Simulate install without writing files or registry")
    p_inst.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON report")

    # verify-manifest
    p_ver = sub.add_parser("verify-manifest", help="Verify ML-DSA-87 signature and SHA-384 digests of kit-manifest.pqc.json")
    p_ver.add_argument(
        "--manifest",
        type=Path,
        required=True,
        help=f"Path to {DEFAULT_MANIFEST_FILENAME} (or kit root directory containing it)",
    )
    p_ver.add_argument("--root", type=Path, default=None, help="Kit root directory (defaults to manifest parent)")
    p_ver.add_argument("--expected-pubkey", default=None, help="Optional base64-encoded ML-DSA-87 public key pin")
    p_ver.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output")

    # gui
    p_gui = sub.add_parser("gui", help="Launch the dark-themed Tkinter desktop GUI")
    p_gui.add_argument(
        "--tab",
        choices=("installer", "troubleshooter", "manifest"),
        default="installer",
        help="Initial tab to display",
    )

    return parser


def _cmd_diagnostics(target: Path, as_json: bool) -> int:
    report = run_preflight(target)
    if as_json:
        print(report.to_json())
    else:
        print(report.format_text())
    return 0


def _cmd_install(args: argparse.Namespace) -> int:
    preset = get_preset(args.preset)
    solo_boost = preset.solo_boost
    if args.no_solo_boost:
        solo_boost = replace(solo_boost, enabled=False)
    preset = replace(
        preset,
        exp_rate=args.exp_rate if args.exp_rate is not None else preset.exp_rate,
        mob_hp_multiplier=args.mob_hp if args.mob_hp is not None else preset.mob_hp_multiplier,
        mob_stat_multiplier=args.mob_stat if args.mob_stat is not None else preset.mob_stat_multiplier,
        start_gil=args.start_gil if args.start_gil is not None else preset.start_gil,
        solo_boost=solo_boost,
    )
    preset.validate()

    cfg = InstallConfig(
        install_path=args.target,
        preset=preset,
        server_name=args.server_name,
        clone_landsandboat=args.clone_lsb,
    )
    cfg.db = replace(cfg.db, mariadb_bin=args.mariadb_bin)

    report = install_kit(cfg, dry_run=args.dry_run, apply_registry=args.apply_registry)

    if args.as_json:
        print(json.dumps(report.to_dict(), indent=2))
    else:
        print(f"Vanadiel Unlocked v2 Install ({report.install_path}) | Preset: {report.preset}")
        print("-" * 72)
        for step in report.steps:
            print(f"[{step.status.value:<15}] {step.step}: {step.message}")
        print("-" * 72)
        print(f"Overall Status: {report.overall_status}")
        if report.manifest_path:
            print(f"PQC Manifest  : {report.manifest_path}")
            print(f"ML-DSA-87 Key : SHA-384 {report.public_key_sha384}")

    return 1 if any(s.status == StepStatus.FAILED for s in report.steps) else 0


def _cmd_verify_manifest(args: argparse.Namespace) -> int:
    manifest_path: Path = args.manifest
    if manifest_path.is_dir():
        manifest_path = manifest_path / DEFAULT_MANIFEST_FILENAME

    res = verify_manifest(
        manifest_path,
        root_dir=args.root,
        expected_public_key_b64=args.expected_pubkey,
    )
    if args.as_json:
        print(json.dumps(res.to_dict(), indent=2))
    else:
        verdict = "VALID" if res.valid else "INVALID"
        print(f"Manifest Verification: {verdict}")
        print(f"  Manifest  : {res.manifest_path}")
        print(f"  Algorithm : {res.algorithm} + {res.hash_algorithm}")
        print(f"  Signature : {'VALID' if res.signature_valid else 'INVALID'}")
        if res.public_key_fingerprint:
            print(f"  PubKey FP : {res.public_key_fingerprint}")
        print(f"  Checked   : {len(res.checked_files)} file(s)")
        if res.missing_files:
            print(f"  Missing   : {', '.join(res.missing_files)}")
        if res.tampered_files:
            print(f"  Tampered  : {', '.join(res.tampered_files)}")
        for err in res.errors:
            print(f"  Error     : {err}")

    return 0 if res.valid else 1


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command in ("preflight", "troubleshoot"):
        return _cmd_diagnostics(args.target, args.as_json)
    if args.command == "install":
        return _cmd_install(args)
    if args.command == "verify-manifest":
        return _cmd_verify_manifest(args)
    if args.command == "gui":
        from vanadiel.gui import launch_gui

        return launch_gui(initial_tab=args.tab)
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
