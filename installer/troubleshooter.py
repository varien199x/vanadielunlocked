"""
FFXI LandSandBoat Troubleshooter
Diagnoses and repairs common installation issues.
Compile with: python -m PyInstaller --onefile --windowed --uac-admin --name="FFXI_Troubleshooter" troubleshooter.py
"""

import os
import sys
import ctypes
import winreg
import shutil
import subprocess
import webbrowser
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
from pathlib import Path
from typing import Optional, Tuple, List, Dict

# Registry paths for COM registrations
CLSID_FFXI = "{989D790D-6236-11D4-80E9-00105A81E890}"
CLSID_FFXIMAIN = "{1027DC46-750D-4B1F-8834-1D25B8BEBAB8}"
CLSID_FFXIVERSIONS = "{E636B693-A5A7-4161-9F02-D769178DE989}"

# TypeLib GUIDs
TYPELIB_FFXI = "{989D790C-6236-11D4-80E9-00105A81E890}"
TYPELIB_FFXIMAIN = "{1027DC45-750D-4B1F-8834-1D25B8BEBAB8}"
TYPELIB_FFXIVERSIONS = "{E636B692-A5A7-4161-9F02-D769178DE989}"

# Common FFXI installation paths to search
COMMON_PATHS = [
    r"C:\Program Files (x86)\PlayOnline\SquareEnix\FINAL FANTASY XI",
    r"C:\Program Files (x86)\PlayOnline\SquareEnix\PlayOnlineViewer",
    r"C:\FFXI\FINAL FANTASY XI",
    r"C:\FFXI\PlayOnlineViewer",
    r"C:\SquareEnix\FINAL FANTASY XI",
    r"C:\SquareEnix\PlayOnlineViewer",
    r"D:\FFXI\FINAL FANTASY XI",
    r"D:\Games\FFXI\FINAL FANTASY XI",
    r"A:\FFXI\FINAL FANTASY XI",
    r"A:\FFXI\PlayOnlineViewer",
]

# VC++ Runtime download URL
VCPP_DOWNLOAD_URL = "https://aka.ms/vs/17/release/vc_redist.x86.exe"


class FFXITroubleshooter:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("FFXI LandSandBoat Troubleshooter")
        self.root.geometry("800x700")
        self.root.resizable(True, True)

        # Detected paths
        self.ffxi_dll_path: Optional[str] = None
        self.ffximain_dll_path: Optional[str] = None
        self.ffxiversions_dll_path: Optional[str] = None
        self.ffxi_install_dir: Optional[str] = None
        self.landsandboat_dir: Optional[str] = None

        # Check results
        self.check_results: List[Dict] = []

        self.setup_ui()
        self.check_admin()

    def setup_ui(self):
        """Set up the user interface."""
        # Main frame
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # Header
        header = ttk.Label(main_frame, text="FFXI LandSandBoat Troubleshooter",
                          font=("Segoe UI", 16, "bold"))
        header.pack(pady=(0, 10))

        # Status label
        self.status_var = tk.StringVar(value="Click 'Run Diagnostics' to begin")
        status_label = ttk.Label(main_frame, textvariable=self.status_var,
                                font=("Segoe UI", 10))
        status_label.pack(pady=(0, 10))

        # Progress bar
        self.progress = ttk.Progressbar(main_frame, mode='determinate', length=400)
        self.progress.pack(pady=(0, 10))

        # Results text area
        results_frame = ttk.LabelFrame(main_frame, text="Diagnostic Results", padding="5")
        results_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 10))

        self.results_text = scrolledtext.ScrolledText(results_frame, height=25, width=90,
                                                       font=("Consolas", 10))
        self.results_text.pack(fill=tk.BOTH, expand=True)

        # Configure text tags for colored output
        self.results_text.tag_configure("pass", foreground="green")
        self.results_text.tag_configure("fail", foreground="red")
        self.results_text.tag_configure("warn", foreground="orange")
        self.results_text.tag_configure("info", foreground="blue")
        self.results_text.tag_configure("header", font=("Consolas", 10, "bold"))

        # Buttons frame
        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(fill=tk.X, pady=(0, 5))

        self.run_btn = ttk.Button(btn_frame, text="Run Diagnostics",
                                  command=self.run_diagnostics)
        self.run_btn.pack(side=tk.LEFT, padx=(0, 10))

        self.fix_all_btn = ttk.Button(btn_frame, text="Fix All Issues",
                                      command=self.fix_all_issues, state=tk.DISABLED)
        self.fix_all_btn.pack(side=tk.LEFT, padx=(0, 10))

        self.browse_btn = ttk.Button(btn_frame, text="Browse for FFXI...",
                                     command=self.browse_ffxi_folder)
        self.browse_btn.pack(side=tk.LEFT, padx=(0, 10))

        ttk.Button(btn_frame, text="Export Log",
                  command=self.export_log).pack(side=tk.LEFT, padx=(0, 10))

        ttk.Button(btn_frame, text="Exit",
                  command=self.root.quit).pack(side=tk.RIGHT)

        # Admin warning label
        self.admin_label = ttk.Label(main_frame, text="", foreground="red")
        self.admin_label.pack(pady=(5, 0))

    def check_admin(self):
        """Check if running as administrator."""
        try:
            is_admin = ctypes.windll.shell32.IsUserAnAdmin()
        except:
            is_admin = False

        if not is_admin:
            self.admin_label.config(
                text="⚠ Not running as Administrator - Registry fixes will fail. "
                     "Please restart as Administrator.")

    def log(self, message: str, tag: str = None):
        """Add message to results text."""
        self.results_text.config(state=tk.NORMAL)
        if tag:
            self.results_text.insert(tk.END, message + "\n", tag)
        else:
            self.results_text.insert(tk.END, message + "\n")
        self.results_text.see(tk.END)
        self.results_text.config(state=tk.DISABLED)
        self.root.update()

    def clear_log(self):
        """Clear the results text."""
        self.results_text.config(state=tk.NORMAL)
        self.results_text.delete(1.0, tk.END)
        self.results_text.config(state=tk.DISABLED)

    def update_progress(self, value: int, status: str = None):
        """Update progress bar and status."""
        self.progress['value'] = value
        if status:
            self.status_var.set(status)
        self.root.update()

    def browse_ffxi_folder(self):
        """Let user browse for FFXI installation folder."""
        folder = filedialog.askdirectory(title="Select FFXI Installation Folder")
        if folder:
            self.ffxi_install_dir = folder
            # Look for DLLs in this folder
            for dll_name in ["FFXi.dll", "FFXiMain.dll", "FFXiVersions.dll"]:
                dll_path = os.path.join(folder, dll_name)
                if os.path.exists(dll_path):
                    if dll_name == "FFXi.dll":
                        self.ffxi_dll_path = dll_path
                    elif dll_name == "FFXiMain.dll":
                        self.ffximain_dll_path = dll_path
                    elif dll_name == "FFXiVersions.dll":
                        self.ffxiversions_dll_path = dll_path

            self.log(f"\n[i] Set FFXI folder to: {folder}", "info")
            if self.ffxi_dll_path:
                self.log(f"    Found FFXi.dll: {self.ffxi_dll_path}", "info")

    def find_dlls(self) -> bool:
        """Search for FFXI DLLs in common locations."""
        self.log("\n=== Searching for FFXI DLLs ===", "header")

        search_paths = COMMON_PATHS.copy()

        # Also check registry for install path
        try:
            key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                r"SOFTWARE\WOW6432Node\PlayOnlineUS\InstallFolder")
            install_path, _ = winreg.QueryValueEx(key, "0001")
            winreg.CloseKey(key)
            if install_path and install_path not in search_paths:
                search_paths.insert(0, install_path)
                self.log(f"[i] Found registry install path: {install_path}", "info")
        except:
            pass

        # Search each path
        for search_path in search_paths:
            if not os.path.exists(search_path):
                continue

            ffxi_dll = os.path.join(search_path, "FFXi.dll")
            ffximain_dll = os.path.join(search_path, "FFXiMain.dll")
            ffxiversions_dll = os.path.join(search_path, "FFXiVersions.dll")

            if os.path.exists(ffxi_dll):
                self.ffxi_dll_path = ffxi_dll
                self.ffxi_install_dir = search_path
                self.log(f"[✓] Found FFXi.dll: {ffxi_dll}", "pass")

            if os.path.exists(ffximain_dll):
                self.ffximain_dll_path = ffximain_dll
                self.log(f"[✓] Found FFXiMain.dll: {ffximain_dll}", "pass")

            if os.path.exists(ffxiversions_dll):
                self.ffxiversions_dll_path = ffxiversions_dll
                self.log(f"[✓] Found FFXiVersions.dll: {ffxiversions_dll}", "pass")

            if self.ffxi_dll_path and self.ffximain_dll_path and self.ffxiversions_dll_path:
                break

        # Check if all found
        all_found = all([self.ffxi_dll_path, self.ffximain_dll_path, self.ffxiversions_dll_path])

        if not all_found:
            missing = []
            if not self.ffxi_dll_path:
                missing.append("FFXi.dll")
            if not self.ffximain_dll_path:
                missing.append("FFXiMain.dll")
            if not self.ffxiversions_dll_path:
                missing.append("FFXiVersions.dll")

            self.log(f"[✗] Missing DLLs: {', '.join(missing)}", "fail")
            self.log("    Use 'Browse for FFXI...' to locate your installation", "info")

            self.check_results.append({
                "name": "FFXI DLLs",
                "passed": False,
                "message": f"Missing: {', '.join(missing)}",
                "fix_func": None
            })
        else:
            self.check_results.append({
                "name": "FFXI DLLs",
                "passed": True,
                "message": "All DLLs found"
            })

        return all_found

    def check_xiloader(self) -> bool:
        """Check if xiloader.exe is in the correct location."""
        self.log("\n=== Checking xiloader.exe ===", "header")

        if not self.ffxi_install_dir:
            self.log("[✗] Cannot check - FFXI installation not found", "fail")
            return False

        xiloader_path = os.path.join(self.ffxi_install_dir, "xiloader.exe")

        if os.path.exists(xiloader_path):
            self.log(f"[✓] xiloader.exe found: {xiloader_path}", "pass")
            self.check_results.append({
                "name": "xiloader.exe location",
                "passed": True,
                "message": "Found in correct location"
            })
            return True
        else:
            # Search for xiloader in common locations
            found_xiloader = None
            parent_dir = os.path.dirname(self.ffxi_install_dir)
            search_locations = [
                parent_dir,
                os.path.join(parent_dir, "landsandboat"),
                os.path.dirname(parent_dir),
                r"C:\FFXI",
                r"A:\FFXI",
            ]

            for loc in search_locations:
                if os.path.exists(loc):
                    potential = os.path.join(loc, "xiloader.exe")
                    if os.path.exists(potential):
                        found_xiloader = potential
                        break

            if found_xiloader:
                self.log(f"[✗] xiloader.exe found in wrong location: {found_xiloader}", "fail")
                self.log(f"    Should be at: {xiloader_path}", "info")

                self.check_results.append({
                    "name": "xiloader.exe location",
                    "passed": False,
                    "message": f"Found at {found_xiloader}, should be at {xiloader_path}",
                    "fix_func": lambda: self.fix_xiloader_location(found_xiloader, xiloader_path)
                })
            else:
                self.log("[✗] xiloader.exe not found", "fail")
                self.log("    Download from: https://github.com/LandSandBoat/xiloader/releases", "info")

                self.check_results.append({
                    "name": "xiloader.exe location",
                    "passed": False,
                    "message": "xiloader.exe not found anywhere",
                    "fix_func": None
                })

            return False

    def fix_xiloader_location(self, source: str, dest: str) -> bool:
        """Move xiloader.exe to correct location."""
        try:
            shutil.copy2(source, dest)
            self.log(f"[✓] Copied xiloader.exe to {dest}", "pass")
            return True
        except Exception as e:
            self.log(f"[✗] Failed to copy xiloader.exe: {e}", "fail")
            return False

    def get_registry_value(self, key_path: str, value_name: str = None) -> Optional[str]:
        """Get a registry value."""
        try:
            key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key_path)
            if value_name:
                value, _ = winreg.QueryValueEx(key, value_name)
            else:
                value, _ = winreg.QueryValueEx(key, "")
            winreg.CloseKey(key)
            return value
        except:
            return None

    def set_registry_value(self, key_path: str, value_name: str, value: str,
                          value_type: int = winreg.REG_SZ) -> bool:
        """Set a registry value."""
        try:
            key = winreg.CreateKeyEx(winreg.HKEY_LOCAL_MACHINE, key_path,
                                    0, winreg.KEY_SET_VALUE | winreg.KEY_WOW64_32KEY)
            if value_name:
                winreg.SetValueEx(key, value_name, 0, value_type, value)
            else:
                winreg.SetValueEx(key, "", 0, value_type, value)
            winreg.CloseKey(key)
            return True
        except Exception as e:
            self.log(f"    Registry error: {e}", "fail")
            return False

    def check_com_registration(self, clsid: str, dll_name: str,
                               expected_path: str) -> Tuple[bool, Optional[str]]:
        """Check a COM registration and return (passed, current_path)."""
        key_path = f"SOFTWARE\\WOW6432Node\\Classes\\CLSID\\{clsid}\\InprocServer32"
        current_path = self.get_registry_value(key_path)

        if current_path is None:
            return False, None

        # Normalize paths for comparison
        if current_path and expected_path:
            current_norm = os.path.normpath(current_path.lower())
            expected_norm = os.path.normpath(expected_path.lower())
            return current_norm == expected_norm, current_path

        return False, current_path

    def check_registry_paths(self) -> bool:
        """Check all registry COM paths point to actual files."""
        self.log("\n=== Checking Registry COM Paths ===", "header")

        all_passed = True

        # Check FFXi.dll
        if self.ffxi_dll_path:
            passed, current = self.check_com_registration(CLSID_FFXI, "FFXi.dll",
                                                          self.ffxi_dll_path)
            if passed:
                self.log(f"[✓] FFXi.dll COM path correct: {current}", "pass")
            else:
                all_passed = False
                if current:
                    self.log(f"[✗] FFXi.dll COM path wrong: {current}", "fail")
                    self.log(f"    Should be: {self.ffxi_dll_path}", "info")
                else:
                    self.log("[✗] FFXi.dll COM not registered", "fail")

                self.check_results.append({
                    "name": "FFXi.dll COM registration",
                    "passed": False,
                    "message": f"Current: {current}, Expected: {self.ffxi_dll_path}",
                    "fix_func": lambda: self.fix_com_registration(CLSID_FFXI, self.ffxi_dll_path)
                })

        # Check FFXiMain.dll
        if self.ffximain_dll_path:
            passed, current = self.check_com_registration(CLSID_FFXIMAIN, "FFXiMain.dll",
                                                          self.ffximain_dll_path)
            if passed:
                self.log(f"[✓] FFXiMain.dll COM path correct: {current}", "pass")
            else:
                all_passed = False
                if current:
                    self.log(f"[✗] FFXiMain.dll COM path wrong: {current}", "fail")
                    self.log(f"    Should be: {self.ffximain_dll_path}", "info")
                else:
                    self.log("[✗] FFXiMain.dll COM not registered", "fail")

                self.check_results.append({
                    "name": "FFXiMain.dll COM registration",
                    "passed": False,
                    "message": f"Current: {current}, Expected: {self.ffximain_dll_path}",
                    "fix_func": lambda: self.fix_com_registration(CLSID_FFXIMAIN,
                                                                  self.ffximain_dll_path)
                })

        # Check FFXiVersions.dll
        if self.ffxiversions_dll_path:
            passed, current = self.check_com_registration(CLSID_FFXIVERSIONS, "FFXiVersions.dll",
                                                          self.ffxiversions_dll_path)
            if passed:
                self.log(f"[✓] FFXiVersions.dll COM path correct: {current}", "pass")
            else:
                all_passed = False
                if current:
                    self.log(f"[✗] FFXiVersions.dll COM path wrong: {current}", "fail")
                    self.log(f"    Should be: {self.ffxiversions_dll_path}", "info")
                else:
                    self.log("[✗] FFXiVersions.dll COM not registered", "fail")

                self.check_results.append({
                    "name": "FFXiVersions.dll COM registration",
                    "passed": False,
                    "message": f"Current: {current}, Expected: {self.ffxiversions_dll_path}",
                    "fix_func": lambda: self.fix_com_registration(CLSID_FFXIVERSIONS,
                                                                  self.ffxiversions_dll_path)
                })

        if all_passed:
            self.check_results.append({
                "name": "COM registrations",
                "passed": True,
                "message": "All COM paths correct"
            })

        return all_passed

    def fix_com_registration(self, clsid: str, dll_path: str) -> bool:
        """Fix a COM registration path."""
        key_path = f"SOFTWARE\\WOW6432Node\\Classes\\CLSID\\{clsid}\\InprocServer32"

        success = self.set_registry_value(key_path, None, dll_path)
        if success:
            self.log(f"[✓] Fixed COM path for {clsid}", "pass")
            # Also ensure ThreadingModel is set
            self.set_registry_value(key_path, "ThreadingModel", "Apartment")
        return success

    def check_threading_model(self) -> bool:
        """Check ThreadingModel = 'Apartment' on FFXi.dll registration."""
        self.log("\n=== Checking ThreadingModel ===", "header")

        key_path = f"SOFTWARE\\WOW6432Node\\Classes\\CLSID\\{CLSID_FFXI}\\InprocServer32"
        threading_model = self.get_registry_value(key_path, "ThreadingModel")

        if threading_model == "Apartment":
            self.log("[✓] ThreadingModel = 'Apartment' (correct)", "pass")
            self.check_results.append({
                "name": "ThreadingModel",
                "passed": True,
                "message": "Set to 'Apartment'"
            })
            return True
        else:
            if threading_model:
                self.log(f"[✗] ThreadingModel = '{threading_model}' (should be 'Apartment')", "fail")
            else:
                self.log("[✗] ThreadingModel is MISSING (CRITICAL!)", "fail")

            self.log("    This is the most common cause of 'xiloader connects then closes'", "warn")

            self.check_results.append({
                "name": "ThreadingModel",
                "passed": False,
                "message": f"Current: {threading_model}, Required: 'Apartment'",
                "fix_func": self.fix_threading_model
            })
            return False

    def fix_threading_model(self) -> bool:
        """Add ThreadingModel = 'Apartment' to FFXi.dll registration."""
        key_path = f"SOFTWARE\\WOW6432Node\\Classes\\CLSID\\{CLSID_FFXI}\\InprocServer32"
        success = self.set_registry_value(key_path, "ThreadingModel", "Apartment")
        if success:
            self.log("[✓] Set ThreadingModel = 'Apartment'", "pass")
        return success

    def check_typelib_paths(self) -> bool:
        """Check TypeLib registry paths are correct."""
        self.log("\n=== Checking TypeLib Paths ===", "header")

        all_passed = True
        typelibs = [
            (TYPELIB_FFXI, "FFXi.dll", self.ffxi_dll_path),
            (TYPELIB_FFXIMAIN, "FFXiMain.dll", self.ffximain_dll_path),
            (TYPELIB_FFXIVERSIONS, "FFXiVersions.dll", self.ffxiversions_dll_path),
        ]

        for typelib_guid, dll_name, expected_path in typelibs:
            if not expected_path:
                continue

            # TypeLibs are under 1.0\0\win32
            key_path = f"SOFTWARE\\WOW6432Node\\Classes\\TypeLib\\{typelib_guid}\\1.0\\0\\win32"
            current_path = self.get_registry_value(key_path)

            if current_path:
                current_norm = os.path.normpath(current_path.lower())
                expected_norm = os.path.normpath(expected_path.lower())

                if current_norm == expected_norm:
                    self.log(f"[✓] {dll_name} TypeLib correct", "pass")
                else:
                    all_passed = False
                    self.log(f"[✗] {dll_name} TypeLib wrong: {current_path}", "fail")
                    self.log(f"    Should be: {expected_path}", "info")

                    # Capture values for lambda
                    tl_guid = typelib_guid
                    exp_path = expected_path
                    self.check_results.append({
                        "name": f"{dll_name} TypeLib",
                        "passed": False,
                        "message": f"Current: {current_path}, Expected: {expected_path}",
                        "fix_func": lambda g=tl_guid, p=exp_path: self.fix_typelib(g, p)
                    })
            else:
                self.log(f"[!] {dll_name} TypeLib not found (may be OK)", "warn")

        if all_passed:
            self.check_results.append({
                "name": "TypeLib paths",
                "passed": True,
                "message": "All TypeLib paths correct"
            })

        return all_passed

    def fix_typelib(self, typelib_guid: str, dll_path: str) -> bool:
        """Fix a TypeLib registry path."""
        key_path = f"SOFTWARE\\WOW6432Node\\Classes\\TypeLib\\{typelib_guid}\\1.0\\0\\win32"
        success = self.set_registry_value(key_path, None, dll_path)
        if success:
            self.log(f"[✓] Fixed TypeLib path for {typelib_guid}", "pass")
        return success

    def check_directplay(self) -> bool:
        """Check if DirectPlay Windows feature is enabled."""
        self.log("\n=== Checking DirectPlay ===", "header")

        try:
            result = subprocess.run(
                ["powershell.exe", "-NoProfile", "-Command",
                 "(Get-WindowsOptionalFeature -Online -FeatureName DirectPlay).State"],
                capture_output=True, text=True, timeout=30
            )

            state = result.stdout.strip()

            if state == "Enabled":
                self.log("[✓] DirectPlay is enabled", "pass")
                self.check_results.append({
                    "name": "DirectPlay",
                    "passed": True,
                    "message": "Enabled"
                })
                return True
            else:
                self.log(f"[✗] DirectPlay is {state or 'not enabled'}", "fail")
                self.log("    DirectPlay is required for FFXI to run", "info")

                self.check_results.append({
                    "name": "DirectPlay",
                    "passed": False,
                    "message": f"State: {state}",
                    "fix_func": self.fix_directplay
                })
                return False
        except Exception as e:
            self.log(f"[!] Could not check DirectPlay: {e}", "warn")
            return True  # Assume OK if can't check

    def fix_directplay(self) -> bool:
        """Enable DirectPlay Windows feature."""
        self.log("[i] Enabling DirectPlay (this may take a moment)...", "info")

        try:
            result = subprocess.run(
                ["powershell.exe", "-NoProfile", "-Command",
                 "Enable-WindowsOptionalFeature -Online -FeatureName DirectPlay -NoRestart"],
                capture_output=True, text=True, timeout=120
            )

            if result.returncode == 0:
                self.log("[✓] DirectPlay enabled successfully", "pass")
                self.log("    A restart may be required", "info")
                return True
            else:
                self.log(f"[✗] Failed to enable DirectPlay: {result.stderr}", "fail")
                return False
        except Exception as e:
            self.log(f"[✗] Error enabling DirectPlay: {e}", "fail")
            return False

    def check_vcpp_runtime(self) -> bool:
        """Check if VC++ 2022 x86 runtime is installed."""
        self.log("\n=== Checking VC++ 2022 Runtime (x86) ===", "header")

        # Check registry for VC++ Redistributable
        vcpp_keys = [
            r"SOFTWARE\WOW6432Node\Microsoft\VisualStudio\14.0\VC\Runtimes\x86",
            r"SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x86",
        ]

        for key_path in vcpp_keys:
            try:
                key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key_path)
                installed, _ = winreg.QueryValueEx(key, "Installed")
                major, _ = winreg.QueryValueEx(key, "Major")
                minor, _ = winreg.QueryValueEx(key, "Minor")
                winreg.CloseKey(key)

                if installed == 1:
                    self.log(f"[✓] VC++ Runtime installed (version {major}.{minor})", "pass")
                    self.check_results.append({
                        "name": "VC++ Runtime",
                        "passed": True,
                        "message": f"Version {major}.{minor} installed"
                    })
                    return True
            except:
                continue

        self.log("[✗] VC++ 2022 x86 Runtime not found", "fail")
        self.log(f"    Download from: {VCPP_DOWNLOAD_URL}", "info")

        self.check_results.append({
            "name": "VC++ Runtime",
            "passed": False,
            "message": "Not installed",
            "fix_func": self.fix_vcpp_runtime
        })
        return False

    def fix_vcpp_runtime(self) -> bool:
        """Open browser to VC++ runtime download page."""
        self.log("[i] Opening VC++ Runtime download page...", "info")
        webbrowser.open(VCPP_DOWNLOAD_URL)
        self.log("[i] Please download and install the runtime, then re-run diagnostics", "info")
        return True

    def check_mariadb(self) -> bool:
        """Check if MariaDB service exists and is running."""
        self.log("\n=== Checking MariaDB Service ===", "header")

        try:
            result = subprocess.run(
                ["powershell.exe", "-NoProfile", "-Command",
                 "Get-Service -Name 'MariaDB' -ErrorAction SilentlyContinue | "
                 "Select-Object -ExpandProperty Status"],
                capture_output=True, text=True, timeout=10
            )

            status = result.stdout.strip()

            if status == "Running":
                self.log("[✓] MariaDB service is running", "pass")
                self.check_results.append({
                    "name": "MariaDB",
                    "passed": True,
                    "message": "Running"
                })
                return True
            elif status:
                self.log(f"[!] MariaDB service exists but status: {status}", "warn")
                self.check_results.append({
                    "name": "MariaDB",
                    "passed": False,
                    "message": f"Status: {status}",
                    "fix_func": self.fix_mariadb
                })
                return False
            else:
                # Try MySQL service name as fallback
                result2 = subprocess.run(
                    ["powershell.exe", "-NoProfile", "-Command",
                     "Get-Service -Name 'MySQL*' -ErrorAction SilentlyContinue | "
                     "Select-Object -First 1 -ExpandProperty Status"],
                    capture_output=True, text=True, timeout=10
                )

                status2 = result2.stdout.strip()
                if status2 == "Running":
                    self.log("[✓] MySQL-compatible service is running", "pass")
                    self.check_results.append({
                        "name": "MariaDB/MySQL",
                        "passed": True,
                        "message": "Running"
                    })
                    return True

                self.log("[✗] MariaDB/MySQL service not found", "fail")
                self.log("    Install MariaDB from: https://mariadb.org/download/", "info")
                self.check_results.append({
                    "name": "MariaDB",
                    "passed": False,
                    "message": "Not installed",
                    "fix_func": None
                })
                return False
        except Exception as e:
            self.log(f"[!] Could not check MariaDB: {e}", "warn")
            return True

    def fix_mariadb(self) -> bool:
        """Start MariaDB service."""
        try:
            result = subprocess.run(
                ["powershell.exe", "-NoProfile", "-Command",
                 "Start-Service -Name 'MariaDB'"],
                capture_output=True, text=True, timeout=30
            )

            if result.returncode == 0:
                self.log("[✓] MariaDB service started", "pass")
                return True
            else:
                self.log(f"[✗] Failed to start MariaDB: {result.stderr}", "fail")
                return False
        except Exception as e:
            self.log(f"[✗] Error starting MariaDB: {e}", "fail")
            return False

    def find_landsandboat_dir(self) -> Optional[str]:
        """Find the LandSandBoat server directory."""
        if not self.ffxi_install_dir:
            return None

        # Common locations relative to FFXI install
        parent = os.path.dirname(self.ffxi_install_dir)
        search_paths = [
            os.path.join(parent, "landsandboat"),
            os.path.join(os.path.dirname(parent), "landsandboat"),
            os.path.join(parent, "server"),
            r"C:\FFXI\landsandboat",
            r"A:\FFXI\landsandboat",
        ]

        for path in search_paths:
            if os.path.exists(path) and os.path.isdir(path):
                settings_dir = os.path.join(path, "settings")
                if os.path.exists(settings_dir):
                    return path

        return None

    def check_settings_files(self) -> bool:
        """Check if LandSandBoat settings files exist."""
        self.log("\n=== Checking LandSandBoat Settings ===", "header")

        self.landsandboat_dir = self.find_landsandboat_dir()

        if not self.landsandboat_dir:
            self.log("[!] LandSandBoat directory not found", "warn")
            self.log("    This check is only relevant for server operators", "info")
            return True  # Not a fatal issue

        self.log(f"[i] Found LandSandBoat at: {self.landsandboat_dir}", "info")

        settings_dir = os.path.join(self.landsandboat_dir, "settings")
        required_files = ["main.lua", "map.lua", "login.lua", "network.lua"]
        default_files = ["default/main.lua", "default/map.lua", "default/login.lua",
                        "default/network.lua"]

        all_present = True
        missing_files = []

        for req_file in required_files:
            file_path = os.path.join(settings_dir, req_file)
            if os.path.exists(file_path):
                self.log(f"[✓] {req_file} exists", "pass")
            else:
                all_present = False
                missing_files.append(req_file)
                self.log(f"[✗] {req_file} is missing", "fail")

        if all_present:
            self.check_results.append({
                "name": "Settings files",
                "passed": True,
                "message": "All settings files present"
            })
        else:
            # Check if defaults exist
            defaults_available = all(
                os.path.exists(os.path.join(settings_dir, df))
                for df in default_files
            )

            self.check_results.append({
                "name": "Settings files",
                "passed": False,
                "message": f"Missing: {', '.join(missing_files)}",
                "fix_func": lambda: self.fix_settings_files(settings_dir, missing_files)
                           if defaults_available else None
            })

        return all_present

    def fix_settings_files(self, settings_dir: str, missing_files: List[str]) -> bool:
        """Copy default settings files if missing."""
        success = True

        for missing in missing_files:
            default_path = os.path.join(settings_dir, "default", missing)
            dest_path = os.path.join(settings_dir, missing)

            if os.path.exists(default_path):
                try:
                    shutil.copy2(default_path, dest_path)
                    self.log(f"[✓] Copied default {missing}", "pass")
                except Exception as e:
                    self.log(f"[✗] Failed to copy {missing}: {e}", "fail")
                    success = False
            else:
                self.log(f"[✗] Default {missing} not found", "fail")
                success = False

        return success

    def check_playonline_registry(self) -> bool:
        """Check PlayOnline registry paths."""
        self.log("\n=== Checking PlayOnline Registry ===", "header")

        if not self.ffxi_install_dir:
            self.log("[!] Cannot check - FFXI installation not found", "warn")
            return True

        key_path = r"SOFTWARE\WOW6432Node\PlayOnlineUS\InstallFolder"

        try:
            key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key_path)
            install_folder, _ = winreg.QueryValueEx(key, "0001")
            winreg.CloseKey(key)

            install_norm = os.path.normpath(install_folder.lower())
            expected_norm = os.path.normpath(self.ffxi_install_dir.lower())

            if install_norm == expected_norm:
                self.log(f"[✓] InstallFolder correct: {install_folder}", "pass")
                self.check_results.append({
                    "name": "PlayOnline InstallFolder",
                    "passed": True,
                    "message": "Correct"
                })
                return True
            else:
                self.log(f"[✗] InstallFolder wrong: {install_folder}", "fail")
                self.log(f"    Should be: {self.ffxi_install_dir}", "info")

                self.check_results.append({
                    "name": "PlayOnline InstallFolder",
                    "passed": False,
                    "message": f"Current: {install_folder}, Expected: {self.ffxi_install_dir}",
                    "fix_func": lambda: self.fix_playonline_registry()
                })
                return False
        except Exception as e:
            self.log(f"[!] Could not check PlayOnline registry: {e}", "warn")
            return True

    def fix_playonline_registry(self) -> bool:
        """Fix PlayOnline InstallFolder registry."""
        key_path = r"SOFTWARE\WOW6432Node\PlayOnlineUS\InstallFolder"
        success = self.set_registry_value(key_path, "0001", self.ffxi_install_dir)
        if success:
            self.log(f"[✓] Fixed InstallFolder to {self.ffxi_install_dir}", "pass")
        return success

    def run_diagnostics(self):
        """Run all diagnostic checks."""
        self.clear_log()
        self.check_results = []
        self.run_btn.config(state=tk.DISABLED)
        self.fix_all_btn.config(state=tk.DISABLED)

        self.log("╔════════════════════════════════════════════════════════════╗", "header")
        self.log("║     FFXI LandSandBoat Troubleshooter - Diagnostic Report   ║", "header")
        self.log("╚════════════════════════════════════════════════════════════╝", "header")

        checks = [
            (10, "Finding FFXI DLLs...", self.find_dlls),
            (20, "Checking xiloader...", self.check_xiloader),
            (30, "Checking COM registrations...", self.check_registry_paths),
            (40, "Checking ThreadingModel...", self.check_threading_model),
            (50, "Checking TypeLib paths...", self.check_typelib_paths),
            (60, "Checking PlayOnline registry...", self.check_playonline_registry),
            (70, "Checking DirectPlay...", self.check_directplay),
            (80, "Checking VC++ Runtime...", self.check_vcpp_runtime),
            (90, "Checking MariaDB...", self.check_mariadb),
            (100, "Checking settings files...", self.check_settings_files),
        ]

        for progress, status, check_func in checks:
            self.update_progress(progress, status)
            try:
                check_func()
            except Exception as e:
                self.log(f"[!] Error during check: {e}", "warn")

        self.update_progress(100, "Diagnostics complete")

        # Summary
        self.log("\n" + "=" * 60, "header")
        self.log("SUMMARY", "header")
        self.log("=" * 60, "header")

        passed = sum(1 for r in self.check_results if r.get("passed", False))
        failed = sum(1 for r in self.check_results if not r.get("passed", True))
        fixable = sum(1 for r in self.check_results
                     if not r.get("passed", True) and r.get("fix_func"))

        self.log(f"\nTotal checks: {len(self.check_results)}", "info")
        self.log(f"Passed: {passed}", "pass")
        self.log(f"Failed: {failed}", "fail" if failed > 0 else "pass")
        self.log(f"Auto-fixable: {fixable}", "info")

        if failed > 0:
            self.log("\nFailed checks:", "fail")
            for result in self.check_results:
                if not result.get("passed", True):
                    fix_status = " [CAN FIX]" if result.get("fix_func") else " [MANUAL]"
                    self.log(f"  • {result['name']}{fix_status}: {result['message']}", "fail")

        if fixable > 0:
            self.log(f"\nClick 'Fix All Issues' to attempt automatic repairs.", "info")
            self.fix_all_btn.config(state=tk.NORMAL)
        elif failed == 0:
            self.log("\n✓ All checks passed! Your installation looks good.", "pass")

        self.run_btn.config(state=tk.NORMAL)

    def fix_all_issues(self):
        """Attempt to fix all auto-fixable issues."""
        fixable = [r for r in self.check_results
                  if not r.get("passed", True) and r.get("fix_func")]

        if not fixable:
            messagebox.showinfo("No Fixes Needed", "No auto-fixable issues found.")
            return

        if not messagebox.askyesno("Confirm Fixes",
                                   f"Attempt to fix {len(fixable)} issue(s)?\n\n"
                                   "This will modify registry settings and possibly copy files."):
            return

        self.log("\n" + "=" * 60, "header")
        self.log("APPLYING FIXES", "header")
        self.log("=" * 60, "header")

        fixed = 0
        for result in fixable:
            self.log(f"\nFixing: {result['name']}...", "info")
            try:
                if result["fix_func"]():
                    fixed += 1
            except Exception as e:
                self.log(f"[✗] Error: {e}", "fail")

        self.log(f"\n{fixed}/{len(fixable)} issues fixed.", "info")

        if fixed > 0:
            self.log("\nRe-running diagnostics to verify fixes...", "info")
            self.root.after(1000, self.run_diagnostics)

    def export_log(self):
        """Export diagnostic log to file."""
        filename = filedialog.asksaveasfilename(
            defaultextension=".txt",
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
            initialfilename="ffxi_diagnostic_report.txt"
        )

        if filename:
            try:
                with open(filename, "w") as f:
                    f.write(self.results_text.get(1.0, tk.END))
                messagebox.showinfo("Export Complete", f"Log saved to:\n{filename}")
            except Exception as e:
                messagebox.showerror("Export Error", f"Failed to save log: {e}")


def main():
    root = tk.Tk()
    app = FFXITroubleshooter(root)
    root.mainloop()


if __name__ == "__main__":
    main()
