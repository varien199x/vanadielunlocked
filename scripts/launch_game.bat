@echo off
setlocal EnableExtensions EnableDelayedExpansion

:: ============================================================
:: Vanadiel Unlocked v2 - Game Launcher (xiloader)
:: ============================================================

set "INSTALL_PATH=C:\FFXI"
set "FFXI_PATH=%INSTALL_PATH%\FINAL FANTASY XI"
set "SERVER_IP=127.0.0.1"
set "USERNAME="
set "PASSWORD="

if not exist "%FFXI_PATH%\FFXi.dll" (
    echo [ERROR] FFXI client files not found in "%FFXI_PATH%".
    pause
    exit /b 1
)

if not exist "%FFXI_PATH%\xiloader.exe" (
    echo [ERROR] xiloader.exe not found in "%FFXI_PATH%".
    pause
    exit /b 1
)

echo Checking login server on %SERVER_IP%:54231...
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command ^
    "$deadline = (Get-Date).AddSeconds(20); " ^
    "while ((Get-Date) -lt $deadline) { " ^
    "  try { " ^
    "    $c = New-Object System.Net.Sockets.TcpClient; " ^
    "    $iar = $c.BeginConnect('%SERVER_IP%', 54231, $null, $null); " ^
    "    if ($iar.AsyncWaitHandle.WaitOne(500, $false) -and $c.Connected) { $c.EndConnect($iar); $c.Close(); exit 0 } " ^
    "    $c.Close() " ^
    "  } catch {} " ^
    "  Start-Sleep -Milliseconds 500 " ^
    "}; exit 1"
if errorlevel 1 (
    echo [ERROR] LandSandBoat login server is not reachable on %SERVER_IP%:54231.
    echo         Start the server first via launch_server.bat.
    pause
    exit /b 1
)

cd /d "%FFXI_PATH%"
if defined USERNAME (
    if defined PASSWORD (
        "%FFXI_PATH%\xiloader.exe" --server "%SERVER_IP%" --hairpin --user "%USERNAME%" --pass "%PASSWORD%"
    ) else (
        "%FFXI_PATH%\xiloader.exe" --server "%SERVER_IP%" --hairpin
    )
) else (
    "%FFXI_PATH%\xiloader.exe" --server "%SERVER_IP%" --hairpin
)

exit /b %ERRORLEVEL%
