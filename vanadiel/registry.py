"""Windows COM, PlayOnline InstallFolder, and Uninstall registry configuration.

Preserves exact Final Fantasy XI 32-bit WOW6432Node CLSIDs, TypeLib GUIDs,
and the critical ThreadingModel='Apartment' setting required by xiloader.
"""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

try:
    import winreg
except ImportError:  # pragma: no cover - non-Windows platforms
    winreg = None  # type: ignore[assignment]


@dataclass(frozen=True)
class ComDllRegistration:
    """Exact COM CLSID and TypeLib registry paths for an FFXI DLL."""

    dll_name: str
    clsid_guid: str
    typelib_guid: str

    @property
    def clsid_key(self) -> str:
        return rf"SOFTWARE\WOW6432Node\Classes\CLSID\{self.clsid_guid}\InprocServer32"

    @property
    def typelib_key(self) -> str:
        return rf"SOFTWARE\WOW6432Node\Classes\TypeLib\{self.typelib_guid}\1.0\0\win32"


# Authoritative FFXI COM registrations preserved from v1 diagnostics
FFXI_COM_REGISTRATIONS: tuple[ComDllRegistration, ...] = (
    ComDllRegistration(
        dll_name="FFXi.dll",
        clsid_guid="{989D790D-6236-11D4-80E9-00105A81E890}",
        typelib_guid="{989D7900-6236-11D4-80E9-00105A81E890}",
    ),
    ComDllRegistration(
        dll_name="FFXiMain.dll",
        clsid_guid="{1027DC46-750D-4B1F-8834-1D25B8BEBAB8}",
        typelib_guid="{4CFFC456-9368-4CA4-9435-B65E7A5674ED}",
    ),
    ComDllRegistration(
        dll_name="FFXiVersions.dll",
        clsid_guid="{E636B693-A5A7-4161-9F02-D769178DE989}",
        typelib_guid="{75AA93EE-48B1-4A54-B570-6E717178C49F}",
    ),
)

INSTALL_FOLDER_KEY = r"SOFTWARE\WOW6432Node\PlayOnlineUS\InstallFolder"
UNINSTALL_FFXI_KEY = (
    r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"
    r"\{07EB4C8B-3869-49B4-8CF8-D6D9FB8C8026}"
)
UNINSTALL_POL_KEY = (
    r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"
    r"\{81784E3A-1BDA-4743-B5F8-04E59DC7E031}"
)


@dataclass(frozen=True)
class RegistryOperation:
    """Single deterministic HKLM registry write operation."""

    key_path: str
    value_name: str
    value_data: str
    description: str

    def to_dict(self) -> dict[str, str]:
        return {
            "hive": "HKLM",
            "key_path": self.key_path,
            "value_name": self.value_name or "(Default)",
            "value_data": self.value_data,
            "description": self.description,
        }


@dataclass(frozen=True)
class RegistryOperationResult:
    """Outcome of applying (or simulating) one registry write."""

    operation: RegistryOperation
    applied: bool
    dry_run: bool
    error: str | None = None


@dataclass(frozen=True)
class RegistryAuditEntry:
    """Comparison of actual vs expected registry value."""

    description: str
    key_path: str
    value_name: str
    expected: str
    actual: str | None
    matches: bool


def is_admin() -> bool:
    """Return True if the current Windows process has Administrator privileges."""
    if sys.platform != "win32":
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except (AttributeError, OSError):
        return False


def build_elevation_command(
    executable: str | None = None,
    argv: Sequence[str] | None = None,
) -> tuple[str, str]:
    """Build safely quoted (executable, parameters) for ShellExecuteW('runas')."""
    exe = executable or sys.executable
    args = list(sys.argv if argv is None else argv)
    return exe, subprocess.list2cmdline(args)


def elevate_as_admin(
    executable: str | None = None,
    argv: Sequence[str] | None = None,
) -> bool:
    """Request UAC elevation on Windows using safely quoted parameters."""
    if sys.platform != "win32":
        return False
    exe, params = build_elevation_command(executable=executable, argv=argv)
    try:
        rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, params, None, 1)
        return int(rc) > 32
    except (AttributeError, OSError):
        return False


def build_registry_plan(ffxi_path: Path, pol_path: Path) -> list[RegistryOperation]:
    """Build the complete list of registry writes required for FFXI + PlayOnline."""
    ffxi_dir = os.path.normpath(str(ffxi_path))
    pol_dir = os.path.normpath(str(pol_path))
    ops: list[RegistryOperation] = []

    for entry in FFXI_COM_REGISTRATIONS:
        dll_full = os.path.join(ffxi_dir, entry.dll_name)
        ops.append(
            RegistryOperation(
                key_path=entry.clsid_key,
                value_name="",
                value_data=dll_full,
                description=f"{entry.dll_name} CLSID InprocServer32 path",
            )
        )
        ops.append(
            RegistryOperation(
                key_path=entry.clsid_key,
                value_name="ThreadingModel",
                value_data="Apartment",
                description=f"{entry.dll_name} ThreadingModel (Apartment)",
            )
        )
        ops.append(
            RegistryOperation(
                key_path=entry.typelib_key,
                value_name="",
                value_data=dll_full,
                description=f"{entry.dll_name} TypeLib win32 path",
            )
        )

    ops.extend(
        [
            RegistryOperation(
                key_path=INSTALL_FOLDER_KEY,
                value_name="0001",
                value_data=ffxi_dir,
                description="PlayOnlineUS InstallFolder FFXI (0001)",
            ),
            RegistryOperation(
                key_path=INSTALL_FOLDER_KEY,
                value_name="1000",
                value_data=pol_dir,
                description="PlayOnlineUS InstallFolder POL (1000)",
            ),
            RegistryOperation(
                key_path=UNINSTALL_FFXI_KEY,
                value_name="InstallSource",
                value_data=ffxi_dir.rstrip("\\") + "\\",
                description="FFXI Uninstall InstallSource",
            ),
            RegistryOperation(
                key_path=UNINSTALL_POL_KEY,
                value_name="InstallSource",
                value_data=pol_dir.rstrip("\\") + "\\",
                description="PlayOnline Uninstall InstallSource",
            ),
        ]
    )
    return ops


def read_hklm_value(key_path: str, value_name: str = "") -> str | None:
    """Safely read a string value from HKLM (64-bit view for explicit WOW6432Node paths)."""
    if winreg is None:
        return None
    try:
        access = winreg.KEY_READ | winreg.KEY_WOW64_64KEY
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key_path, 0, access) as key:
            value, _ = winreg.QueryValueEx(key, value_name)
            return str(value)
    except OSError:
        return None


def write_hklm_value(key_path: str, value_name: str, value_data: str) -> None:
    """Write a REG_SZ value to HKLM using explicit 64-bit registry view."""
    if winreg is None:
        raise RuntimeError("Windows registry (winreg) is unavailable on this platform")
    access = winreg.KEY_WRITE | winreg.KEY_WOW64_64KEY
    with winreg.CreateKeyEx(winreg.HKEY_LOCAL_MACHINE, key_path, 0, access) as key:
        winreg.SetValueEx(key, value_name, 0, winreg.REG_SZ, value_data)


def apply_registry_plan(
    operations: Sequence[RegistryOperation],
    *,
    dry_run: bool = False,
) -> list[RegistryOperationResult]:
    """Apply (or dry-run) a sequence of FFXI registry operations."""
    results: list[RegistryOperationResult] = []
    for op in operations:
        if dry_run:
            results.append(RegistryOperationResult(operation=op, applied=False, dry_run=True))
            continue
        try:
            write_hklm_value(op.key_path, op.value_name, op.value_data)
            results.append(RegistryOperationResult(operation=op, applied=True, dry_run=False))
        except (OSError, RuntimeError) as exc:
            results.append(
                RegistryOperationResult(
                    operation=op,
                    applied=False,
                    dry_run=False,
                    error=str(exc),
                )
            )
    return results


def _normalize_reg_compare(value_name: str, value: str) -> str:
    if value_name == "ThreadingModel":
        return value.strip()
    return os.path.normpath(value.strip()).lower()


def inspect_registry(ffxi_path: Path, pol_path: Path) -> list[RegistryAuditEntry]:
    """Inspect current Windows registry state against expected FFXI/POL paths."""
    plan = build_registry_plan(ffxi_path, pol_path)
    entries: list[RegistryAuditEntry] = []
    for op in plan:
        actual = read_hklm_value(op.key_path, op.value_name)
        matches = actual is not None and (
            _normalize_reg_compare(op.value_name, actual)
            == _normalize_reg_compare(op.value_name, op.value_data)
        )
        entries.append(
            RegistryAuditEntry(
                description=op.description,
                key_path=op.key_path,
                value_name=op.value_name or "(Default)",
                expected=op.value_data,
                actual=actual,
                matches=matches,
            )
        )
    return entries


def export_registry_plan_dict(ffxi_path: Path, pol_path: Path) -> list[dict[str, Any]]:
    """Serialize the registry configuration plan for JSON diagnostics."""
    return [op.to_dict() for op in build_registry_plan(ffxi_path, pol_path)]
