#Requires -RunAsAdministrator
<#
.SYNOPSIS
    Vanadiel Unlocked - Registry Fix Script
    Fixes FFXI COM registration paths for LandSandBoat private server

.DESCRIPTION
    This script corrects Windows registry entries for FFXI DLL COM registrations.
    It sets the correct paths for FFXi.dll, FFXiMain.dll, and FFXiVersions.dll,
    and ensures ThreadingModel is set to "Apartment" (critical for proper operation).

.PARAMETER FFXIPath
    Path to the FFXI installation folder containing the DLL files.
    Default: C:\FFXI\FINAL FANTASY XI

.PARAMETER POLPath
    Path to the PlayOnline Viewer installation folder.
    Default: C:\FFXI\SquareEnix\PlayOnlineViewer

.EXAMPLE
    .\fix_registry.ps1
    Uses default paths

.EXAMPLE
    .\fix_registry.ps1 -FFXIPath "D:\Games\FFXI\FINAL FANTASY XI" -POLPath "D:\Games\FFXI\SquareEnix\PlayOnlineViewer"
    Uses custom paths

.NOTES
    Author: Vanadiel Unlocked Project
    Requires: Administrator privileges
#>

param(
    [string]$FFXIPath = "C:\FFXI\FINAL FANTASY XI",
    [string]$POLPath = "C:\FFXI\SquareEnix\PlayOnlineViewer"
)

# ============================================================
# Registry Key Definitions
# ============================================================

$RegistryConfig = @{
    # FFXi.dll COM Registration
    "FFXi.dll" = @{
        CLSID = "HKLM:\SOFTWARE\WOW6432Node\Classes\CLSID\{989D790D-6236-11D4-80E9-00105A81E890}\InprocServer32"
        TypeLib = "HKLM:\SOFTWARE\WOW6432Node\Classes\TypeLib\{989D7900-6236-11D4-80E9-00105A81E890}\1.0\0\win32"
        DLLName = "FFXi.dll"
    }
    # FFXiMain.dll COM Registration
    "FFXiMain.dll" = @{
        CLSID = "HKLM:\SOFTWARE\WOW6432Node\Classes\CLSID\{1027DC46-750D-4B1F-8834-1D25B8BEBAB8}\InprocServer32"
        TypeLib = "HKLM:\SOFTWARE\WOW6432Node\Classes\TypeLib\{4CFFC456-9368-4CA4-9435-B65E7A5674ED}\1.0\0\win32"
        DLLName = "FFXiMain.dll"
    }
    # FFXiVersions.dll COM Registration
    "FFXiVersions.dll" = @{
        CLSID = "HKLM:\SOFTWARE\WOW6432Node\Classes\CLSID\{E636B693-A5A7-4161-9F02-D769178DE989}\InprocServer32"
        TypeLib = "HKLM:\SOFTWARE\WOW6432Node\Classes\TypeLib\{75AA93EE-48B1-4A54-B570-6E717178C49F}\1.0\0\win32"
        DLLName = "FFXiVersions.dll"
    }
}

$InstallFolderKey = "HKLM:\SOFTWARE\WOW6432Node\PlayOnlineUS\InstallFolder"
$UninstallFFXIKey = "HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\{07EB4C8B-3869-49B4-8CF8-D6D9FB8C8026}"
$UninstallPOLKey = "HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\{81784E3A-1BDA-4743-B5F8-04E59DC7E031}"

# ============================================================
# Functions
# ============================================================

function Write-Header {
    Write-Host ""
    Write-Host "  ========================================" -ForegroundColor Cyan
    Write-Host "   Vanadiel Unlocked - Registry Fix" -ForegroundColor Cyan
    Write-Host "  ========================================" -ForegroundColor Cyan
    Write-Host ""
}

function Write-Status {
    param([string]$Message, [string]$Status, [string]$Color = "White")
    Write-Host "  $Message" -NoNewline
    Write-Host " [$Status]" -ForegroundColor $Color
}

function Test-AdminPrivileges {
    $currentPrincipal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
    return $currentPrincipal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Set-RegistryValue {
    param(
        [string]$KeyPath,
        [string]$ValueName,
        [string]$ValueData
    )

    try {
        # Create key if it doesn't exist
        if (-not (Test-Path $KeyPath)) {
            New-Item -Path $KeyPath -Force | Out-Null
        }

        # Set value (use "(default)" for default value)
        if ($ValueName -eq "(default)" -or $ValueName -eq "") {
            Set-ItemProperty -Path $KeyPath -Name "(default)" -Value $ValueData
        } else {
            Set-ItemProperty -Path $KeyPath -Name $ValueName -Value $ValueData
        }
        return $true
    }
    catch {
        Write-Host "    ERROR: $($_.Exception.Message)" -ForegroundColor Red
        return $false
    }
}

# ============================================================
# Main Script
# ============================================================

Write-Header

# Check admin privileges
if (-not (Test-AdminPrivileges)) {
    Write-Host "  ERROR: This script requires Administrator privileges!" -ForegroundColor Red
    Write-Host "  Please right-click and select 'Run as Administrator'" -ForegroundColor Yellow
    Write-Host ""
    Read-Host "Press Enter to exit"
    exit 1
}

Write-Host "  FFXI Path: $FFXIPath" -ForegroundColor Gray
Write-Host "  POL Path:  $POLPath" -ForegroundColor Gray
Write-Host ""

# Verify paths exist
if (-not (Test-Path $FFXIPath)) {
    Write-Host "  WARNING: FFXI path does not exist: $FFXIPath" -ForegroundColor Yellow
}

$successCount = 0
$failCount = 0

# ============================================================
# Configure COM Registrations
# ============================================================

Write-Host "  Configuring COM Registrations..." -ForegroundColor White
Write-Host ""

foreach ($dll in $RegistryConfig.Keys) {
    $config = $RegistryConfig[$dll]
    $dllPath = Join-Path $FFXIPath $config.DLLName

    Write-Host "  $dll" -ForegroundColor Cyan

    # Set CLSID default value
    if (Set-RegistryValue -KeyPath $config.CLSID -ValueName "(default)" -ValueData $dllPath) {
        Write-Status "    CLSID path" "OK" "Green"
        $successCount++
    } else {
        Write-Status "    CLSID path" "FAIL" "Red"
        $failCount++
    }

    # Set ThreadingModel (CRITICAL!)
    if (Set-RegistryValue -KeyPath $config.CLSID -ValueName "ThreadingModel" -ValueData "Apartment") {
        Write-Status "    ThreadingModel" "OK" "Green"
        $successCount++
    } else {
        Write-Status "    ThreadingModel" "FAIL" "Red"
        $failCount++
    }

    # Set TypeLib path
    if (Set-RegistryValue -KeyPath $config.TypeLib -ValueName "(default)" -ValueData $dllPath) {
        Write-Status "    TypeLib path" "OK" "Green"
        $successCount++
    } else {
        Write-Status "    TypeLib path" "FAIL" "Red"
        $failCount++
    }

    Write-Host ""
}

# ============================================================
# Configure InstallFolder
# ============================================================

Write-Host "  Configuring InstallFolder..." -ForegroundColor White

if (Set-RegistryValue -KeyPath $InstallFolderKey -ValueName "0001" -ValueData $FFXIPath) {
    Write-Status "    FFXI InstallFolder (0001)" "OK" "Green"
    $successCount++
} else {
    Write-Status "    FFXI InstallFolder (0001)" "FAIL" "Red"
    $failCount++
}

if (Set-RegistryValue -KeyPath $InstallFolderKey -ValueName "1000" -ValueData $POLPath) {
    Write-Status "    POL InstallFolder (1000)" "OK" "Green"
    $successCount++
} else {
    Write-Status "    POL InstallFolder (1000)" "FAIL" "Red"
    $failCount++
}

Write-Host ""

# ============================================================
# Configure Uninstall Registry
# ============================================================

Write-Host "  Configuring Uninstall Registry..." -ForegroundColor White

if (Set-RegistryValue -KeyPath $UninstallFFXIKey -ValueName "InstallSource" -ValueData "$FFXIPath\") {
    Write-Status "    FFXI InstallSource" "OK" "Green"
    $successCount++
} else {
    Write-Status "    FFXI InstallSource" "FAIL" "Red"
    $failCount++
}

if (Set-RegistryValue -KeyPath $UninstallPOLKey -ValueName "InstallSource" -ValueData "$POLPath\") {
    Write-Status "    POL InstallSource" "OK" "Green"
    $successCount++
} else {
    Write-Status "    POL InstallSource" "FAIL" "Red"
    $failCount++
}

Write-Host ""

# ============================================================
# Summary
# ============================================================

Write-Host "  ========================================" -ForegroundColor Cyan
Write-Host "   Summary" -ForegroundColor Cyan
Write-Host "  ========================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "  Successful: $successCount" -ForegroundColor Green
Write-Host "  Failed:     $failCount" -ForegroundColor $(if ($failCount -gt 0) { "Red" } else { "Green" })
Write-Host ""

if ($failCount -eq 0) {
    Write-Host "  All registry entries configured successfully!" -ForegroundColor Green
} else {
    Write-Host "  Some entries failed. Check the output above for details." -ForegroundColor Yellow
}

Write-Host ""
Read-Host "Press Enter to exit"
