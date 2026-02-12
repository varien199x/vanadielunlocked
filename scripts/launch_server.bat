@echo off
:: ============================================================
:: Vanadiel Unlocked - Server Launcher
:: Starts all LandSandBoat server processes
:: ============================================================

setlocal EnableDelayedExpansion

:: Configuration - Edit these paths if needed
set "INSTALL_PATH=C:\FFXI"
set "SERVER_PATH=%INSTALL_PATH%\landsandboat"
set "MARIADB_PATH=C:\Program Files\MariaDB 12.1\bin"

echo.
echo  ========================================
echo   Vanadiel Unlocked - Server Launcher
echo  ========================================
echo.

:: Check if paths exist
if not exist "%SERVER_PATH%" (
    echo ERROR: Server path not found: %SERVER_PATH%
    echo Please edit this script and set INSTALL_PATH correctly.
    pause
    exit /b 1
)

:: Start MariaDB if not running
echo [1/5] Checking MariaDB...
tasklist /FI "IMAGENAME eq mysqld.exe" 2>NUL | find /I /N "mysqld.exe" >NUL
if "%ERRORLEVEL%"=="1" (
    echo       Starting MariaDB...
    if exist "%MARIADB_PATH%\mysqld.exe" (
        start "" /B "%MARIADB_PATH%\mysqld.exe"
        timeout /t 5 /nobreak > nul
        echo       MariaDB started.
    ) else (
        echo       WARNING: MariaDB not found at %MARIADB_PATH%
        echo       Please start MariaDB manually or edit MARIADB_PATH.
    )
) else (
    echo       MariaDB is already running.
)

:: Navigate to server directory
cd /d "%SERVER_PATH%"

:: Start server processes
echo [2/5] Starting xi_connect (login server)...
start "xi_connect" /MIN xi_connect.exe
timeout /t 2 /nobreak > nul

echo [3/5] Starting xi_world (world server)...
start "xi_world" /MIN xi_world.exe
timeout /t 2 /nobreak > nul

echo [4/5] Starting xi_map (map server)...
start "xi_map" /MIN xi_map.exe
timeout /t 3 /nobreak > nul

echo [5/5] Starting xi_search (search/AH server)...
start "xi_search" /MIN xi_search.exe

echo.
echo  ========================================
echo   All servers started!
echo  ========================================
echo.
echo  Server processes are running in minimized windows.
echo  Use launch_game.bat to connect, or run xiloader manually.
echo.
echo  To stop servers, close the individual windows or use Task Manager.
echo.
pause
