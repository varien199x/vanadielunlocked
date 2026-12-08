@echo off
setlocal EnableExtensions EnableDelayedExpansion

:: ============================================================
:: Vanadiel Unlocked v2 - Character Database Backup
:: ============================================================

set "BACKUP_DIR=C:\FFXI\backups"
set "MARIADB_BIN=C:\Program Files\MariaDB 11.4\bin"
set "DB_HOST=127.0.0.1"
set "DB_PORT=3306"
set "DB_NAME=xidb"
set "DB_USER=root"
set "DB_PASS="

for /f "usebackq delims=" %%I in (`powershell.exe -NoProfile -Command "Get-Date -Format yyyyMMdd_HHmmss"`) do set "TIMESTAMP=%%I"
if not defined TIMESTAMP set "TIMESTAMP=manual"

if not exist "%BACKUP_DIR%" mkdir "%BACKUP_DIR%"
set "BACKUP_FILE=%BACKUP_DIR%\%DB_NAME%_backup_%TIMESTAMP%.sql"

set "DUMP_EXE="
if exist "%MARIADB_BIN%\mariadb-dump.exe" set "DUMP_EXE=%MARIADB_BIN%\mariadb-dump.exe"
if not defined DUMP_EXE if exist "%MARIADB_BIN%\mysqldump.exe" set "DUMP_EXE=%MARIADB_BIN%\mysqldump.exe"

if not defined DUMP_EXE (
    echo [ERROR] Neither mariadb-dump.exe nor mysqldump.exe found in "%MARIADB_BIN%".
    pause
    exit /b 1
)

echo Backing up "%DB_NAME%" to "%BACKUP_FILE%"...
if defined DB_PASS set "MYSQL_PWD=%DB_PASS%"
"%DUMP_EXE%" -h "%DB_HOST%" -P %DB_PORT% -u "%DB_USER%" --single-transaction --routines "%DB_NAME%" > "%BACKUP_FILE%"
set "RC=%ERRORLEVEL%"
set "MYSQL_PWD="

if not "%RC%"=="0" (
    echo [ERROR] Backup failed with exit code %RC%.
    pause
    exit /b %RC%
)

for %%A in ("%BACKUP_FILE%") do echo [OK] Backup saved: "%BACKUP_FILE%" (%%~zA bytes)
pause
exit /b 0
