"""Safe Windows batch launcher and backup script generators.

All paths are strictly quoted to support spaces, and server startup uses
TCP port health-wait loops rather than blind sleep delays.
"""

from __future__ import annotations

from pathlib import Path

from vanadiel.config import InstallConfig

# Standard LandSandBoat TCP ports
PORT_LOGIN_VIEW = 54230
PORT_LOGIN_DATA = 54231
PORT_LOGIN_AUTH = 54001
PORT_SEARCH = 54002
PORT_MAP = 54232


def sanitize_bat_value(value: str) -> str:
    """Reject newlines/control chars that could break Windows batch variable assignment."""
    cleaned = str(value).strip()
    if any(ch in cleaned for ch in ("\r", "\n", "\x00", '"')):
        raise ValueError(f"Unsafe character in batch configuration value: {value!r}")
    return cleaned


def render_launch_server_bat(config: InstallConfig) -> str:
    """Render launch_server.bat with safe quoting and TCP port health-wait loops."""
    install_path = sanitize_bat_value(str(config.install_path))
    server_path = sanitize_bat_value(str(config.resolved_server_path))
    mariadb_bin = sanitize_bat_value(config.db.mariadb_bin)
    db_host = sanitize_bat_value(config.db.host)
    db_port = config.db.port
    server_ip = sanitize_bat_value(config.server_ip)

    return f"""@echo off
setlocal EnableExtensions EnableDelayedExpansion

:: ============================================================
:: Vanadiel Unlocked v2 - LandSandBoat Server Launcher
:: Uses TCP port health-wait loops instead of blind delays.
:: ============================================================

set "NO_PAUSE=0"
if /I "%~1"=="--no-pause" set "NO_PAUSE=1"

set "INSTALL_PATH={install_path}"
set "SERVER_PATH={server_path}"
set "MARIADB_BIN={mariadb_bin}"
set "DB_HOST={db_host}"
set "DB_PORT={db_port}"
set "SERVER_IP={server_ip}"

if not exist "%SERVER_PATH%" (
    echo [ERROR] LandSandBoat directory not found: "%SERVER_PATH%"
    goto :fail
)

for %%E in (xi_connect.exe xi_world.exe xi_map.exe xi_search.exe) do (
    if not exist "%SERVER_PATH%\\%%E" (
        echo [ERROR] Missing LandSandBoat binary: "%SERVER_PATH%\\%%E"
        echo         Clone and build LandSandBoat before launching.
        goto :fail
    )
)

echo [1/5] Checking MariaDB on %DB_HOST%:%DB_PORT%...
call :wait_port "%DB_HOST%" %DB_PORT% 1 "MariaDB"
if errorlevel 1 (
    if exist "%MARIADB_BIN%\\mysqld.exe" (
        echo       Starting MariaDB from "%MARIADB_BIN%\\mysqld.exe"...
        start "" /B "%MARIADB_BIN%\\mysqld.exe"
    ) else if exist "%MARIADB_BIN%\\mariadbd.exe" (
        echo       Starting MariaDB from "%MARIADB_BIN%\\mariadbd.exe"...
        start "" /B "%MARIADB_BIN%\\mariadbd.exe"
    ) else (
        echo [WARN] MariaDB binary not found in "%MARIADB_BIN%"; waiting for Windows service...
    )
    call :wait_port "%DB_HOST%" %DB_PORT% 30 "MariaDB"
    if errorlevel 1 (
        echo [ERROR] MariaDB did not become reachable on %DB_HOST%:%DB_PORT% within 30s.
        goto :fail
    )
)
echo       MariaDB is ready.

cd /d "%SERVER_PATH%"

echo [2/5] Starting xi_connect.exe...
start "xi_connect" /MIN "%SERVER_PATH%\\xi_connect.exe"
call :wait_port "%SERVER_IP%" {PORT_LOGIN_DATA} 30 "xi_connect"
if errorlevel 1 (
    echo [ERROR] xi_connect did not open port {PORT_LOGIN_DATA} within 30s.
    goto :fail
)

echo [3/5] Starting xi_world.exe...
start "xi_world" /MIN "%SERVER_PATH%\\xi_world.exe"
call :wait_process "xi_world.exe" 15
if errorlevel 1 (
    echo [ERROR] xi_world.exe failed to stay running.
    goto :fail
)

echo [4/5] Starting xi_map.exe...
start "xi_map" /MIN "%SERVER_PATH%\\xi_map.exe"
call :wait_process "xi_map.exe" 15
if errorlevel 1 (
    echo [ERROR] xi_map.exe failed to stay running.
    goto :fail
)

echo [5/5] Starting xi_search.exe...
start "xi_search" /MIN "%SERVER_PATH%\\xi_search.exe"
call :wait_port "%SERVER_IP%" {PORT_SEARCH} 30 "xi_search"
if errorlevel 1 (
    echo [WARN] xi_search did not open port {PORT_SEARCH} within 30s (Auction House/Search may still be warming up).
)

echo.
echo All LandSandBoat server processes are running.
if "%NO_PAUSE%"=="0" pause
exit /b 0

:wait_port
set "WP_HOST=%~1"
set "WP_PORT=%~2"
set "WP_MAX=%~3"
set "WP_LABEL=%~4"
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command ^
    "$deadline = (Get-Date).AddSeconds(%WP_MAX%); " ^
    "while ((Get-Date) -lt $deadline) {{ " ^
    "  try {{ " ^
    "    $c = New-Object System.Net.Sockets.TcpClient; " ^
    "    $iar = $c.BeginConnect('%WP_HOST%', %WP_PORT%, $null, $null); " ^
    "    if ($iar.AsyncWaitHandle.WaitOne(500, $false) -and $c.Connected) {{ $c.EndConnect($iar); $c.Close(); exit 0 }} " ^
    "    $c.Close() " ^
    "  }} catch {{}} " ^
    "  Start-Sleep -Milliseconds 500 " ^
    "}}; exit 1"
exit /b %ERRORLEVEL%

:wait_process
set "PROC_NAME=%~1"
set "PROC_WAIT=%~2"
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command ^
    "$deadline = (Get-Date).AddSeconds(%PROC_WAIT%); " ^
    "while ((Get-Date) -lt $deadline) {{ " ^
    "  if (Get-Process -Name ([IO.Path]::GetFileNameWithoutExtension('%PROC_NAME%')) -ErrorAction SilentlyContinue) {{ exit 0 }} " ^
    "  Start-Sleep -Milliseconds 400 " ^
    "}}; exit 1"
exit /b %ERRORLEVEL%

:fail
if "%NO_PAUSE%"=="0" pause
exit /b 1
"""


def render_play_ffxi_bat(config: InstallConfig) -> str:
    """Render Play_FFXI.bat with safe quoting and server health-wait before xiloader."""
    install_path = sanitize_bat_value(str(config.install_path))
    ffxi_path = sanitize_bat_value(str(config.resolved_ffxi_path))
    server_ip = sanitize_bat_value(config.server_ip)

    return f"""@echo off
setlocal EnableExtensions EnableDelayedExpansion

:: ============================================================
:: Vanadiel Unlocked v2 - Play FFXI Launcher
:: Starts LandSandBoat (with health check) and launches xiloader.
:: ============================================================

set "INSTALL_PATH={install_path}"
set "FFXI_PATH={ffxi_path}"
set "SERVER_IP={server_ip}"
set "USERNAME="
set "PASSWORD="

if not exist "%FFXI_PATH%\\FFXi.dll" (
    echo [ERROR] FFXI client files not found in: "%FFXI_PATH%"
    pause
    exit /b 1
)

if not exist "%FFXI_PATH%\\xiloader.exe" (
    echo [ERROR] xiloader.exe not found in: "%FFXI_PATH%"
    echo         Download from https://github.com/LandSandBoat/xiloader/releases
    pause
    exit /b 1
)

call "%INSTALL_PATH%\\launch_server.bat" --no-pause
if errorlevel 1 (
    echo [ERROR] LandSandBoat server startup failed. Aborting game launch.
    pause
    exit /b 1
)

echo Waiting for login server on %SERVER_IP%:{PORT_LOGIN_DATA}...
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command ^
    "$deadline = (Get-Date).AddSeconds(30); " ^
    "while ((Get-Date) -lt $deadline) {{ " ^
    "  try {{ " ^
    "    $c = New-Object System.Net.Sockets.TcpClient; " ^
    "    $iar = $c.BeginConnect('%SERVER_IP%', {PORT_LOGIN_DATA}, $null, $null); " ^
    "    if ($iar.AsyncWaitHandle.WaitOne(500, $false) -and $c.Connected) {{ $c.EndConnect($iar); $c.Close(); exit 0 }} " ^
    "    $c.Close() " ^
    "  }} catch {{}} " ^
    "  Start-Sleep -Milliseconds 500 " ^
    "}}; exit 1"
if errorlevel 1 (
    echo [ERROR] Login server %SERVER_IP%:{PORT_LOGIN_DATA} did not respond in time.
    pause
    exit /b 1
)

cd /d "%FFXI_PATH%"
echo Launching xiloader against %SERVER_IP%...

if defined USERNAME (
    if defined PASSWORD (
        "%FFXI_PATH%\\xiloader.exe" --server "%SERVER_IP%" --hairpin --user "%USERNAME%" --pass "%PASSWORD%"
    ) else (
        "%FFXI_PATH%\\xiloader.exe" --server "%SERVER_IP%" --hairpin
    )
) else (
    "%FFXI_PATH%\\xiloader.exe" --server "%SERVER_IP%" --hairpin
)

exit /b %ERRORLEVEL%
"""


def render_backup_character_bat(config: InstallConfig) -> str:
    """Render backup_character.bat using PowerShell timestamps (no deprecated wmic)."""
    backup_dir = sanitize_bat_value(str(config.backups_path))
    mariadb_bin = sanitize_bat_value(config.db.mariadb_bin)
    db_host = sanitize_bat_value(config.db.host)
    db_port = config.db.port
    db_name = sanitize_bat_value(config.db.database)
    db_user = sanitize_bat_value(config.db.username)

    return f"""@echo off
setlocal EnableExtensions EnableDelayedExpansion

:: ============================================================
:: Vanadiel Unlocked v2 - Character Database Backup
:: ============================================================

set "BACKUP_DIR={backup_dir}"
set "MARIADB_BIN={mariadb_bin}"
set "DB_HOST={db_host}"
set "DB_PORT={db_port}"
set "DB_NAME={db_name}"
set "DB_USER={db_user}"
set "DB_PASS="

for /f "usebackq delims=" %%I in (`powershell.exe -NoProfile -Command "Get-Date -Format yyyyMMdd_HHmmss"`) do set "TIMESTAMP=%%I"
if not defined TIMESTAMP set "TIMESTAMP=manual"

if not exist "%BACKUP_DIR%" mkdir "%BACKUP_DIR%"
set "BACKUP_FILE=%BACKUP_DIR%\\%DB_NAME%_backup_%TIMESTAMP%.sql"

set "DUMP_EXE="
if exist "%MARIADB_BIN%\\mariadb-dump.exe" set "DUMP_EXE=%MARIADB_BIN%\\mariadb-dump.exe"
if not defined DUMP_EXE if exist "%MARIADB_BIN%\\mysqldump.exe" set "DUMP_EXE=%MARIADB_BIN%\\mysqldump.exe"

if not defined DUMP_EXE (
    echo [ERROR] Neither mariadb-dump.exe nor mysqldump.exe found in "%MARIADB_BIN%".
    pause
    exit /b 1
)

echo Backing up "%DB_NAME%" to "%BACKUP_FILE%"...
if defined DB_PASS (
    set "MYSQL_PWD=%DB_PASS%"
)
"%DUMP_EXE%" -h "%DB_HOST%" -P %DB_PORT% -u "%DB_USER%" --single-transaction --routines "%DB_NAME%" > "%BACKUP_FILE%"
set "RC=%ERRORLEVEL%"
set "MYSQL_PWD="

if not "%RC%"=="0" (
    echo [ERROR] Backup failed with exit code %RC%.
    pause
    exit /b %RC%
)

for %%A in ("%BACKUP_FILE%") do echo [OK] Backup complete: "%BACKUP_FILE%" (%%~zA bytes)
pause
exit /b 0
"""


def write_launchers(config: InstallConfig) -> list[Path]:
    """Write Play_FFXI.bat, launch_server.bat, and backup_character.bat into install_path."""
    config.install_path.mkdir(parents=True, exist_ok=True)
    scripts = {
        config.install_path / "launch_server.bat": render_launch_server_bat(config),
        config.install_path / "Play_FFXI.bat": render_play_ffxi_bat(config),
        config.install_path / "backup_character.bat": render_backup_character_bat(config),
    }
    written: list[Path] = []
    for path, content in scripts.items():
        path.write_text(content, encoding="utf-8", newline="\r\n")
        written.append(path)
    return written
