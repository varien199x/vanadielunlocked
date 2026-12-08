"""Real LandSandBoat integration, upstream-safe Lua overrides, and SoloBoost module.

Replaces v1's monolithic static Lua clones and direct player.lua string patching with:
  1. Key-level Lua overrides (settings/map.lua, settings/main.lua, settings/network.lua)
  2. Native LandSandBoat Lua module (modules/custom/lua/solo_boost.lua + modules/init.txt)
  3. MariaDB bootstrap SQL + dbtool runner script
  4. Honest per-step reporting (DONE / SKIPPED / ACTION_REQUIRED / FAILED)
  5. CNSA 2.0 ML-DSA-87 + SHA-384 kit manifest signing
"""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Callable

from vanadiel.config import InstallConfig
from vanadiel.launcher import (
    PORT_LOGIN_AUTH,
    PORT_LOGIN_DATA,
    PORT_LOGIN_VIEW,
    PORT_MAP,
    PORT_SEARCH,
    sanitize_bat_value,
    write_launchers,
)
from vanadiel.pqc_manifest import DEFAULT_MANIFEST_FILENAME, sign_manifest
from vanadiel.registry import apply_registry_plan, build_registry_plan, is_admin

REQUIRED_FFXI_DLLS = ("FFXi.dll", "FFXiMain.dll", "FFXiVersions.dll")
REQUIRED_LSB_BINARIES = ("xi_connect.exe", "xi_world.exe", "xi_map.exe", "xi_search.exe")
SOLO_BOOST_MODULE_REL = "custom/lua/solo_boost.lua"


class StepStatus(str, Enum):
    """Explicit outcome for every installation step (never hides missing prereqs)."""

    DONE = "DONE"
    SKIPPED = "SKIPPED"
    ACTION_REQUIRED = "ACTION_REQUIRED"
    FAILED = "FAILED"


@dataclass(frozen=True)
class StepResult:
    """Result for a single installation step."""

    step: str
    status: StepStatus
    message: str
    artifacts: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "step": self.step,
            "status": self.status.value,
            "message": self.message,
            "artifacts": list(self.artifacts),
        }


@dataclass(frozen=True)
class InstallReport:
    """Aggregate report returned by install_kit()."""

    overall_status: str
    dry_run: bool
    install_path: str
    preset: str
    steps: list[StepResult]
    manifest_path: str | None = None
    public_key_sha384: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "overall_status": self.overall_status,
            "dry_run": self.dry_run,
            "install_path": self.install_path,
            "preset": self.preset,
            "manifest_path": self.manifest_path,
            "public_key_sha384": self.public_key_sha384,
            "steps": [s.to_dict() for s in self.steps],
        }


def _lua_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace("'", "\\'").replace("\n", "\\n")


def render_map_lua_override(config: InstallConfig) -> str:
    """Generate minimal, upstream-safe settings/map.lua key overrides."""
    p = config.preset
    return f"""-----------------------------------
-- Vanadiel Unlocked v2: Map Server Overrides
-- Preset: {p.name}
-- Applies targeted overrides onto LandSandBoat defaults without
-- overwriting unrelated upstream settings keys.
-----------------------------------

xi = xi or {{}}
xi.settings = xi.settings or {{}}
xi.settings.map = xi.settings.map or {{}}

local map = xi.settings.map

-- Experience & Progression
map.EXP_RATE = {p.exp_rate}
map.FAME_MULTIPLIER = 2.0
map.SKILLUP_CHANCE_MULTIPLIER = 2.0
map.SKILLUP_AMOUNT_MULTIPLIER = 2
map.ALL_JOBS_WIDESCAN = true

-- Solo Mob Tuning
map.MOB_HP_MULTIPLIER = {p.mob_hp_multiplier}
map.NM_HP_MULTIPLIER = {p.mob_hp_multiplier}
map.MOB_STAT_MULTIPLIER = {p.mob_stat_multiplier}
map.NM_STAT_MULTIPLIER = {p.mob_stat_multiplier}
map.DROP_RATE_MULTIPLIER = {p.drop_rate_multiplier}

-- Alter Ego (Trust) Tuning
map.ALTER_EGO_HP_MULTIPLIER = 2.0
map.ALTER_EGO_MP_MULTIPLIER = 2.0
map.ALTER_EGO_STAT_MULTIPLIER = 2.0

-- Quality of Life
map.BASE_SPEED = 50
map.SPEED_LIMIT = 80
map.MOUNT_SPEED = 80
map.LV_CAP_MISSION_BCNM = false
"""


def render_main_lua_override(config: InstallConfig) -> str:
    """Generate minimal, upstream-safe settings/main.lua key overrides."""
    p = config.preset
    subjob_lv = 0 if p.unlock_all_jobs else 18
    adv_job_lv = 0 if p.unlock_all_jobs else 30
    all_maps = 1 if p.unlock_all_maps else 0
    trust_quests = 0 if p.unlock_trusts_without_quests else 1
    server_name = _lua_escape(config.server_name)

    return f"""-----------------------------------
-- Vanadiel Unlocked v2: Main Server Overrides
-- Preset: {p.name}
-- Applies targeted overrides onto LandSandBoat defaults without
-- overwriting unrelated upstream settings keys.
-----------------------------------

xi = xi or {{}}
xi.settings = xi.settings or {{}}
xi.settings.main = xi.settings.main or {{}}

local main = xi.settings.main

main.SERVER_NAME = '{server_name}'
main.SERVER_MESSAGE =
    'Welcome to Vanadiel Unlocked v2 (Preset: {_lua_escape(p.name)})\\n' ..
    'Offline Solo LandSandBoat Server'

-- Enable Expansions
main.ENABLE_COP = 1
main.ENABLE_TOAU = 1
main.ENABLE_WOTG = 1
main.ENABLE_ACP = 1
main.ENABLE_AMK = 1
main.ENABLE_ASA = 1
main.ENABLE_ABYSSEA = 1
main.ENABLE_SOA = 1
main.ENABLE_ROV = 1
main.ENABLE_TVR = 1
main.ENABLE_VOIDWATCH = 1

-- Character Progression & Unlocks
main.INITIAL_LEVEL_CAP = {p.level_cap}
main.MAX_LEVEL = {p.level_cap}
main.START_GIL = {p.start_gil}
main.START_INVENTORY = 80
main.SUBJOB_QUEST_LEVEL = {subjob_lv}
main.ADVANCED_JOB_LEVEL = {adv_job_lv}
main.ALL_MAPS = {all_maps}
main.UNLOCK_OUTPOST_WARPS = 2
main.HOMEPOINT_TELEPORT = 1

-- Rates
main.EXP_RATE = {p.exp_rate}
main.BOOK_EXP_RATE = {p.exp_rate}
main.ROE_EXP_RATE = {p.exp_rate}
main.GIL_RATE = 2.0
main.BAYLD_RATE = 2.0
main.TABS_RATE = 2.0
main.SPARKS_RATE = 2.0

-- Trusts (Alter Egos)
main.ENABLE_TRUST_CASTING = 1
main.ENABLE_TRUST_QUESTS = {trust_quests}
"""


def render_network_lua_override(config: InstallConfig) -> str:
    """Generate minimal, upstream-safe settings/network.lua key overrides."""
    db = config.db
    ip = _lua_escape(config.server_ip)
    return f"""-----------------------------------
-- Vanadiel Unlocked v2: Network & Database Overrides
-- Applies targeted overrides onto LandSandBoat defaults.
-----------------------------------

xi = xi or {{}}
xi.settings = xi.settings or {{}}
xi.settings.network = xi.settings.network or {{}}

local net = xi.settings.network

-- MariaDB Connection
net.SQL_HOST = '{_lua_escape(db.host)}'
net.SQL_PORT = {db.port}
net.SQL_LOGIN = '{_lua_escape(db.username)}'
net.SQL_PASSWORD = '{_lua_escape(db.password)}'
net.SQL_DATABASE = '{_lua_escape(db.database)}'

-- Local Offline Bind Addresses & Ports
net.LOGIN_DATA_IP = '{ip}'
net.LOGIN_DATA_PORT = {PORT_LOGIN_DATA}
net.LOGIN_VIEW_IP = '{ip}'
net.LOGIN_VIEW_PORT = {PORT_LOGIN_VIEW}
net.LOGIN_AUTH_IP = '{ip}'
net.LOGIN_AUTH_PORT = {PORT_LOGIN_AUTH}
net.SEARCH_SERVER_PORT = {PORT_SEARCH}
net.MAP_PORT = {PORT_MAP}
"""


def render_solo_boost_module(config: InstallConfig) -> str:
    """Generate a real LandSandBoat Lua module using Module:new + addOverride."""
    sb = config.preset.solo_boost
    enabled_literal = "true" if sb.enabled else "false"

    return f"""-----------------------------------
-- Vanadiel Unlocked v2: SoloBoost LandSandBoat Module
-- Loaded via modules/init.txt -> custom/lua/solo_boost.lua
-- Hooks xi.player.onGameIn cleanly without mutating upstream player.lua.
-----------------------------------
require('modules/module_utils')
require('scripts/globals/player')

local m = Module:new('solo_boost')

local SOLO_BOOST_ENABLED = {enabled_literal}
local HP_MP_BOOST_PCT = {sb.hp_mp_boost_percent}
local STAT_BOOST = {sb.stat_boost}
local COMBAT_BOOST = {sb.acc_att_def_boost}
local REGEN_POWER = {sb.regen_per_tick}
local REFRESH_POWER = {sb.refresh_per_tick}

m:addOverride('xi.player.onGameIn', function(player, firstLogin, zoning)
    super(player, firstLogin, zoning)

    if not SOLO_BOOST_ENABLED then
        return
    end

    -- Guard against re-applying addMod on zone transitions
    if player:getLocalVar('vu_solo_boost_applied') == 1 then
        return
    end

    if HP_MP_BOOST_PCT > 0 then
        player:addStatusEffect(xi.effect.MAX_HP_BOOST, HP_MP_BOOST_PCT, 0, 0)
        player:addStatusEffect(xi.effect.MAX_MP_BOOST, HP_MP_BOOST_PCT, 0, 0)
    end

    if STAT_BOOST > 0 then
        player:addMod(xi.mod.STR, STAT_BOOST)
        player:addMod(xi.mod.DEX, STAT_BOOST)
        player:addMod(xi.mod.VIT, STAT_BOOST)
        player:addMod(xi.mod.AGI, STAT_BOOST)
        player:addMod(xi.mod.INT, STAT_BOOST)
        player:addMod(xi.mod.MND, STAT_BOOST)
        player:addMod(xi.mod.CHR, STAT_BOOST)
    end

    if COMBAT_BOOST > 0 then
        player:addMod(xi.mod.ACC, COMBAT_BOOST)
        player:addMod(xi.mod.ATT, COMBAT_BOOST)
        player:addMod(xi.mod.DEF, COMBAT_BOOST)
    end

    if REGEN_POWER > 0 then
        player:addStatusEffect(xi.effect.REGEN, REGEN_POWER, 0, 0)
    end

    if REFRESH_POWER > 0 then
        player:addStatusEffect(xi.effect.REFRESH, REFRESH_POWER, 0, 0)
    end

    player:setLocalVar('vu_solo_boost_applied', 1)
end)

return m
"""


def update_modules_init(init_path: Path, enabled: bool) -> Path:
    """Idempotently register (or comment out) custom/lua/solo_boost.lua in modules/init.txt."""
    init_path.parent.mkdir(parents=True, exist_ok=True)
    header = "# Vanadiel Unlocked v2 managed LandSandBoat modules"
    existing_lines: list[str] = []
    if init_path.exists():
        existing_lines = init_path.read_text(encoding="utf-8").splitlines()

    filtered: list[str] = []
    for line in existing_lines:
        stripped = line.strip().lstrip("#").strip()
        if stripped == SOLO_BOOST_MODULE_REL:
            continue
        filtered.append(line)

    if not filtered:
        filtered.append(header)

    entry = SOLO_BOOST_MODULE_REL if enabled else f"# {SOLO_BOOST_MODULE_REL}"
    filtered.append(entry)

    init_path.write_text("\n".join(filtered) + "\n", encoding="utf-8")
    return init_path


def render_bootstrap_sql(config: InstallConfig) -> str:
    """Generate MariaDB bootstrap SQL for LandSandBoat."""
    db = config.db
    return f"""-- Vanadiel Unlocked v2: MariaDB Bootstrap SQL
-- Run before LandSandBoat tools/dbtool.py update

CREATE DATABASE IF NOT EXISTS `{db.database}`
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_general_ci;

USE `{db.database}`;
"""


def render_init_database_bat(config: InstallConfig) -> str:
    """Generate MariaDB bootstrap + LandSandBoat dbtool.py runner script."""
    server_path = sanitize_bat_value(str(config.resolved_server_path))
    mariadb_bin = sanitize_bat_value(config.db.mariadb_bin)
    db_host = sanitize_bat_value(config.db.host)
    db_port = config.db.port
    db_user = sanitize_bat_value(config.db.username)
    sql_path = sanitize_bat_value(str(config.install_path / "scripts" / "bootstrap_db.sql"))

    return f"""@echo off
setlocal EnableExtensions EnableDelayedExpansion

:: ============================================================
:: Vanadiel Unlocked v2 - Database Bootstrap & dbtool Runner
:: ============================================================

set "SERVER_PATH={server_path}"
set "MARIADB_BIN={mariadb_bin}"
set "DB_HOST={db_host}"
set "DB_PORT={db_port}"
set "DB_USER={db_user}"
set "DB_PASS="
set "BOOTSTRAP_SQL={sql_path}"

set "MYSQL_CLI="
if exist "%MARIADB_BIN%\\mariadb.exe" set "MYSQL_CLI=%MARIADB_BIN%\\mariadb.exe"
if not defined MYSQL_CLI if exist "%MARIADB_BIN%\\mysql.exe" set "MYSQL_CLI=%MARIADB_BIN%\\mysql.exe"

if not defined MYSQL_CLI (
    echo [ERROR] mariadb.exe / mysql.exe not found in "%MARIADB_BIN%".
    echo         Install MariaDB or update MARIADB_BIN in this script.
    pause
    exit /b 1
)

echo [1/2] Bootstrapping MariaDB schema via "%BOOTSTRAP_SQL%"...
if defined DB_PASS set "MYSQL_PWD=%DB_PASS%"
"%MYSQL_CLI%" -h "%DB_HOST%" -P %DB_PORT% -u "%DB_USER%" < "%BOOTSTRAP_SQL%"
set "RC=%ERRORLEVEL%"
set "MYSQL_PWD="
if not "%RC%"=="0" (
    echo [ERROR] MariaDB schema bootstrap failed (exit code %RC%).
    pause
    exit /b %RC%
)

if not exist "%SERVER_PATH%\\tools\\dbtool.py" (
    echo [ACTION_REQUIRED] LandSandBoat dbtool.py not found at "%SERVER_PATH%\\tools\\dbtool.py".
    echo                   Clone LandSandBoat into "%SERVER_PATH%" and re-run this script.
    pause
    exit /b 2
)

echo [2/2] Running LandSandBoat tools\\dbtool.py update...
cd /d "%SERVER_PATH%"
python "%SERVER_PATH%\\tools\\dbtool.py" update
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" (
    echo [ERROR] dbtool.py update failed (exit code %RC%).
    pause
    exit /b %RC%
)

echo [OK] Database bootstrap and LandSandBoat migration complete.
pause
exit /b 0
"""


def _validate_git_url(url: str) -> bool:
    return url.startswith(("https://", "git://", "file://")) or Path(url).exists()


def ensure_landsandboat_repo(
    server_path: Path,
    *,
    repo_url: str,
    branch: str = "base",
    clone: bool = False,
    dry_run: bool = False,
) -> StepResult:
    """Validate an existing LandSandBoat checkout or clone it safely via git."""
    server_path = Path(server_path)
    git_dir = server_path / ".git"
    binaries_present = all((server_path / exe).is_file() for exe in REQUIRED_LSB_BINARIES)
    dbtool_present = (server_path / "tools" / "dbtool.py").is_file()

    if git_dir.exists():
        git_bin = shutil.which("git")
        if git_bin:
            proc = subprocess.run(
                [git_bin, "-C", str(server_path), "rev-parse", "--short", "HEAD"],
                capture_output=True,
                text=True,
                timeout=15,
            )
            commit = proc.stdout.strip() if proc.returncode == 0 else "unknown"
        else:
            commit = "git-unavailable"

        if binaries_present:
            return StepResult(
                step="landsandboat_repo",
                status=StepStatus.DONE,
                message=f"LandSandBoat checkout ({commit}) and server binaries verified.",
            )
        return StepResult(
            step="landsandboat_repo",
            status=StepStatus.ACTION_REQUIRED,
            message=(
                f"LandSandBoat checkout ({commit}) found at {server_path}, but compiled "
                f"server binaries ({', '.join(REQUIRED_LSB_BINARIES)}) are missing."
            ),
        )

    if binaries_present and dbtool_present:
        return StepResult(
            step="landsandboat_repo",
            status=StepStatus.DONE,
            message=f"Existing LandSandBoat installation verified at {server_path}.",
        )

    if clone:
        if not _validate_git_url(repo_url):
            return StepResult(
                step="landsandboat_repo",
                status=StepStatus.FAILED,
                message=f"Refusing invalid LandSandBoat repo URL: {repo_url}",
            )
        git_bin = shutil.which("git")
        if not git_bin:
            return StepResult(
                step="landsandboat_repo",
                status=StepStatus.ACTION_REQUIRED,
                message="Git is not installed on PATH; install Git to clone LandSandBoat.",
            )
        if dry_run:
            return StepResult(
                step="landsandboat_repo",
                status=StepStatus.SKIPPED,
                message=f"[dry-run] Would clone {repo_url} (branch {branch}) into {server_path}.",
            )
        server_path.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            git_bin,
            "clone",
            "--depth",
            "1",
            "--branch",
            branch,
            "--",
            repo_url,
            str(server_path),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        if proc.returncode != 0:
            return StepResult(
                step="landsandboat_repo",
                status=StepStatus.FAILED,
                message=f"git clone failed: {proc.stderr.strip() or proc.stdout.strip()}",
            )
        return StepResult(
            step="landsandboat_repo",
            status=StepStatus.ACTION_REQUIRED,
            message=(
                f"Cloned LandSandBoat into {server_path}. Build server binaries "
                f"({', '.join(REQUIRED_LSB_BINARIES)}) before launching."
            ),
        )

    return StepResult(
        step="landsandboat_repo",
        status=StepStatus.ACTION_REQUIRED,
        message=(
            f"LandSandBoat server binaries/checkout not present at {server_path}. "
            "Configs and SoloBoost module were staged; clone/build LandSandBoat into this folder "
            "or re-run with --clone-lsb."
        ),
    )


def install_kit(
    config: InstallConfig,
    *,
    dry_run: bool = False,
    apply_registry: bool = False,
    sign_key_seed: bytes | None = None,
    progress_cb: Callable[[int, str], None] | None = None,
) -> InstallReport:
    """Execute the full Vanadiel Unlocked v2 installation pipeline with honest step status."""
    steps: list[StepResult] = []
    managed_artifacts: list[Path] = []

    def emit(pct: int, msg: str) -> None:
        if progress_cb is not None:
            progress_cb(pct, msg)

    install_path = config.install_path
    ffxi_path = config.resolved_ffxi_path
    pol_path = config.resolved_pol_path
    server_path = config.resolved_server_path

    # 1. Directories
    emit(10, "Preparing installation directory layout...")
    if dry_run:
        steps.append(
            StepResult(
                step="directories",
                status=StepStatus.SKIPPED,
                message=f"[dry-run] Would create layout under {install_path}",
            )
        )
    else:
        for folder in (
            install_path,
            ffxi_path,
            pol_path,
            server_path / "settings",
            server_path / "modules" / "custom" / "lua",
            install_path / "scripts",
            config.backups_path,
        ):
            folder.mkdir(parents=True, exist_ok=True)
        steps.append(
            StepResult(
                step="directories",
                status=StepStatus.DONE,
                message=f"Created kit directory layout under {install_path}",
            )
        )

    # 2. FFXI Client detection
    emit(20, "Checking FFXI client DLLs and xiloader...")
    missing_dlls = [dll for dll in REQUIRED_FFXI_DLLS if not (ffxi_path / dll).is_file()]
    has_xiloader = (ffxi_path / "xiloader.exe").is_file()
    if not missing_dlls and has_xiloader:
        steps.append(
            StepResult(
                step="ffxi_client",
                status=StepStatus.DONE,
                message=f"FFXI client DLLs and xiloader.exe verified in {ffxi_path}",
            )
        )
    else:
        missing_items = list(missing_dlls)
        if not has_xiloader:
            missing_items.append("xiloader.exe")
        steps.append(
            StepResult(
                step="ffxi_client",
                status=StepStatus.ACTION_REQUIRED,
                message=(
                    f"Missing FFXI client files in {ffxi_path}: {', '.join(missing_items)}. "
                    "Install/copy FFXI client and xiloader.exe into this folder."
                ),
            )
        )

    # 3. LandSandBoat repo/binary check
    emit(35, "Checking LandSandBoat repository and binaries...")
    steps.append(
        ensure_landsandboat_repo(
            server_path,
            repo_url=config.landsandboat_repo,
            branch=config.landsandboat_branch,
            clone=config.clone_landsandboat,
            dry_run=dry_run,
        )
    )

    # 4. Upstream-safe Lua setting overrides
    emit(50, "Generating LandSandBoat Lua setting overrides...")
    settings_dir = server_path / "settings"
    lua_files = {
        settings_dir / "map.lua": render_map_lua_override(config),
        settings_dir / "main.lua": render_main_lua_override(config),
        settings_dir / "network.lua": render_network_lua_override(config),
    }
    if dry_run:
        steps.append(
            StepResult(
                step="lua_settings",
                status=StepStatus.SKIPPED,
                message=f"[dry-run] Would write {len(lua_files)} Lua override files under {settings_dir}",
                artifacts=[str(p) for p in lua_files],
            )
        )
    else:
        for path, content in lua_files.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
            managed_artifacts.append(path)
        steps.append(
            StepResult(
                step="lua_settings",
                status=StepStatus.DONE,
                message="Generated upstream-safe settings/map.lua, main.lua, and network.lua overrides.",
                artifacts=[str(p) for p in lua_files],
            )
        )

    # 5. Native LandSandBoat SoloBoost Lua module + modules/init.txt
    emit(62, "Generating LandSandBoat SoloBoost Lua module...")
    module_path = server_path / "modules" / "custom" / "lua" / "solo_boost.lua"
    init_path = server_path / "modules" / "init.txt"
    if dry_run:
        steps.append(
            StepResult(
                step="solo_boost_module",
                status=StepStatus.SKIPPED,
                message=f"[dry-run] Would write {module_path} and update {init_path}",
                artifacts=[str(module_path), str(init_path)],
            )
        )
    else:
        module_path.parent.mkdir(parents=True, exist_ok=True)
        module_path.write_text(render_solo_boost_module(config), encoding="utf-8")
        update_modules_init(init_path, enabled=config.preset.solo_boost.enabled)
        managed_artifacts.extend([module_path, init_path])
        state = "enabled" if config.preset.solo_boost.enabled else "disabled (commented in init.txt)"
        steps.append(
            StepResult(
                step="solo_boost_module",
                status=StepStatus.DONE,
                message=f"Generated LandSandBoat module solo_boost.lua ({state}).",
                artifacts=[str(module_path), str(init_path)],
            )
        )

    # 6. MariaDB bootstrap SQL + dbtool runner
    emit(74, "Generating MariaDB bootstrap SQL and dbtool runner...")
    bootstrap_sql = install_path / "scripts" / "bootstrap_db.sql"
    init_db_bat = install_path / "scripts" / "init_database.bat"
    if dry_run:
        steps.append(
            StepResult(
                step="database_scripts",
                status=StepStatus.SKIPPED,
                message=f"[dry-run] Would write {bootstrap_sql} and {init_db_bat}",
                artifacts=[str(bootstrap_sql), str(init_db_bat)],
            )
        )
    else:
        bootstrap_sql.write_text(render_bootstrap_sql(config), encoding="utf-8")
        init_db_bat.write_text(render_init_database_bat(config), encoding="utf-8", newline="\r\n")
        managed_artifacts.extend([bootstrap_sql, init_db_bat])
        steps.append(
            StepResult(
                step="database_scripts",
                status=StepStatus.DONE,
                message="Generated MariaDB bootstrap_db.sql and dbtool init_database.bat runner.",
                artifacts=[str(bootstrap_sql), str(init_db_bat)],
            )
        )

    # 7. Launchers & backup script
    emit(82, "Generating quoted launcher and backup scripts...")
    if dry_run:
        expected_launchers = [
            install_path / "launch_server.bat",
            install_path / "Play_FFXI.bat",
            install_path / "backup_character.bat",
        ]
        steps.append(
            StepResult(
                step="launchers",
                status=StepStatus.SKIPPED,
                message="[dry-run] Would generate Play_FFXI.bat, launch_server.bat, backup_character.bat",
                artifacts=[str(p) for p in expected_launchers],
            )
        )
    else:
        launcher_paths = write_launchers(config)
        managed_artifacts.extend(launcher_paths)
        steps.append(
            StepResult(
                step="launchers",
                status=StepStatus.DONE,
                message="Generated Play_FFXI.bat, launch_server.bat, and backup_character.bat.",
                artifacts=[str(p) for p in launcher_paths],
            )
        )

    # 8. Windows Registry COM / InstallFolder / Uninstall
    emit(90, "Evaluating Windows COM registry configuration...")
    reg_plan = build_registry_plan(ffxi_path, pol_path)
    if dry_run or not apply_registry:
        reason = "[dry-run]" if dry_run else "not requested (--apply-registry omitted)"
        steps.append(
            StepResult(
                step="registry",
                status=StepStatus.SKIPPED if dry_run else StepStatus.ACTION_REQUIRED,
                message=(
                    f"Registry update {reason}: {len(reg_plan)} HKLM operations planned "
                    "(COM CLSIDs + ThreadingModel=Apartment + InstallFolder + Uninstall)."
                ),
            )
        )
    elif not is_admin():
        steps.append(
            StepResult(
                step="registry",
                status=StepStatus.ACTION_REQUIRED,
                message="Administrator privileges required to apply HKLM COM registrations.",
            )
        )
    else:
        reg_results = apply_registry_plan(reg_plan, dry_run=False)
        failures = [r for r in reg_results if not r.applied]
        if failures:
            steps.append(
                StepResult(
                    step="registry",
                    status=StepStatus.FAILED,
                    message=f"{len(failures)}/{len(reg_results)} registry operations failed: {failures[0].error}",
                )
            )
        else:
            steps.append(
                StepResult(
                    step="registry",
                    status=StepStatus.DONE,
                    message=f"Applied {len(reg_results)} HKLM FFXI COM/InstallFolder/Uninstall entries.",
                )
            )

    # 9. Save config + sign CNSA 2.0 ML-DSA-87 manifest
    emit(96, "Signing CNSA 2.0 ML-DSA-87 + SHA-384 kit manifest...")
    manifest_path_str: str | None = None
    pub_fp: str | None = None
    if dry_run:
        steps.append(
            StepResult(
                step="pqc_manifest",
                status=StepStatus.SKIPPED,
                message=f"[dry-run] Would sign {install_path / DEFAULT_MANIFEST_FILENAME} with ML-DSA-87 + SHA-384",
            )
        )
    else:
        cfg_file = config.save(install_path / "vanadiel_config.json")
        managed_artifacts.append(cfg_file)
        manifest_file, manifest_doc = sign_manifest(
            install_path,
            managed_artifacts,
            seed_bytes=sign_key_seed,
        )
        manifest_path_str = str(manifest_file)
        pub_fp = manifest_doc["payload"]["public_key_sha384"]
        steps.append(
            StepResult(
                step="pqc_manifest",
                status=StepStatus.DONE,
                message=(
                    f"Signed {len(managed_artifacts)} generated kit files with ML-DSA-87 + SHA-384 "
                    f"(key {pub_fp[:16]}...)."
                ),
                artifacts=[manifest_path_str],
            )
        )

    emit(100, "Installation workflow finished.")

    statuses = {s.status for s in steps}
    if StepStatus.FAILED in statuses:
        overall = "FAILED"
    elif dry_run:
        overall = "DRY_RUN_COMPLETE"
    elif StepStatus.ACTION_REQUIRED in statuses:
        overall = "PARTIAL_ACTION_REQUIRED"
    else:
        overall = "READY"

    return InstallReport(
        overall_status=overall,
        dry_run=dry_run,
        install_path=str(install_path),
        preset=config.preset.name,
        steps=steps,
        manifest_path=manifest_path_str,
        public_key_sha384=pub_fp,
    )
