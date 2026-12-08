# Troubleshooting Guide

Common issues and solutions for Vanadiel Unlocked.

## Installation Issues

### "Installer requires Administrator privileges"

**Cause**: Windows UAC blocking the installer

**Solution**:
1. Right-click the installer
2. Select "Run as Administrator"
3. Click "Yes" on the UAC prompt

### VC++ Runtime installation fails

**Cause**: Corrupt download or existing installation

**Solution**:
1. Download manually from [Microsoft](https://aka.ms/vs/17/release/vc_redist.x86.exe)
2. Run the installer manually
3. Choose "Repair" if already installed

### DirectPlay won't enable

**Cause**: Windows feature installation issue

**Solution**:
1. Open Settings → Apps → Optional Features
2. Click "Add a feature"
3. Search for "DirectPlay"
4. Install it manually
5. Restart your computer

---

## Game Launch Issues

### xiloader connects but game doesn't launch

**Symptom**: xiloader shows "Connected to server!" then immediately "Closing..."

**Cause**: COM registration paths incorrect or ThreadingModel missing

**Solution**:
1. Run `scripts/fix_registry.ps1` as Administrator
2. Verify FFXi.dll path is correct in registry
3. **Critical**: Ensure ThreadingModel = "Apartment"

```powershell
# Verify ThreadingModel
Get-ItemProperty 'HKLM:\SOFTWARE\WOW6432Node\Classes\CLSID\{989D790D-6236-11D4-80E9-00105A81E890}\InprocServer32'
```

### "Wrong installation path" in PlayOnline

**Cause**: Registry InstallFolder or InstallSource pointing to old location

**Solution**:
Run `scripts/fix_registry.ps1` or manually fix:
```powershell
Set-ItemProperty -Path 'HKLM:\SOFTWARE\WOW6432Node\PlayOnlineUS\InstallFolder' -Name '0001' -Value 'C:\FFXI\FINAL FANTASY XI'
```

### Black screen after character select

**Cause**: Map server not running or crashed

**Solution**:
1. Check if `xi_map.exe` is running
2. Check `landsandboat/log/` for error messages
3. Restart all server processes

### "Unable to connect to server"

**Cause**: Server not running or wrong IP

**Solution**:
1. Verify server processes are running (xi_connect, xi_world, xi_map, xi_search)
2. Check xiloader is using `--server 127.0.0.1`
3. Check Windows Firewall isn't blocking

---

## Server Issues

### xi_map crashes on startup

**Cause**: Database not initialized or Lua syntax error

**Solution**:
1. Run the generated `scripts/init_database.bat` (runs `bootstrap_db.sql` + LandSandBoat `tools/dbtool.py update`)
2. Check `settings/map.lua` for syntax errors
3. Check `log/map-server.log` for details

### "Access denied" when connecting

**Cause**: Database permissions or character doesn't exist

**Solution**:
1. Verify MariaDB is running
2. Check database user has proper permissions
3. Account is created automatically on first login

### Server processes exit immediately

**Cause**: Missing DLLs or configuration errors

**Solution**:
1. Install VC++ 2022 Runtime (x86 AND x64)
2. Check log files in `landsandboat/log/`
3. Verify `settings/*.lua` files have no syntax errors

---

## Gameplay Issues

### Can't summon trusts

**Cause**: Trust magic not unlocked or zone restrictions

**Solution**:
1. Complete initial trust quest OR
2. Set `ENABLE_TRUST_QUESTS = 0` in `main.lua`
3. Some zones don't allow trusts (battlefields, etc.)

### XP/Gil rates not what expected

**Cause**: Settings not loaded or multiple rate multipliers

**Solution**:
1. Restart `xi_map.exe` after changing settings
2. Check BOTH `map.lua` AND `main.lua` for XP settings
3. Database also has multipliers (check `exp_rate` table)

### SoloBoost not applying

**Cause**: `solo_boost.lua` module not listed in `modules/init.txt` or `SOLO_BOOST_ENABLED = false`

**Solution**:
1. Verify `custom/lua/solo_boost.lua` is uncommented in `landsandboat/modules/init.txt`
2. Verify `SOLO_BOOST_ENABLED = true` in `landsandboat/modules/custom/lua/solo_boost.lua`
3. Restart `xi_map.exe` and log back in
4. Check `landsandboat/log/map-server.log` for module load messages

### Character stuck or can't move

**Cause**: Position data corrupted

**Solution** (GM command or SQL):
```sql
UPDATE char_vars SET value = 0 WHERE varname = 'zoneid' AND charid = YOUR_CHAR_ID;
```
Or use `!zone` GM command to teleport to a safe location.

---

## Registry Reference

### Key Locations

| Purpose | Registry Path |
|---------|---------------|
| FFXi.dll | `HKLM\SOFTWARE\WOW6432Node\Classes\CLSID\{989D790D-6236-11D4-80E9-00105A81E890}\InprocServer32` |
| FFXiMain.dll | `HKLM\SOFTWARE\WOW6432Node\Classes\CLSID\{1027DC46-750D-4B1F-8834-1D25B8BEBAB8}\InprocServer32` |
| FFXiVersions.dll | `HKLM\SOFTWARE\WOW6432Node\Classes\CLSID\{E636B693-A5A7-4161-9F02-D769178DE989}\InprocServer32` |
| InstallFolder | `HKLM\SOFTWARE\WOW6432Node\PlayOnlineUS\InstallFolder` |

### Required Values

For each DLL CLSID key:
- `(Default)` = Full path to DLL (e.g., `C:\FFXI\FINAL FANTASY XI\FFXi.dll`)
- `ThreadingModel` = `Apartment` (CRITICAL!)

---

## Log File Locations

| Log | Location |
|-----|----------|
| Map Server | `landsandboat/log/map-server.log` |
| Connect Server | `landsandboat/log/connect-server.log` |
| World Server | `landsandboat/log/world-server.log` |
| Search Server | `landsandboat/log/search-server.log` |

---

## Getting Help

### Before Asking for Help

1. Check this troubleshooting guide
2. Search existing [GitHub Issues](../../issues)
3. Check [LandSandBoat Wiki](https://github.com/LandSandBoat/server/wiki)

### Reporting Issues

Include:
- Windows version
- Error messages (exact text)
- Relevant log file contents
- Steps to reproduce

### Discord/Community

- LandSandBoat Discord for server questions
- FFXI private server communities

---

## Quick Fixes Checklist

- [ ] Running as Administrator
- [ ] MariaDB is running
- [ ] All 4 server processes running (xi_connect, xi_world, xi_map, xi_search)
- [ ] Registry paths correct (run fix_registry.ps1)
- [ ] ThreadingModel = "Apartment"
- [ ] Windows Defender exclusion added
- [ ] VC++ 2022 Runtime installed (x86)
- [ ] DirectPlay enabled
- [ ] Using `--hairpin` flag with xiloader on localhost
