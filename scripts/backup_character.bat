@echo off
:: ============================================================
:: Vanadiel Unlocked - Character Backup Script
:: Backs up character data from MariaDB database
:: ============================================================

setlocal EnableDelayedExpansion

:: Configuration
set "BACKUP_DIR=C:\FFXI\backups"
set "MARIADB_PATH=C:\Program Files\MariaDB 12.1\bin"
set "DB_NAME=xidb"
set "DB_USER=root"
set "DB_PASS="

:: Generate timestamp for backup filename
for /f "tokens=2 delims==" %%I in ('wmic os get localdatetime /format:list') do set datetime=%%I
set "TIMESTAMP=%datetime:~0,8%_%datetime:~8,6%"
set "BACKUP_FILE=%BACKUP_DIR%\xidb_backup_%TIMESTAMP%.sql"

echo.
echo  ========================================
echo   Vanadiel Unlocked - Character Backup
echo  ========================================
echo.

:: Create backup directory if it doesn't exist
if not exist "%BACKUP_DIR%" (
    echo Creating backup directory: %BACKUP_DIR%
    mkdir "%BACKUP_DIR%"
)

:: Check if mysqldump exists
if not exist "%MARIADB_PATH%\mysqldump.exe" (
    echo ERROR: mysqldump.exe not found!
    echo Expected location: %MARIADB_PATH%\mysqldump.exe
    echo.
    echo Please edit MARIADB_PATH in this script.
    pause
    exit /b 1
)

echo Backing up database: %DB_NAME%
echo Output file: %BACKUP_FILE%
echo.

:: Perform backup
if defined DB_PASS (
    "%MARIADB_PATH%\mysqldump.exe" -u %DB_USER% -p%DB_PASS% %DB_NAME% > "%BACKUP_FILE%"
) else (
    "%MARIADB_PATH%\mysqldump.exe" -u %DB_USER% %DB_NAME% > "%BACKUP_FILE%"
)

if %ERRORLEVEL% EQU 0 (
    echo.
    echo  ========================================
    echo   Backup completed successfully!
    echo  ========================================
    echo.
    echo  Backup saved to: %BACKUP_FILE%
    echo.

    :: Show file size
    for %%A in ("%BACKUP_FILE%") do echo  File size: %%~zA bytes
    echo.

    :: List recent backups
    echo  Recent backups in %BACKUP_DIR%:
    dir /b /o-d "%BACKUP_DIR%\*.sql" 2>nul | findstr /n "^" | findstr "^[1-5]:"
) else (
    echo.
    echo  ERROR: Backup failed!
    echo  Check your database credentials and try again.
)

echo.
pause
