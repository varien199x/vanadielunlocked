@echo off
:: ============================================================
:: Vanadiel Unlocked - Game Launcher
:: Launches FFXI client via xiloader
:: ============================================================

setlocal EnableDelayedExpansion

:: Configuration - Edit these if needed
set "INSTALL_PATH=C:\FFXI"
set "FFXI_PATH=%INSTALL_PATH%\FINAL FANTASY XI"
set "SERVER_IP=127.0.0.1"

:: Default login (change these or leave blank for manual entry)
set "USERNAME="
set "PASSWORD="

echo.
echo  ========================================
echo   Vanadiel Unlocked - Game Launcher
echo  ========================================
echo.

:: Check if xiloader exists
if not exist "%FFXI_PATH%\xiloader.exe" (
    echo ERROR: xiloader.exe not found!
    echo Expected location: %FFXI_PATH%\xiloader.exe
    echo.
    echo Please ensure xiloader is installed correctly.
    pause
    exit /b 1
)

:: Check if FFXI client files exist
if not exist "%FFXI_PATH%\FFXi.dll" (
    echo ERROR: FFXI client files not found!
    echo Expected location: %FFXI_PATH%
    echo.
    echo Please install the FFXI client first.
    pause
    exit /b 1
)

:: Navigate to FFXI directory
cd /d "%FFXI_PATH%"

:: Launch xiloader
echo Launching FFXI client...
echo Server: %SERVER_IP%
echo.

if defined USERNAME (
    if defined PASSWORD (
        echo Auto-login enabled for user: %USERNAME%
        xiloader.exe --server %SERVER_IP% --hairpin --user %USERNAME% --pass %PASSWORD%
    ) else (
        xiloader.exe --server %SERVER_IP% --hairpin
    )
) else (
    xiloader.exe --server %SERVER_IP% --hairpin
)

echo.
echo Game closed.
pause
