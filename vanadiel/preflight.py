"""Structured preflight and troubleshooting diagnostics.

Powers both the installer preflight panel and the CLI/GUI troubleshooter with
typed CheckResult objects and zero bare except clauses.
"""

from __future__ import annotations

import json
import shutil
import socket
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any

from vanadiel.config import DEFAULT_INSTALL_PATH
from vanadiel.landsandboat import REQUIRED_FFXI_DLLS, REQUIRED_LSB_BINARIES
from vanadiel.launcher import (
    PORT_LOGIN_AUTH,
    PORT_LOGIN_DATA,
    PORT_LOGIN_VIEW,
    PORT_MAP,
    PORT_SEARCH,
)
from vanadiel.pqc_manifest import DEFAULT_MANIFEST_FILENAME, verify_manifest
from vanadiel.registry import inspect_registry, is_admin, read_hklm_value

VCREDIST_URL = "https://aka.ms/vs/17/release/vc_redist.x86.exe"
LSB_PORTS: dict[int, str] = {
    PORT_LOGIN_VIEW: "xi_connect (login view)",
    PORT_LOGIN_DATA: "xi_connect (login data)",
    PORT_LOGIN_AUTH: "xi_connect (login auth)",
    PORT_SEARCH: "xi_search (auction/search)",
    PORT_MAP: "xi_map (zone server)",
}


class CheckStatus(str, Enum):
    PASS = "PASS"
    WARN = "WARN"
    FAIL = "FAIL"
    SKIP = "SKIP"


@dataclass(frozen=True)
class CheckResult:
    """Single structured diagnostic check outcome."""

    id: str
    name: str
    status: CheckStatus
    summary: str
    details: dict[str, Any] = field(default_factory=dict)
    remediation: str = ""
    auto_fixable: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "status": self.status.value,
            "summary": self.summary,
            "details": self.details,
            "remediation": self.remediation,
            "auto_fixable": self.auto_fixable,
        }


@dataclass(frozen=True)
class PreflightReport:
    """Complete preflight / troubleshooting report."""

    target_path: str
    generated_at: str
    checks: list[CheckResult]

    def summary_counts(self) -> dict[str, int]:
        counts = {status.value: 0 for status in CheckStatus}
        for chk in self.checks:
            counts[chk.status.value] += 1
        return counts

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "vanadiel.diagnostics.v2",
            "target_path": self.target_path,
            "generated_at": self.generated_at,
            "summary": self.summary_counts(),
            "checks": [c.to_dict() for c in self.checks],
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2)

    def format_text(self) -> str:
        lines = [
            f"Vanadiel Unlocked v2 Diagnostics ({self.target_path})",
            "-" * 64,
        ]
        for chk in self.checks:
            lines.append(f"[{chk.status.value:<4}] {chk.name}: {chk.summary}")
            if chk.status in (CheckStatus.WARN, CheckStatus.FAIL) and chk.remediation:
                lines.append(f"       Fix: {chk.remediation}")
        counts = self.summary_counts()
        lines.append("-" * 64)
        lines.append(
            f"Summary: {counts['PASS']} pass, {counts['WARN']} warn, "
            f"{counts['FAIL']} fail, {counts['SKIP']} skip"
        )
        return "\n".join(lines)


def check_windows_version() -> CheckResult:
    if sys.platform != "win32":
        return CheckResult(
            id="windows_version",
            name="Windows OS Version",
            status=CheckStatus.WARN,
            summary=f"Non-Windows platform ({sys.platform}); client/registry steps unavailable.",
            details={"platform": sys.platform},
            remediation="Run on 64-bit Windows 10 or Windows 11 for full FFXI client execution.",
        )
    ver = sys.getwindowsversion()
    label = (
        f"Windows 11 (Build {ver.build})"
        if ver.major >= 10 and ver.build >= 22000
        else f"Windows {ver.major}.{ver.minor} (Build {ver.build})"
    )
    if ver.major >= 10:
        return CheckResult(
            id="windows_version",
            name="Windows OS Version",
            status=CheckStatus.PASS,
            summary=label,
            details={"major": ver.major, "minor": ver.minor, "build": ver.build},
        )
    return CheckResult(
        id="windows_version",
        name="Windows OS Version",
        status=CheckStatus.FAIL,
        summary=f"{label} is unsupported",
        details={"major": ver.major, "minor": ver.minor, "build": ver.build},
        remediation="Upgrade to 64-bit Windows 10 or Windows 11.",
    )


def check_admin_status() -> CheckResult:
    admin = is_admin()
    if admin:
        return CheckResult(
            id="admin_privileges",
            name="Administrator Privileges",
            status=CheckStatus.PASS,
            summary="Running with Administrator privileges",
            details={"is_admin": True},
        )
    return CheckResult(
        id="admin_privileges",
        name="Administrator Privileges",
        status=CheckStatus.WARN,
        summary="Not running as Administrator (HKLM registry writes and DirectPlay enable require elevation)",
        details={"is_admin": False},
        remediation="Re-run from an elevated terminal or click 'Restart as Admin'.",
    )


def check_vcredist_x86() -> CheckResult:
    if sys.platform != "win32":
        return CheckResult(
            id="vcredist_x86",
            name="VC++ 2022 Runtime (x86)",
            status=CheckStatus.SKIP,
            summary="Skipped on non-Windows platform",
        )
    for key_path in (
        r"SOFTWARE\WOW6432Node\Microsoft\VisualStudio\14.0\VC\Runtimes\x86",
        r"SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x86",
    ):
        version = read_hklm_value(key_path, "Version")
        if version:
            return CheckResult(
                id="vcredist_x86",
                name="VC++ 2022 Runtime (x86)",
                status=CheckStatus.PASS,
                summary=f"Installed ({version})",
                details={"version": version, "registry_key": key_path},
            )
    return CheckResult(
        id="vcredist_x86",
        name="VC++ 2022 Runtime (x86)",
        status=CheckStatus.FAIL,
        summary="Visual C++ 2015-2022 x86 runtime not detected",
        remediation=f"Install VC++ x86 redistributable from {VCREDIST_URL}",
    )


def check_directplay() -> CheckResult:
    if sys.platform != "win32":
        return CheckResult(
            id="directplay",
            name="DirectPlay Legacy Feature",
            status=CheckStatus.SKIP,
            summary="Skipped on non-Windows platform",
        )
    # Fast, non-elevated check: DirectPlay DLLs live in SysWOW64 once enabled
    syswow64 = Path(r"C:\Windows\SysWOW64\dplayx.dll")
    if syswow64.is_file():
        return CheckResult(
            id="directplay",
            name="DirectPlay Legacy Feature",
            status=CheckStatus.PASS,
            summary="DirectPlay runtime detected (SysWOW64\\dplayx.dll)",
            details={"dll": str(syswow64)},
        )
    if not is_admin():
        return CheckResult(
            id="directplay",
            name="DirectPlay Legacy Feature",
            status=CheckStatus.WARN,
            summary="dplayx.dll not found and non-admin cannot query Windows Optional Features",
            remediation="Enable DirectPlay via Windows Optional Features or run as Administrator.",
            auto_fixable=True,
        )
    try:
        proc = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-Command",
                "(Get-WindowsOptionalFeature -Online -FeatureName DirectPlay).State",
            ],
            capture_output=True,
            text=True,
            timeout=20,
        )
        state = proc.stdout.strip()
        if state == "Enabled":
            return CheckResult(
                id="directplay",
                name="DirectPlay Legacy Feature",
                status=CheckStatus.PASS,
                summary="Enabled",
                details={"state": state},
            )
        return CheckResult(
            id="directplay",
            name="DirectPlay Legacy Feature",
            status=CheckStatus.FAIL,
            summary=f"DirectPlay state: {state or 'Disabled'}",
            details={"state": state},
            remediation="Run: Enable-WindowsOptionalFeature -Online -FeatureName DirectPlay -NoRestart",
            auto_fixable=True,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return CheckResult(
            id="directplay",
            name="DirectPlay Legacy Feature",
            status=CheckStatus.WARN,
            summary=f"Unable to query DirectPlay state: {exc}",
            remediation="Verify DirectPlay is enabled under Windows Optional Features.",
        )


def _tcp_open(host: str, port: int, timeout: float = 0.25) -> bool:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(timeout)
            return sock.connect_ex((host, port)) == 0
    except OSError:
        return False


def check_mariadb(host: str = "127.0.0.1", port: int = 3306) -> CheckResult:
    cli_bin = shutil.which("mariadb") or shutil.which("mysql")
    if cli_bin is None:
        prog_files = Path(r"C:\Program Files")
        if prog_files.is_dir():
            for candidate in sorted(prog_files.glob("MariaDB*/bin/mariadb.exe"), reverse=True):
                cli_bin = str(candidate)
                break
            if cli_bin is None:
                for candidate in sorted(prog_files.glob("MariaDB*/bin/mysql.exe"), reverse=True):
                    cli_bin = str(candidate)
                    break

    port_open = _tcp_open(host, port)
    if port_open:
        return CheckResult(
            id="mariadb",
            name="MariaDB Database Server",
            status=CheckStatus.PASS,
            summary=f"Listening on {host}:{port}" + (f" (CLI: {cli_bin})" if cli_bin else ""),
            details={"host": host, "port": port, "listening": True, "cli": cli_bin},
        )
    if cli_bin:
        return CheckResult(
            id="mariadb",
            name="MariaDB Database Server",
            status=CheckStatus.WARN,
            summary=f"MariaDB CLI found ({cli_bin}) but port {host}:{port} is not listening",
            details={"host": host, "port": port, "listening": False, "cli": cli_bin},
            remediation="Start the MariaDB Windows service before launching LandSandBoat.",
        )
    return CheckResult(
        id="mariadb",
        name="MariaDB Database Server",
        status=CheckStatus.FAIL,
        summary=f"MariaDB not detected and port {host}:{port} is closed",
        details={"host": host, "port": port, "listening": False},
        remediation="Install MariaDB 10.11+ / 11.x from https://mariadb.org/download/.",
    )


def check_git() -> CheckResult:
    git_bin = shutil.which("git")
    if not git_bin:
        return CheckResult(
            id="git",
            name="Git Toolchain",
            status=CheckStatus.WARN,
            summary="git not found on PATH (required only if cloning LandSandBoat automatically)",
            remediation="Install Git for Windows from https://git-scm.com/download/win.",
        )
    try:
        proc = subprocess.run([git_bin, "--version"], capture_output=True, text=True, timeout=10)
        version = proc.stdout.strip()
        return CheckResult(
            id="git",
            name="Git Toolchain",
            status=CheckStatus.PASS,
            summary=version or git_bin,
            details={"path": git_bin, "version": version},
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return CheckResult(
            id="git",
            name="Git Toolchain",
            status=CheckStatus.WARN,
            summary=f"git found at {git_bin} but version check failed: {exc}",
        )


def check_ffxi_client(ffxi_path: Path) -> CheckResult:
    present = [name for name in (*REQUIRED_FFXI_DLLS, "xiloader.exe") if (ffxi_path / name).is_file()]
    missing = [name for name in (*REQUIRED_FFXI_DLLS, "xiloader.exe") if name not in present]
    if not missing:
        return CheckResult(
            id="ffxi_client",
            name="FFXI Client & xiloader",
            status=CheckStatus.PASS,
            summary=f"All required client binaries present in {ffxi_path}",
            details={"ffxi_path": str(ffxi_path), "present": present},
        )
    return CheckResult(
        id="ffxi_client",
        name="FFXI Client & xiloader",
        status=CheckStatus.FAIL,
        summary=f"Missing {len(missing)} file(s) in {ffxi_path}: {', '.join(missing)}",
        details={"ffxi_path": str(ffxi_path), "present": present, "missing": missing},
        remediation=f"Install/copy FFXI client DLLs and xiloader.exe into {ffxi_path}.",
    )


def check_landsandboat(server_path: Path) -> CheckResult:
    present_bins = [exe for exe in REQUIRED_LSB_BINARIES if (server_path / exe).is_file()]
    missing_bins = [exe for exe in REQUIRED_LSB_BINARIES if exe not in present_bins]
    has_settings = all((server_path / "settings" / f).is_file() for f in ("map.lua", "main.lua", "network.lua"))
    has_solo_module = (server_path / "modules" / "custom" / "lua" / "solo_boost.lua").is_file()

    if not missing_bins and has_settings:
        return CheckResult(
            id="landsandboat",
            name="LandSandBoat Server",
            status=CheckStatus.PASS,
            summary=f"Server binaries and Lua settings verified in {server_path}",
            details={
                "server_path": str(server_path),
                "has_settings": has_settings,
                "has_solo_module": has_solo_module,
            },
        )
    if has_settings or has_solo_module:
        return CheckResult(
            id="landsandboat",
            name="LandSandBoat Server",
            status=CheckStatus.WARN,
            summary=f"Kit configs staged in {server_path}, missing binaries: {', '.join(missing_bins)}",
            details={
                "server_path": str(server_path),
                "missing_binaries": missing_bins,
                "has_settings": has_settings,
                "has_solo_module": has_solo_module,
            },
            remediation=f"Clone and build LandSandBoat into {server_path} to produce server executables.",
        )
    return CheckResult(
        id="landsandboat",
        name="LandSandBoat Server",
        status=CheckStatus.FAIL,
        summary=f"LandSandBoat not found at {server_path}",
        details={"server_path": str(server_path), "missing_binaries": missing_bins},
        remediation="Run `python -m vanadiel install --target ...` and clone/build LandSandBoat.",
    )


def check_registry_com(ffxi_path: Path, pol_path: Path) -> CheckResult:
    if sys.platform != "win32":
        return CheckResult(
            id="registry_com",
            name="FFXI COM & PlayOnline Registry",
            status=CheckStatus.SKIP,
            summary="Skipped on non-Windows platform",
        )
    entries = inspect_registry(ffxi_path, pol_path)
    mismatched = [e for e in entries if not e.matches]
    if not mismatched:
        return CheckResult(
            id="registry_com",
            name="FFXI COM & PlayOnline Registry",
            status=CheckStatus.PASS,
            summary=f"All {len(entries)} COM CLSID, ThreadingModel='Apartment', and InstallFolder keys match.",
            details={"checked": len(entries)},
        )
    threading_bad = any(e.value_name == "ThreadingModel" for e in mismatched)
    note = " (includes critical ThreadingModel='Apartment'!)" if threading_bad else ""
    return CheckResult(
        id="registry_com",
        name="FFXI COM & PlayOnline Registry",
        status=CheckStatus.FAIL,
        summary=f"{len(mismatched)}/{len(entries)} registry entries missing or mismatched{note}",
        details={
            "mismatched": [
                {
                    "description": e.description,
                    "expected": e.expected,
                    "actual": e.actual,
                }
                for e in mismatched
            ]
        },
        remediation="Run elevated install with `--apply-registry` or execute scripts/fix_registry.ps1 as Administrator.",
        auto_fixable=True,
    )


def check_port_conflicts(host: str = "127.0.0.1") -> CheckResult:
    in_use: dict[int, str] = {}
    for port, label in LSB_PORTS.items():
        if _tcp_open(host, port):
            in_use[port] = label
    if not in_use:
        return CheckResult(
            id="port_conflicts",
            name="LandSandBoat Port Availability",
            status=CheckStatus.PASS,
            summary=f"All {len(LSB_PORTS)} server TCP ports ({', '.join(map(str, LSB_PORTS))}) are free.",
            details={"ports_checked": list(LSB_PORTS)},
        )
    ports_str = ", ".join(f"{p} ({lbl})" for p, lbl in in_use.items())
    return CheckResult(
        id="port_conflicts",
        name="LandSandBoat Port Availability",
        status=CheckStatus.WARN,
        summary=f"Ports already listening on {host}: {ports_str}",
        details={"ports_in_use": in_use},
        remediation="If LandSandBoat is already running this is expected; otherwise stop conflicting processes.",
    )


def check_pqc_manifest(install_path: Path) -> CheckResult:
    manifest_file = install_path / DEFAULT_MANIFEST_FILENAME
    if not manifest_file.is_file():
        return CheckResult(
            id="pqc_manifest",
            name="CNSA 2.0 ML-DSA-87 Manifest Integrity",
            status=CheckStatus.SKIP,
            summary=f"No {DEFAULT_MANIFEST_FILENAME} present in {install_path} yet",
            remediation="Run `python -m vanadiel install --target ...` to generate and sign kit artifacts.",
        )
    result = verify_manifest(manifest_file, root_dir=install_path)
    if result.valid:
        return CheckResult(
            id="pqc_manifest",
            name="CNSA 2.0 ML-DSA-87 Manifest Integrity",
            status=CheckStatus.PASS,
            summary=(
                f"ML-DSA-87 signature + SHA-384 digests verified for "
                f"{len(result.checked_files)} file(s) (key {result.public_key_fingerprint[:16]}...)"
            ),
            details=result.to_dict(),
        )
    return CheckResult(
        id="pqc_manifest",
        name="CNSA 2.0 ML-DSA-87 Manifest Integrity",
        status=CheckStatus.FAIL,
        summary="; ".join(result.errors) or "Manifest verification failed",
        details=result.to_dict(),
        remediation="Re-generate kit configs with `vanadiel install` or inspect modified files.",
    )


def run_preflight(
    target_path: Path = DEFAULT_INSTALL_PATH,
    *,
    ffxi_path: Path | None = None,
    pol_path: Path | None = None,
    server_path: Path | None = None,
    db_host: str = "127.0.0.1",
    db_port: int = 3306,
) -> PreflightReport:
    """Run the full structured diagnostic suite and return a typed PreflightReport."""
    root = Path(target_path)
    resolved_ffxi = Path(ffxi_path) if ffxi_path else (root / "FINAL FANTASY XI")
    resolved_pol = Path(pol_path) if pol_path else (root / "SquareEnix" / "PlayOnlineViewer")
    resolved_server = Path(server_path) if server_path else (root / "landsandboat")

    checks = [
        check_windows_version(),
        check_admin_status(),
        check_vcredist_x86(),
        check_directplay(),
        check_mariadb(host=db_host, port=db_port),
        check_git(),
        check_ffxi_client(resolved_ffxi),
        check_landsandboat(resolved_server),
        check_registry_com(resolved_ffxi, resolved_pol),
        check_port_conflicts(),
        check_pqc_manifest(root),
    ]
    return PreflightReport(
        target_path=str(root),
        generated_at=datetime.now(timezone.utc).isoformat(),
        checks=checks,
    )
