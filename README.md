# Vanadiel Unlocked v2

Offline solo **Final Fantasy XI** private server kit for [LandSandBoat](https://github.com/LandSandBoat/server), engineered with upstream-safe Lua overrides, a native LandSandBoat SoloBoost Lua module, structured Windows diagnostics, and **2027 CNSA 2.0 ML-DSA-87 + SHA-384** supply-chain manifest integrity.

No subscription required. Runs locally on `127.0.0.1` once the Square Enix FFXI client, MariaDB, and LandSandBoat server binaries are in place.

---

## Architecture

v2 replaces the legacy 2,285-line monolithic GUI scripts with a modular, typed Python package (`vanadiel/`):

```text
vanadielunlocked/
├── vanadiel/
│   ├── config.py          # Typed SoloPreset / SoloBoostConfig / InstallConfig + JSON I/O
│   ├── landsandboat.py    # Git repo validation/clone, key-level Lua overrides, solo_boost.lua module, dbtool scripts
│   ├── registry.py        # Windows WOW6432Node FFXI COM CLSIDs, ThreadingModel=Apartment, dry-run & quoted UAC
│   ├── preflight.py       # Structured CheckResult diagnostics (OS, Admin, VC++ x86, DirectPlay, MariaDB, Git, DLLs, ports, PQC)
│   ├── launcher.py        # Quoted batch launchers with TCP port health-wait loops (no blind sleeps or wmic)
│   ├── pqc_manifest.py    # FIPS 204 ML-DSA-87 + SHA-384 manifest signer and verifier (kit-manifest.pqc.json)
│   ├── cli.py             # CLI: preflight, install, verify-manifest, troubleshoot, gui
│   └── gui.py             # Dark-themed, 100% thread-safe Tkinter GUI (queue.Queue + root.after)
├── installer/
│   ├── setup.py           # Thin wrapper -> vanadiel.gui (installer tab) / vanadiel.cli
│   ├── troubleshooter.py  # Thin wrapper -> vanadiel.gui (diagnostics tab) / vanadiel.cli
│   ├── config_template.json
│   └── requirements.txt
├── scripts/               # Standalone Windows batch launchers & fix_registry.ps1
├── docs/                  # QUICKSTART, CUSTOMIZATION, TRUSTS, TROUBLESHOOTING
└── tests/
    └── test_vanadiel.py   # Headless install, ML-DSA-87 tamper tests, CLI subprocess E2E
```

### Key Engineering Improvements Over v1

- **Upstream-safe Lua overrides**: Writes targeted key assignments to `settings/map.lua`, `settings/main.lua`, and `settings/network.lua` instead of clobbering 700 lines of stale upstream defaults.
- **Native LandSandBoat Lua Module**: Generates `modules/custom/lua/solo_boost.lua` using `Module:new('solo_boost')` and `m:addOverride('xi.player.onGameIn', ...)` registered in `modules/init.txt`, with a per-player local-var guard so buffs never stack on zoning. Upstream `scripts/globals/player.lua` is never modified.
- **Honest per-step status**: Every installation step reports `DONE`, `SKIPPED`, `ACTION_REQUIRED`, or `FAILED`. The installer never claims `"READY"` if FFXI client DLLs or compiled LandSandBoat binaries are absent.
- **Health-checked launchers**: `launch_server.bat` and `Play_FFXI.bat` quote all paths containing spaces and poll real TCP ports (`3306`, `54231`, `54002`) instead of sleeping blindly with `timeout /t 2`. `backup_character.bat` uses PowerShell timestamps instead of removed `wmic`.
- **Thread-safe GUI**: Background operations run on worker threads that only enqueue typed events onto `queue.Queue`; the Tk main thread drains events via `root.after(50, ...)` with zero cross-thread widget calls.

---

## Solo Balance Presets

| Preset | XP Rate | Mob HP / Stats | Drop Rate | Starting Gil | All Jobs / Maps / Trusts | SoloBoost |
| --- | --- | --- | --- | --- | --- | --- |
| `solo-relaxed` *(default)* | `4.0x` | `0.25x` (4x weaker) | `2.0x` | `100,000` | Unlocked | Enabled (`+200%` HP/MP, `+50` stats, `+200` ACC/ATT/DEF, `100` Regen/Refresh) |
| `solo-balanced` | `2.0x` | `0.5x` (2x weaker) | `1.5x` | `50,000` | Unlocked | Enabled (`+100%` HP/MP, `+25` stats, `+100` ACC/ATT/DEF, `40` Regen/Refresh) |
| `story-tour` | `8.0x` | `0.25x` (4x weaker) | `3.0x` | `1,000,000` | Unlocked | Enabled (`+300%` HP/MP, `+75` stats, `+300` ACC/ATT/DEF, `150` Regen/Refresh) |
| `retail-plus` | `1.0x` | `1.0x` (retail) | `1.0x` | `10,000` | Retail quests | Disabled |

---

## 2027 CNSA 2.0 Manifest Integrity (ML-DSA-87 + SHA-384)

Every kit installation generates `kit-manifest.pqc.json` covering all emitted Lua setting overrides, `modules/custom/lua/solo_boost.lua`, `modules/init.txt`, database bootstrap scripts, launchers, and `vanadiel_config.json`:

- **File digests**: `SHA-384` + exact byte length per file.
- **Signature**: NIST **FIPS 204 ML-DSA-87** (CNSA 2.0) via `cryptography.hazmat.primitives.asymmetric.mldsa` (`2592`-byte public key, `4627`-byte signature) over a domain-separated (`vanadiel-unlocked:kit-manifest:v2\0`) canonical JSON payload.
- **Verification**: `verify-manifest` validates the ML-DSA-87 signature, optional pinned public key, path traversal safety, and every file's SHA-384 digest and size. Any 1-byte edit to a Lua file or signature fails verification with exit code `1`.

---

## Quickstart

### Prerequisites

- Python 3.11+ (`pip install -r installer/requirements.txt`)
- Windows 10/11 (64-bit) for FFXI client execution and HKLM COM registration
- [MariaDB](https://mariadb.org/download/) 10.11+ / 11.x
- [Final Fantasy XI Client](https://www.playonline.com/ff11us/download/) + [xiloader](https://github.com/LandSandBoat/xiloader/releases)
- [LandSandBoat](https://github.com/LandSandBoat/server) compiled server binaries (`xi_connect.exe`, `xi_world.exe`, `xi_map.exe`, `xi_search.exe`)

### CLI Usage

```powershell
# 1. Inspect system prerequisites and FFXI registry state
python -m vanadiel preflight --target C:\FFXI

# 2. Preview installation without modifying disk or registry
python -m vanadiel install --target C:\FFXI --preset solo-relaxed --dry-run

# 3. Generate overrides, SoloBoost module, launchers, DB scripts, and ML-DSA-87 manifest
#    (Add --apply-registry when running as Administrator to write HKLM COM/ThreadingModel keys)
python -m vanadiel install --target C:\FFXI --preset solo-relaxed

# 4. Verify CNSA 2.0 manifest signature & SHA-384 hashes
python -m vanadiel verify-manifest --manifest C:\FFXI\kit-manifest.pqc.json

# 5. Export structured troubleshooter diagnostics as JSON
python -m vanadiel troubleshoot --target C:\FFXI --json
```

### Desktop GUI

```powershell
# Launch unified dark-themed GUI (Setup, Diagnostics, Manifest Integrity tabs)
python -m vanadiel gui

# Backward-compatible entrypoints
python installer/setup.py
python installer/troubleshooter.py
```

---

## Critical Windows COM Registration Details

`xiloader.exe` immediately exits after `"Connected"` if `FFXi.dll` lacks `ThreadingModel = "Apartment"` under WOW6432Node COM registration (`regsvr32` does not write this value). `vanadiel/registry.py` and `scripts/fix_registry.ps1` maintain the exact required keys:

- `HKLM\SOFTWARE\WOW6432Node\Classes\CLSID\{989D790D-6236-11D4-80E9-00105A81E890}\InprocServer32` (`FFXi.dll`, `ThreadingModel = Apartment`)
- `HKLM\SOFTWARE\WOW6432Node\Classes\CLSID\{1027DC46-750D-4B1F-8834-1D25B8BEBAB8}\InprocServer32` (`FFXiMain.dll`, `ThreadingModel = Apartment`)
- `HKLM\SOFTWARE\WOW6432Node\Classes\CLSID\{E636B693-A5A7-4161-9F02-D769178DE989}\InprocServer32` (`FFXiVersions.dll`, `ThreadingModel = Apartment`)
- `HKLM\SOFTWARE\WOW6432Node\PlayOnlineUS\InstallFolder` (`0001` FFXI path, `1000` PlayOnlineViewer path)

---

## Verification

```powershell
pytest -v
```

Additional documentation:
- [docs/QUICKSTART.md](docs/QUICKSTART.md)
- [docs/CUSTOMIZATION.md](docs/CUSTOMIZATION.md)
- [docs/TRUSTS.md](docs/TRUSTS.md)
- [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md)

## Legal & License

For personal and educational use only. Final Fantasy XI is a registered trademark of Square Enix Co., Ltd. This project is not affiliated with or endorsed by Square Enix. Licensed under the [MIT License](LICENSE).
