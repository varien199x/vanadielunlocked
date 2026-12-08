"""Comprehensive unit and subprocess E2E tests for Vanadiel Unlocked v2."""

from __future__ import annotations

import base64
import json
import subprocess
import sys
from pathlib import Path

import pytest

from vanadiel.config import (
    PRESETS,
    DatabaseConfig,
    InstallConfig,
    SoloBoostConfig,
    get_preset,
)
from vanadiel.landsandboat import (
    REQUIRED_FFXI_DLLS,
    REQUIRED_LSB_BINARIES,
    StepStatus,
    install_kit,
    update_modules_init,
)
from vanadiel.launcher import render_backup_character_bat, render_launch_server_bat, render_play_ffxi_bat
from vanadiel.pqc_manifest import (
    DEFAULT_MANIFEST_FILENAME,
    HASH_ALGORITHM,
    SIGNATURE_ALGORITHM,
    generate_signing_keypair,
    verify_manifest,
)
from vanadiel.preflight import CheckStatus, run_preflight
from vanadiel.registry import (
    INSTALL_FOLDER_KEY,
    UNINSTALL_FFXI_KEY,
    UNINSTALL_POL_KEY,
    apply_registry_plan,
    build_elevation_command,
    build_registry_plan,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


def _run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "vanadiel", *args],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=30,
    )


def test_config_presets_and_json_roundtrip(tmp_path: Path) -> None:
    preset = get_preset("solo-balanced")
    cfg = InstallConfig(
        install_path=tmp_path / "FFXI Kit",
        preset=preset,
        db=DatabaseConfig(database="xidb_solo", port=3307),
    )
    saved = cfg.save(tmp_path / "cfg.json")
    loaded = InstallConfig.load(saved)

    assert loaded.install_path == cfg.install_path
    assert loaded.preset == preset
    assert loaded.db.database == "xidb_solo"
    assert loaded.db.port == 3307

    with pytest.raises(KeyError):
        get_preset("nonexistent-preset")
    with pytest.raises(ValueError):
        SoloBoostConfig(stat_boost=-5).validate()


def test_headless_install_generates_overrides_module_launchers_and_pqc_manifest(
    tmp_path: Path,
) -> None:
    target = tmp_path / "FFXI Solo Kit"
    cfg = InstallConfig(install_path=target, preset=PRESETS["solo-relaxed"])

    report = install_kit(cfg, dry_run=False, apply_registry=False)

    # Honest reporting: FFXI client and LandSandBoat binaries are absent -> ACTION_REQUIRED
    assert report.overall_status == "PARTIAL_ACTION_REQUIRED"
    step_map = {s.step: s for s in report.steps}
    assert step_map["ffxi_client"].status == StepStatus.ACTION_REQUIRED
    assert step_map["landsandboat_repo"].status == StepStatus.ACTION_REQUIRED
    assert step_map["lua_settings"].status == StepStatus.DONE
    assert step_map["solo_boost_module"].status == StepStatus.DONE
    assert step_map["database_scripts"].status == StepStatus.DONE
    assert step_map["launchers"].status == StepStatus.DONE
    assert step_map["pqc_manifest"].status == StepStatus.DONE

    # Upstream-safe Lua overrides exist and are concise key-level overrides
    map_lua = (target / "landsandboat" / "settings" / "map.lua").read_text(encoding="utf-8")
    main_lua = (target / "landsandboat" / "settings" / "main.lua").read_text(encoding="utf-8")
    net_lua = (target / "landsandboat" / "settings" / "network.lua").read_text(encoding="utf-8")

    assert "map.EXP_RATE = 4.0" in map_lua
    assert "map.MOB_HP_MULTIPLIER = 0.25" in map_lua
    assert len(map_lua.splitlines()) < 60
    assert "main.START_GIL = 100000" in main_lua
    assert "main.ENABLE_TRUST_QUESTS = 0" in main_lua
    assert "net.SQL_DATABASE = 'xidb'" in net_lua
    assert "net.LOGIN_DATA_PORT = 54231" in net_lua

    # Real LandSandBoat Lua module pattern (Module:new + addOverride, NO '-- god mode' hack)
    solo_mod = (
        target / "landsandboat" / "modules" / "custom" / "lua" / "solo_boost.lua"
    ).read_text(encoding="utf-8")
    init_txt = (target / "landsandboat" / "modules" / "init.txt").read_text(encoding="utf-8")

    assert "require('modules/module_utils')" in solo_mod
    assert "Module:new('solo_boost')" in solo_mod
    assert "m:addOverride('xi.player.onGameIn'" in solo_mod
    assert "super(player, firstLogin, zoning)" in solo_mod
    assert "vu_solo_boost_applied" in solo_mod
    assert "-- god mode" not in solo_mod
    assert "custom/lua/solo_boost.lua" in init_txt.splitlines()

    # MariaDB bootstrap SQL + dbtool.py runner
    bootstrap_sql = (target / "scripts" / "bootstrap_db.sql").read_text(encoding="utf-8")
    init_db_bat = (target / "scripts" / "init_database.bat").read_text(encoding="utf-8")
    assert "CREATE DATABASE IF NOT EXISTS `xidb`" in bootstrap_sql
    assert "dbtool.py" in init_db_bat

    # Launchers exist and verify signed manifest
    manifest_file = target / DEFAULT_MANIFEST_FILENAME
    assert manifest_file.is_file()
    manifest_doc = json.loads(manifest_file.read_text(encoding="utf-8"))
    assert manifest_doc["payload"]["algorithm"] == SIGNATURE_ALGORITHM == "ML-DSA-87"
    assert manifest_doc["payload"]["hash_algorithm"] == HASH_ALGORITHM == "SHA-384"

    # Exact FIPS 204 ML-DSA-87 raw sizes
    pub_bytes = base64.b64decode(manifest_doc["payload"]["public_key_b64"])
    sig_bytes = base64.b64decode(manifest_doc["signature_b64"])
    assert len(pub_bytes) == 2592
    assert len(sig_bytes) == 4627

    ver = verify_manifest(manifest_file, root_dir=target)
    assert ver.valid is True
    assert ver.signature_valid is True
    assert len(ver.checked_files) >= 10


def test_install_detects_present_client_and_server_binaries(tmp_path: Path) -> None:
    target = tmp_path / "CompleteKit"
    ffxi_dir = target / "FINAL FANTASY XI"
    lsb_dir = target / "landsandboat"
    ffxi_dir.mkdir(parents=True)
    (lsb_dir / "tools").mkdir(parents=True)

    for dll in (*REQUIRED_FFXI_DLLS, "xiloader.exe"):
        (ffxi_dir / dll).write_bytes(b"stub-binary")
    for exe in REQUIRED_LSB_BINARIES:
        (lsb_dir / exe).write_bytes(b"stub-server")
    (lsb_dir / "tools" / "dbtool.py").write_text("# dbtool\n", encoding="utf-8")

    cfg = InstallConfig(install_path=target, preset=PRESETS["retail-plus"])
    report = install_kit(cfg, dry_run=False, apply_registry=False)
    step_map = {s.step: s for s in report.steps}

    assert step_map["ffxi_client"].status == StepStatus.DONE
    assert step_map["landsandboat_repo"].status == StepStatus.DONE

    # retail-plus disables SoloBoost -> commented out in modules/init.txt
    init_lines = (lsb_dir / "modules" / "init.txt").read_text(encoding="utf-8").splitlines()
    assert "# custom/lua/solo_boost.lua" in init_lines
    assert "custom/lua/solo_boost.lua" not in init_lines


def test_install_dry_run_writes_no_files(tmp_path: Path) -> None:
    target = tmp_path / "DryRunTarget"
    cfg = InstallConfig(install_path=target)
    report = install_kit(cfg, dry_run=True)

    assert report.overall_status == "DRY_RUN_COMPLETE"
    assert not target.exists()


def test_modules_init_update_is_idempotent(tmp_path: Path) -> None:
    init_file = tmp_path / "init.txt"
    init_file.write_text("# existing\ncustom/lua/other_mod.lua\n", encoding="utf-8")

    update_modules_init(init_file, enabled=True)
    update_modules_init(init_file, enabled=True)
    lines = init_file.read_text(encoding="utf-8").splitlines()
    assert lines.count("custom/lua/solo_boost.lua") == 1
    assert "custom/lua/other_mod.lua" in lines

    update_modules_init(init_file, enabled=False)
    lines2 = init_file.read_text(encoding="utf-8").splitlines()
    assert "custom/lua/solo_boost.lua" not in lines2
    assert "# custom/lua/solo_boost.lua" in lines2


def test_pqc_manifest_tamper_detection(tmp_path: Path) -> None:
    seed, pub_bytes = generate_signing_keypair()
    pub_b64 = base64.b64encode(pub_bytes).decode("ascii")

    cfg = InstallConfig(install_path=tmp_path)
    install_kit(cfg, sign_key_seed=seed)

    manifest_file = tmp_path / DEFAULT_MANIFEST_FILENAME

    # 1. Valid with pinned key
    ok = verify_manifest(manifest_file, root_dir=tmp_path, expected_public_key_b64=pub_b64)
    assert ok.valid is True
    assert ok.signature_valid is True

    # 2. Wrong key pin fails
    _, other_pub = generate_signing_keypair()
    wrong_pin = verify_manifest(
        manifest_file,
        root_dir=tmp_path,
        expected_public_key_b64=base64.b64encode(other_pub).decode("ascii"),
    )
    assert wrong_pin.valid is False

    # 3. Modify 1 byte of settings/map.lua -> digest mismatch detected
    map_lua = tmp_path / "landsandboat" / "settings" / "map.lua"
    original_bytes = map_lua.read_bytes()
    tampered_bytes = bytearray(original_bytes)
    tampered_bytes[0] = tampered_bytes[0] ^ 0x01
    map_lua.write_bytes(bytes(tampered_bytes))

    tamper_file_res = verify_manifest(manifest_file, root_dir=tmp_path)
    assert tamper_file_res.valid is False
    assert tamper_file_res.signature_valid is True
    assert "landsandboat/settings/map.lua" in tamper_file_res.tampered_files

    # Restore map.lua, then tamper 1 byte of ML-DSA-87 signature
    map_lua.write_bytes(original_bytes)
    doc = json.loads(manifest_file.read_text(encoding="utf-8"))
    sig_raw = bytearray(base64.b64decode(doc["signature_b64"]))
    sig_raw[10] ^= 0xFF
    doc["signature_b64"] = base64.b64encode(bytes(sig_raw)).decode("ascii")
    manifest_file.write_text(json.dumps(doc, indent=2), encoding="utf-8")

    tamper_sig_res = verify_manifest(manifest_file, root_dir=tmp_path)
    assert tamper_sig_res.valid is False
    assert tamper_sig_res.signature_valid is False


def test_no_god_mode_string_hack_in_package_source() -> None:
    pkg_dir = REPO_ROOT / "vanadiel"
    for py_file in pkg_dir.glob("*.py"):
        text = py_file.read_text(encoding="utf-8")
        assert "-- god mode" not in text, f"Legacy hack found in {py_file}"


def test_registry_plan_preserves_exact_ffxi_clsids_and_dry_run(tmp_path: Path) -> None:
    ffxi_dir = tmp_path / "My Space Path" / "FINAL FANTASY XI"
    pol_dir = tmp_path / "My Space Path" / "SquareEnix" / "PlayOnlineViewer"

    plan = build_registry_plan(ffxi_dir, pol_dir)
    keys = {(op.key_path, op.value_name): op.value_data for op in plan}

    # Exact FFXI CLSIDs + ThreadingModel='Apartment'
    for guid, dll in (
        ("{989D790D-6236-11D4-80E9-00105A81E890}", "FFXi.dll"),
        ("{1027DC46-750D-4B1F-8834-1D25B8BEBAB8}", "FFXiMain.dll"),
        ("{E636B693-A5A7-4161-9F02-D769178DE989}", "FFXiVersions.dll"),
    ):
        clsid_key = rf"SOFTWARE\WOW6432Node\Classes\CLSID\{guid}\InprocServer32"
        assert keys[(clsid_key, "")] == str(ffxi_dir / dll)
        assert keys[(clsid_key, "ThreadingModel")] == "Apartment"

    assert keys[(INSTALL_FOLDER_KEY, "0001")] == str(ffxi_dir)
    assert keys[(INSTALL_FOLDER_KEY, "1000")] == str(pol_dir)
    assert keys[(UNINSTALL_FFXI_KEY, "InstallSource")] == str(ffxi_dir) + "\\"
    assert keys[(UNINSTALL_POL_KEY, "InstallSource")] == str(pol_dir) + "\\"

    dry_results = apply_registry_plan(plan, dry_run=True)
    assert len(dry_results) == len(plan)
    assert all(r.dry_run and not r.applied and r.error is None for r in dry_results)


def test_safe_quoting_paths_with_spaces_in_launchers_and_elevation(tmp_path: Path) -> None:
    spaced = tmp_path / "Program Files" / "My Vanadiel Kit"
    cfg = InstallConfig(install_path=spaced)

    server_bat = render_launch_server_bat(cfg)
    play_bat = render_play_ffxi_bat(cfg)
    backup_bat = render_backup_character_bat(cfg)

    assert f'set "INSTALL_PATH={spaced}"' in server_bat
    assert '"%SERVER_PATH%\\xi_connect.exe"' in server_bat
    assert "TcpClient" in server_bat
    assert "timeout /t 2" not in server_bat

    assert f'set "FFXI_PATH={spaced / "FINAL FANTASY XI"}"' in play_bat
    assert 'cd /d "%FFXI_PATH%"' in play_bat
    assert '"%FFXI_PATH%\\xiloader.exe"' in play_bat
    assert "timeout /t 2" not in play_bat

    assert "wmic" not in backup_bat.lower()
    assert "Get-Date -Format yyyyMMdd_HHmmss" in backup_bat
    assert '"%DUMP_EXE%"' in backup_bat

    exe, params = build_elevation_command(
        executable=r"C:\Program Files\Python311\python.exe",
        argv=[r"C:\Users\Test User\vanadiel\setup.py", "--target", str(spaced)],
    )
    assert exe == r"C:\Program Files\Python311\python.exe"
    assert '"C:\\Users\\Test User\\vanadiel\\setup.py"' in params
    assert f'"{spaced}"' in params


def test_preflight_report_structure_and_json(tmp_path: Path) -> None:
    install_kit(InstallConfig(install_path=tmp_path))
    report = run_preflight(tmp_path)
    data = json.loads(report.to_json())

    assert data["schema"] == "vanadiel.diagnostics.v2"
    check_ids = {c["id"]: c for c in data["checks"]}
    for expected_id in (
        "windows_version",
        "admin_privileges",
        "vcredist_x86",
        "directplay",
        "mariadb",
        "git",
        "ffxi_client",
        "landsandboat",
        "registry_com",
        "port_conflicts",
        "pqc_manifest",
    ):
        assert expected_id in check_ids
    assert check_ids["pqc_manifest"]["status"] == CheckStatus.PASS.value


def test_cli_subprocess_e2e_install_verify_tamper_and_troubleshoot(tmp_path: Path) -> None:
    target = tmp_path / "CLI E2E Kit"

    # 1. Dry-run install
    dry = _run_cli("install", "--target", str(target), "--preset", "solo-balanced", "--dry-run", "--json")
    assert dry.returncode == 0, dry.stderr
    dry_json = json.loads(dry.stdout)
    assert dry_json["overall_status"] == "DRY_RUN_COMPLETE"
    assert not target.exists()

    # 2. Real install
    inst = _run_cli("install", "--target", str(target), "--preset", "solo-balanced", "--json")
    assert inst.returncode == 0, inst.stderr
    inst_json = json.loads(inst.stdout)
    assert inst_json["manifest_path"] is not None
    manifest_path = Path(inst_json["manifest_path"])
    assert manifest_path.is_file()

    # 3. Verify manifest -> PASS (exit 0)
    ver_ok = _run_cli("verify-manifest", "--manifest", str(manifest_path), "--json")
    assert ver_ok.returncode == 0, ver_ok.stderr
    ver_ok_json = json.loads(ver_ok.stdout)
    assert ver_ok_json["valid"] is True
    assert ver_ok_json["signature_valid"] is True

    # 4. Troubleshoot JSON report
    tr = _run_cli("troubleshoot", "--target", str(target), "--json")
    assert tr.returncode == 0, tr.stderr
    tr_json = json.loads(tr.stdout)
    checks = {c["id"]: c["status"] for c in tr_json["checks"]}
    assert checks["pqc_manifest"] == "PASS"

    # 5. Tamper 1 byte in settings/map.lua -> verify-manifest MUST fail (exit 1)
    map_lua = target / "landsandboat" / "settings" / "map.lua"
    map_lua.write_text(map_lua.read_text(encoding="utf-8") + "\n-- tampered\n", encoding="utf-8")

    ver_bad = _run_cli("verify-manifest", "--manifest", str(manifest_path), "--json")
    assert ver_bad.returncode == 1
    ver_bad_json = json.loads(ver_bad.stdout)
    assert ver_bad_json["valid"] is False
    assert "landsandboat/settings/map.lua" in ver_bad_json["tampered_files"]


def test_gui_uses_thread_safe_queue_pattern() -> None:
    gui_src = (REPO_ROOT / "vanadiel" / "gui.py").read_text(encoding="utf-8")
    assert "queue.Queue" in gui_src
    assert "root.after(50, self._drain_events)" in gui_src
    assert "self.root.update()" not in gui_src
