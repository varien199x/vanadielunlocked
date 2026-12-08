@echo off
setlocal EnableExtensions EnableDelayedExpansion

:: ============================================================
:: Vanadiel Unlocked v2 - LandSandBoat Server Launcher
:: Uses TCP port health-wait loops instead of blind delays.
:: ============================================================

set "NO_PAUSE=0"
if /I "%~1"=="--no-pause" set "NO_PAUSE=1"

set "INSTALL_PATH=C:\FFXI"
set "SERVER_PATH=%INSTALL_PATH%\landsandboat"
set "MARIADB_BIN=C:\Program Files\MariaDB 11.4\bin"
set "DB_HOST=127.0.0.1"
set "DB_PORT=3306"
set "SERVER_IP=127.0.0.1"

if not exist "%SERVER_PATH%" (
    echo [ERROR] LandSandBoat directory not found: "%SERVER_PATH%"
    goto :fail
)

for %%E in (xi_connect.exe xi_world.exe xi_map.exe xi_search.exe) do (
    if not exist "%SERVER_PATH%\%%E" (
        echo [ERROR] Missing LandSandBoat binary: "%SERVER_PATH%\%%E"
        goto :fail
    )
)

echo [1/5] Checking MariaDB on %DB_HOST%:%DB_PORT%...
call :wait_port "%DB_HOST%" %DB_PORT% 1 "MariaDB"
if errorlevel 1 (
    if exist "%MARIADB_BIN%\mysqld.exe" (
        start "" /B "%MARIADB_BIN%\mysqld.exe"
    ) else if exist "%MARIADB_BIN%\mariadbd.exe" (
        start "" /B "%MARIADB_BIN%\mariadbd.exe"
    )
    call :wait_port "%DB_HOST%" %DB_PORT% 30 "MariaDB"
    if errorlevel 1 (
        echo [ERROR] MariaDB did not become reachable on %DB_HOST%:%DB_PORT% within 30s.
        goto :fail
    )
)

cd /d "%SERVER_PATH%"

echo [2/5] Starting xi_connect.exe...
start "xi_connect" /MIN "%SERVER_PATH%\xi_connect.exe"
call :wait_port "%SERVER_IP%" 54231 30 "xi_connect"
if errorlevel 1 (
    echo [ERROR] xi_connect did not open port 54231 within 30s.
    goto :fail
)

echo [3/5] Starting xi_world.exe...
start "xi_world" /MIN "%SERVER_PATH%\xi_world.exe"
call :wait_process "xi_world.exe" 15
if errorlevel 1 goto :fail

echo [4/5] Starting xi_map.exe...
start "xi_map" /MIN "%SERVER_PATH%\xi_map.exe"
call :wait_process "xi_map.exe" 15
if errorlevel 1 goto :fail

echo [5/5] Starting xi_search.exe...
start "xi_search" /MIN "%SERVER_PATH%\xi_search.exe"
call :wait_port "%SERVER_IP%" 54002 30 "xi_search"

echo All LandSandBoat server processes are running.
if "%NO_PAUSE%"=="0" pause
exit /b 0

:wait_port
set "WP_HOST=%~1"
set "WP_PORT=%~2"
set "WP_MAX=%~3"
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command ^
    "$deadline = (Get-Date).AddSeconds(%WP_MAX%); " ^
    "while ((Get-Date) -lt $deadline) { " ^
    "  try { " ^
    "    $c = New-Object System.Net.Sockets.TcpClient; " ^
    "    $iar = $c.BeginConnect('%WP_HOST%', %WP_PORT%, $null, $null); " ^
    "    if ($iar.AsyncWaitHandle.WaitOne(500, $false) -and $c.Connected) { $c.EndConnect($iar); $c.Close(); exit 0 } " ^
    "    $c.Close() " ^
    "  } catch {} " ^
    "  Start-Sleep -Milliseconds 500 " ^
    "}; exit 1"
exit /b %ERRORLEVEL%

:wait_process
set "PROC_NAME=%~1"
set "PROC_WAIT=%~2"
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command ^
    "$deadline = (Get-Date).AddSeconds(%PROC_WAIT%); " ^
    "while ((Get-Date) -lt $deadline) { " ^
    "  if (Get-Process -Name ([IO.Path]::GetFileNameWithoutExtension('%PROC_NAME%')) -ErrorAction SilentlyContinue) { exit 0 } " ^
    "  Start-Sleep -Milliseconds 400 " ^
    "}; exit 1"
exit /b %ERRORLEVEL%

:fail
if "%NO_PAUSE%"=="0" pause
exit /b 1
