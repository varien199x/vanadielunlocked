#!/usr/bin/env python3
"""
FFXI Preservation Kit Installer
Installs and configures FFXI with LandSandBoat private server for solo play.

Build with PyInstaller:
    pyinstaller --onefile --windowed --icon=ffxi_icon.ico --name="FFXI_Installer" ffxi_installer.py
"""

import os
import sys
import ctypes
import winreg
import subprocess
import urllib.request
import zipfile
import shutil
import json
import tempfile
import threading
from pathlib import Path
from typing import Optional, Dict, Any, Tuple

# GUI imports
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

# ============================================================
# CONSTANTS
# ============================================================

APP_NAME = "FFXI Preservation Kit"
APP_VERSION = "1.0.0"
DEFAULT_INSTALL_PATH = r"C:\FFXI"

# Download URLs
VCREDIST_URL = "https://aka.ms/vs/17/release/vc_redist.x86.exe"
# Note: SE official FFXI download requires account - this is a placeholder
FFXI_CLIENT_URL = "https://www.playonline.com/ff11us/download/media/install_win.html"

# Registry paths from diagnostic report
REGISTRY_CONFIG = {
    "ffxi_dll": {
        "clsid": r"SOFTWARE\WOW6432Node\Classes\CLSID\{989D790D-6236-11D4-80E9-00105A81E890}\InprocServer32",
        "typelib": r"SOFTWARE\WOW6432Node\Classes\TypeLib\{989D7900-6236-11D4-80E9-00105A81E890}\1.0\0\win32",
        "dll_name": "FFXi.dll"
    },
    "ffximain_dll": {
        "clsid": r"SOFTWARE\WOW6432Node\Classes\CLSID\{1027DC46-750D-4B1F-8834-1D25B8BEBAB8}\InprocServer32",
        "typelib": r"SOFTWARE\WOW6432Node\Classes\TypeLib\{4CFFC456-9368-4CA4-9435-B65E7A5674ED}\1.0\0\win32",
        "dll_name": "FFXiMain.dll"
    },
    "ffxiversions_dll": {
        "clsid": r"SOFTWARE\WOW6432Node\Classes\CLSID\{E636B693-A5A7-4161-9F02-D769178DE989}\InprocServer32",
        "typelib": r"SOFTWARE\WOW6432Node\Classes\TypeLib\{75AA93EE-48B1-4A54-B570-6E717178C49F}\1.0\0\win32",
        "dll_name": "FFXiVersions.dll"
    }
}

INSTALL_FOLDER_KEY = r"SOFTWARE\WOW6432Node\PlayOnlineUS\InstallFolder"
UNINSTALL_FFXI_KEY = r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\{07EB4C8B-3869-49B4-8CF8-D6D9FB8C8026}"
UNINSTALL_POL_KEY = r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\{81784E3A-1BDA-4743-B5F8-04E59DC7E031}"

# Preset configurations
XP_RATES = {
    "1x (Retail)": 1.0,
    "2x (Moderate)": 2.0,
    "4x (Fast)": 4.0,
    "8x (Very Fast)": 8.0
}

MOB_DIFFICULTY = {
    "Normal (Retail)": {"hp": 1.0, "stat": 1.0},
    "Easy (2x weaker)": {"hp": 0.5, "stat": 0.5},
    "Trivial (4x weaker)": {"hp": 0.25, "stat": 0.25}
}

STARTING_GIL = {
    "10,000 (Retail-ish)": 10000,
    "100,000 (Comfortable)": 100000,
    "1,000,000 (Rich)": 1000000
}


# ============================================================
# UTILITY FUNCTIONS
# ============================================================

def is_admin() -> bool:
    """Check if running with administrator privileges."""
    try:
        return ctypes.windll.shell32.IsUserAnAdmin() != 0
    except:
        return False


def run_as_admin():
    """Restart the script with admin privileges."""
    if sys.platform == 'win32':
        ctypes.windll.shell32.ShellExecuteW(
            None, "runas", sys.executable, " ".join(sys.argv), None, 1
        )
        sys.exit(0)


def get_windows_version() -> Tuple[int, int, int]:
    """Get Windows version as (major, minor, build)."""
    try:
        version = sys.getwindowsversion()
        return (version.major, version.minor, version.build)
    except:
        return (0, 0, 0)


def check_windows_version() -> Tuple[bool, str]:
    """Check if Windows 10 or 11."""
    major, minor, build = get_windows_version()
    if major >= 10:
        if build >= 22000:
            return True, f"Windows 11 (Build {build})"
        else:
            return True, f"Windows 10 (Build {build})"
    return False, f"Windows {major}.{minor} (Unsupported)"


def check_vcredist() -> bool:
    """Check if VC++ 2022 x86 runtime is installed."""
    try:
        key_path = r"SOFTWARE\WOW6432Node\Microsoft\VisualStudio\14.0\VC\Runtimes\x86"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key_path) as key:
            version, _ = winreg.QueryValueEx(key, "Version")
            # v14.3x.xxxxx indicates VS 2022
            return version.startswith("v14.3") or version.startswith("v14.4")
    except FileNotFoundError:
        return False
    except Exception:
        return False


def check_directplay() -> bool:
    """Check if DirectPlay is enabled."""
    try:
        result = subprocess.run(
            ["powershell", "-Command",
             "(Get-WindowsOptionalFeature -Online -FeatureName DirectPlay).State"],
            capture_output=True, text=True, timeout=30
        )
        return "Enabled" in result.stdout
    except:
        return False


def enable_directplay() -> bool:
    """Enable DirectPlay feature."""
    try:
        result = subprocess.run(
            ["powershell", "-Command",
             "Enable-WindowsOptionalFeature -Online -FeatureName DirectPlay -NoRestart"],
            capture_output=True, text=True, timeout=120
        )
        return result.returncode == 0
    except:
        return False


def download_file(url: str, dest_path: str, progress_callback=None) -> bool:
    """Download a file with optional progress callback."""
    try:
        def report_progress(block_num, block_size, total_size):
            if progress_callback and total_size > 0:
                progress = min(100, (block_num * block_size * 100) // total_size)
                progress_callback(progress)

        urllib.request.urlretrieve(url, dest_path, report_progress)
        return True
    except Exception as e:
        print(f"Download error: {e}")
        return False


def install_vcredist(progress_callback=None) -> bool:
    """Download and install VC++ 2022 x86 runtime."""
    temp_path = os.path.join(tempfile.gettempdir(), "vc_redist.x86.exe")

    if progress_callback:
        progress_callback("Downloading VC++ Runtime...")

    if not download_file(VCREDIST_URL, temp_path):
        return False

    if progress_callback:
        progress_callback("Installing VC++ Runtime...")

    try:
        result = subprocess.run([temp_path, "/install", "/quiet", "/norestart"],
                                timeout=300)
        os.remove(temp_path)
        return result.returncode == 0
    except:
        return False


def add_defender_exclusion(path: str) -> bool:
    """Add Windows Defender exclusion for the install path."""
    try:
        result = subprocess.run(
            ["powershell", "-Command",
             f"Add-MpPreference -ExclusionPath '{path}'"],
            capture_output=True, timeout=30
        )
        return result.returncode == 0
    except:
        return False


def create_shortcut(target: str, shortcut_path: str, icon_path: str = None,
                    working_dir: str = None, description: str = None):
    """Create a Windows shortcut (.lnk file)."""
    try:
        import win32com.client
        shell = win32com.client.Dispatch("WScript.Shell")
        shortcut = shell.CreateShortCut(shortcut_path)
        shortcut.Targetpath = target
        if working_dir:
            shortcut.WorkingDirectory = working_dir
        if icon_path:
            shortcut.IconLocation = icon_path
        if description:
            shortcut.Description = description
        shortcut.save()
        return True
    except ImportError:
        # Fallback using PowerShell if pywin32 not available
        ps_script = f'''
$WshShell = New-Object -comObject WScript.Shell
$Shortcut = $WshShell.CreateShortcut("{shortcut_path}")
$Shortcut.TargetPath = "{target}"
'''
        if working_dir:
            ps_script += f'$Shortcut.WorkingDirectory = "{working_dir}"\n'
        if icon_path:
            ps_script += f'$Shortcut.IconLocation = "{icon_path}"\n'
        if description:
            ps_script += f'$Shortcut.Description = "{description}"\n'
        ps_script += '$Shortcut.Save()'

        try:
            subprocess.run(["powershell", "-Command", ps_script],
                          capture_output=True, timeout=30)
            return True
        except:
            return False


# ============================================================
# REGISTRY FUNCTIONS
# ============================================================

def set_registry_value(key_path: str, value_name: str, value_data: str,
                       value_type=winreg.REG_SZ) -> bool:
    """Set a registry value, creating keys as needed."""
    try:
        # Create key path if it doesn't exist
        key = winreg.CreateKeyEx(winreg.HKEY_LOCAL_MACHINE, key_path,
                                  0, winreg.KEY_WRITE | winreg.KEY_WOW64_64KEY)
        winreg.SetValueEx(key, value_name, 0, value_type, value_data)
        winreg.CloseKey(key)
        return True
    except PermissionError:
        print(f"Permission denied for registry key: {key_path}")
        return False
    except Exception as e:
        print(f"Registry error: {e}")
        return False


def configure_com_registration(ffxi_path: str) -> bool:
    """Configure all COM registrations for FFXI DLLs."""
    success = True

    for dll_key, config in REGISTRY_CONFIG.items():
        dll_path = os.path.join(ffxi_path, config["dll_name"])

        # Set CLSID InprocServer32 default value
        if not set_registry_value(config["clsid"], "", dll_path):
            success = False

        # Set ThreadingModel (CRITICAL!)
        if not set_registry_value(config["clsid"], "ThreadingModel", "Apartment"):
            success = False

        # Set TypeLib path
        if not set_registry_value(config["typelib"], "", dll_path):
            success = False

    return success


def configure_install_folders(ffxi_path: str, pol_path: str) -> bool:
    """Configure PlayOnline InstallFolder registry values."""
    success = True

    # Create InstallFolder key and set values
    if not set_registry_value(INSTALL_FOLDER_KEY, "0001", ffxi_path):
        success = False
    if not set_registry_value(INSTALL_FOLDER_KEY, "1000", pol_path):
        success = False

    return success


def configure_uninstall_registry(ffxi_path: str, pol_path: str) -> bool:
    """Configure Uninstall registry entries."""
    success = True

    # FFXI uninstall entry
    if not set_registry_value(UNINSTALL_FFXI_KEY, "InstallSource", ffxi_path + "\\"):
        success = False

    # PlayOnline uninstall entry
    if not set_registry_value(UNINSTALL_POL_KEY, "InstallSource", pol_path + "\\"):
        success = False

    return success


# ============================================================
# CONFIG FILE GENERATION
# ============================================================

def generate_map_lua(config: Dict[str, Any]) -> str:
    """Generate map.lua content based on user preferences."""
    template = '''-----------------------------------
-- MAP SERVER SETTINGS
-----------------------------------
-- Generated by FFXI Preservation Kit Installer
-----------------------------------

xi          = xi or {}
xi.settings = xi.settings or {}

xi.settings.map =
{
    MAX_TIME_LASTUPDATE = 60,
    SETVAR_RETRY_MAX = 3,
    PACKETGUARD_ENABLED = true,
    LIGHTLUGGAGE_BLOCK = 4,
    LEAK_EXT_DATA_ON_ITEM_MOVE = true,
    ENABLE_ITEM_RECYCLE_BIN = true,

    -- Auction House
    AH_BASE_FEE_SINGLE = 1,
    AH_BASE_FEE_STACKS = 4,
    AH_TAX_RATE_SINGLE = 1.0,
    AH_TAX_RATE_STACKS = 0.5,
    AH_MAX_FEE = 10000,
    AH_LIST_LIMIT = 7,

    ENMITY_CAP = 30000,

    -- EXP Settings (configured by installer)
    EXP_RATE = %(exp_rate)s,
    EXP_LOSS_RATE = 1.0,
    EXP_PARTY_GAP_PENALTIES = true,
    EXP_PARTY_GAP_NO_EXP = 0,

    CAPACITY_RATE = 1.0,
    VANADIEL_TIME_EPOCH = 0,
    FAME_MULTIPLIER = 2.00,
    EXP_RETAIN = 1.0,
    EXP_LOSS_LEVEL = 99,
    MINIMUM_LEVEL_CONQUEST_INFUENCE_LOSS = 6,
    LEVEL_SYNC_ENABLE = true,
    DISABLE_GEAR_SCALING = false,
    DISABLE_TREASURE_HUNTER_PROCS = false,
    ENABLE_AUTO_ATTACK_LUA = false,
    WS_POINTS_BASE = 5,
    WS_POINTS_SKILLCHAIN = 2,
    ALL_JOBS_WIDESCAN = true,
    BASE_SPEED = 50,
    SPEED_LIMIT = 80,
    MOUNT_SPEED = 80,
    ANIMATION_SPEED_DIVISOR = 1.0,
    MOB_RUN_SPEED_MULTIPLIER = 2.5,

    SKILLUP_CHANCE_MULTIPLIER = 2.0,
    CRAFT_CHANCE_MULTIPLIER = 1.0,
    SKILLUP_AMOUNT_MULTIPLIER = 2,
    CRAFT_AMOUNT_MULTIPLIER = 1,

    GARDEN_DAY_MATTERS = false,
    GARDEN_MOONPHASE_MATTERS = false,
    GARDEN_POT_MATTERS = false,
    GARDEN_MH_AURA_MATTERS = false,
    CRAFT_MODERN_SYSTEM = true,
    CRAFT_COMMON_CAP = 700,
    CRAFT_SPECIALIZATION_POINTS = 400,
    CRAFT_HQ_CHANCE_MULTIPLIER = 1.0,

    FISHING_ENABLE = false,
    FISHING_MIN_LEVEL = 1,
    FISHING_SKILL_MULTIPLIER = 1.0,
    SKILLUP_BLOODPACT = true,

    -- TP Multipliers
    MOB_TP_MULTIPLIER = 1.0,
    PET_TP_MULTIPLIER = 1.0,
    PLAYER_TP_MULTIPLIER = 1.0,
    TRUST_TP_MULTIPLIER = 1.0,
    FELLOW_TP_MULTIPLIER = 1.0,

    -- Mob Difficulty (configured by installer)
    NM_HP_MULTIPLIER = %(mob_hp)s,
    MOB_HP_MULTIPLIER = %(mob_hp)s,
    ALTER_EGO_HP_MULTIPLIER = 2.0,

    NM_MP_MULTIPLIER = 1.0,
    MOB_MP_MULTIPLIER = 1.0,
    ALTER_EGO_MP_MULTIPLIER = 2.0,

    SJ_MP_DIVISOR = 2.0,
    SUBJOB_RATIO = 1,
    INCLUDE_MOB_SJ = false,

    NM_STAT_MULTIPLIER = %(mob_stat)s,
    MOB_STAT_MULTIPLIER = %(mob_stat)s,
    ALTER_EGO_STAT_MULTIPLIER = 2.0,
    ALTER_EGO_SKILL_MULTIPLIER = 1.0,

    ABILITY_RECAST_MULTIPLIER = 1.0,
    BLOOD_PACT_SHARED_TIMER = false,
    DROP_RATE_MULTIPLIER = 2.0,
    MOB_GIL_MULTIPLIER = 1.0,
    ALL_MOBS_GIL_BONUS = 0,
    MAX_GIL_BONUS = 9999,
    MOB_NO_DESPAWN = false,
    MOB_ADDITIONAL_TIME_TO_DEAGGRO = 0,

    PARRY_OLD_SKILLUP_STYLE = false,
    BLOCK_OLD_SKILLUP_STYLE = false,
    GUARD_OLD_SKILLUP_STYLE = false,

    BATTLE_CAP_TWEAK = 0,
    LV_CAP_MISSION_BCNM = false,
    BCNM_ENABLE_EXPERIMENTAL = true,
    MAX_MERIT_POINTS = 30,
    YELL_COOLDOWN = 30,
    BLOCK_TELL_TO_HIDDEN_GM = false,
    PREVENT_UNENGAGED_WS = false,
    AUDIT_GM_CMD = false,

    AUDIT_CHAT = false,
    AUDIT_SAY = false,
    AUDIT_SHOUT = false,
    AUDIT_TELL = false,
    AUDIT_YELL = false,
    AUDIT_LINKSHELL = false,
    AUDIT_UNITY = false,
    AUDIT_PARTY = false,
    AUDIT_BALLISTA = false,
    AUDIT_ASSISTE = false,
    AUDIT_ASSISTJ = false,

    AUDIT_PLAYER_TRADES = false,
    AUDIT_PLAYER_BAZAAR = false,
    AUDIT_PLAYER_DBOX = false,
    AUDIT_PLAYER_VENDOR = false,

    HEALING_TICK_DELAY = 10,
    KEEP_JUGPET_THROUGH_ZONING = false,
    DESPAWN_JUGPETS_BELOW_MINIMUM_LEVEL = false,
    REPORT_LUA_ERRORS_TO_PLAYER_LEVEL = 6,
}
'''
    return template % config


def generate_main_lua(config: Dict[str, Any]) -> str:
    """Generate main.lua content based on user preferences."""
    template = '''-----------------------------------
-- MAIN SETTINGS
-----------------------------------
-- Generated by FFXI Preservation Kit Installer
-----------------------------------

xi = xi or {}
xi.settings = xi.settings or {}

xi.settings.main =
{
    SERVER_NAME = 'Preservation',

    SERVER_MESSAGE =
        'Welcome to your FFXI Preservation Server!\\n' ..
        'Configured for solo play enjoyment.',

    RESTRICT_CONTENT = 0,

    -- Enable all expansions
    ENABLE_COP = 1,
    ENABLE_TOAU = 1,
    ENABLE_WOTG = 1,
    ENABLE_ACP = 1,
    ENABLE_AMK = 1,
    ENABLE_ASA = 1,
    ENABLE_ABYSSEA = 1,
    ENABLE_SOA = 1,
    ENABLE_ROV = 1,
    ENABLE_TVR = 1,
    ENABLE_VOIDWATCH = 1,

    ENABLE_FIELD_MANUALS = 1,
    ENABLE_GROUNDS_TOMES = 1,
    ENABLE_SURVIVAL_GUIDE = 1,
    REGIME_WAIT = 1,
    FOV_REWARD_ALLIANCE = 0,
    GOV_REWARD_ALLIANCE = 1,

    ENABLE_DAILY_TALLY = 1,
    DAILY_TALLY_AMOUNT = 10,
    DAILY_TALLY_LIMIT = 50000,
    GOBBIE_BOX_MIN_AGE = 45,

    ASSIST_CHANNEL_ENABLED = true,
    ASSIST_CHANNEL_MEMBERSHIP_LENGTH = 240,
    ASSIST_CHANNEL_RETURNEE_LOGIN_GAP = 48,

    ENABLE_ROE = 1,
    ENABLE_ROE_TIMED = 1,
    ENABLE_EXCHANGE_LIMIT = 1,
    WEEKLY_EXCHANGE_LIMIT = 100000,

    CAP_CURRENCY_ACCOLADES = 99999,
    CAP_CURRENCY_BALLISTA = 2000,
    CAP_CURRENCY_SPARKS = 99999,
    CAP_CURRENCY_VALOR = 50000,

    ENABLE_MAGIAN_TRIALS = 1,
    ENABLE_VOIDWALKER = 1,
    ENABLE_MMM = 0,

    ENABLE_MONSTROSITY = 0,
    MONSTROSITY_INFAMY_RATIO = 0.1,
    MONSTROSITY_INFAMY_MESSAGING = 0,
    MONSTROSITY_TELEPORT_TO_FERETORY = 0,
    MONSTROSITY_TRIGGER_NPCS = 0,
    MONSTROSITY_DONT_WIPE_BUFFS = 0,
    MONSTROSITY_PVP_MODE = 0,
    MONSTROSITY_PVP_ZONE_BYPASS = 0,

    CASKET_DROP_RATE = 0.1,
    ABYSSEA_LIGHTS_DROP_RATE = 80,
    ABYSSEA_BONUSLIGHT_AMOUNT = 0,

    -- Character config (configured by installer)
    INITIAL_LEVEL_CAP = 99,
    MAX_LEVEL = 99,
    NORMAL_MOB_MAX_LEVEL_RANGE_MIN = 0,
    NORMAL_MOB_MAX_LEVEL_RANGE_MAX = 0,
    START_GIL = %(start_gil)s,
    START_INVENTORY = 80,
    NEW_CHARACTER_CUTSCENE = 0,
    SUBJOB_QUEST_LEVEL = 0,
    ADVANCED_JOB_LEVEL = 0,
    ALL_MAPS = 1,
    UNLOCK_OUTPOST_WARPS = 2,

    SHOP_PRICE = 1.000,
    GIL_RATE = 2.000,
    BAYLD_RATE = 2.000,
    EXP_RATE = %(exp_rate)s,
    CAPACITY_RATE = 1.000,
    BOOK_EXP_RATE = %(exp_rate)s,
    TABS_RATE = 2.000,
    ROE_EXP_RATE = %(exp_rate)s,
    SPARKS_RATE = 2.000,
    CURE_POWER = 1.000,
    ELEMENTAL_POWER = 1.000,
    DIVINE_POWER = 1.000,
    NINJUTSU_POWER = 1.000,
    BLUE_POWER = 1.000,
    DARK_POWER = 1.000,
    ITEM_POWER = 1.000,
    WEAPON_SKILL_POWER = 2.000,
    DELAY_REDUCTION_CAP = 0.80,

    TWO_HANDED_STR_ATTACK_MULTIPLIER = 1.0,
    HAND_TO_HAND_STR_ATTACK_MULTIPLIER = 1.0,
    ONE_HAND_MAIN_HAND_STR_ATTACK_MULTIPLIER = 0.75,
    ONE_HAND_OFF_HAND_STR_ATTACK_MULTIPLIER = 0.5,
    RANGED_STR_ATTACK_MULTIPLIER = 1.0,

    TWO_HANDED_DEX_ACCURACY_MULTIPLIER = 0.75,
    HAND_TO_HAND_DEX_ACCURACY_MULTIPLIER = 0.75,
    ONE_HAND_MAIN_HAND_DEX_ACCURACY_MULTIPLIER = 0.75,
    ONE_HAND_OFF_HAND_DEX_ACCURACY_MULTIPLIER = 0.75,
    RANGED_AGI_ACCURACY_MULTIPLIER = 0.75,
    PLAYER_ALLIES_VIT_DEF_MULTIPLIER = 1.5,

    USE_ADOULIN_WEAPON_SKILL_CHANGES = true,
    DISABLE_PARTY_EXP_PENALTY = false,
    ENABLE_IMMUNOBREAK = true,

    ENABLE_TRUST_CASTING = 1,
    ENABLE_TRUST_QUESTS = 1,
    ENABLE_TRUST_CUSTOM_ENGAGEMENT = 0,
    ENABLE_TRUST_ALTER_EGO_EXTRAVAGANZA = 0,
    ENABLE_TRUST_ALTER_EGO_EXTRAVAGANZA_ANNOUNCE = 0,
    ENABLE_TRUST_ALTER_EGO_EXPO = 0,
    ENABLE_TRUST_ALTER_EGO_EXPO_ANNOUNCE = 0,

    TRUST_ALTER_EGO_EXTRAVAGANZA_MESSAGE = '',
    TRUST_ALTER_EGO_EXPO_MESSAGE = '',

    HARVESTING_BREAK_CHANCE = 33,
    EXCAVATION_BREAK_CHANCE = 33,
    LOGGING_BREAK_CHANCE = 33,
    MINING_BREAK_CHANCE = 33,
    HARVESTING_RATE = 50,
    EXCAVATION_RATE = 50,
    LOGGING_RATE = 50,
    MINING_RATE = 50,
    DIGGING_RATE = 85,

    HEALING_TP_CHANGE = -100,

    COFFER_MAX_ILLUSION_TIME = 3600,
    COFFER_MIN_ILLUSION_TIME = 1800,
    CHEST_MAX_ILLUSION_TIME = 3600,
    CHEST_MIN_ILLUSION_TIME = 1800,

    NM_LOTTERY_CHANCE = 1.0,
    NM_LOTTERY_COOLDOWN = 1.0,

    ENABLE_GARRISON = true,
    GARRISON_LOCKOUT = 1800,
    GARRISON_TIME_LIMIT = 1800,
    GARRISON_ONCE_PER_WEEK = true,
    GARRISON_PARTY_LIMIT = 18,
    GARRISON_NATION_BYPASS = false,
    GARRISON_RANK = 2,

    BETWEEN_2DYNA_WAIT_TIME = 24,
    DYNA_MIDNIGHT_RESET = true,
    DYNA_LEVEL_MIN = 65,
    TIMELESS_HOURGLASS_COST = 500000,
    PRISMATIC_HOURGLASS_COST = 50000,
    CURRENCY_EXCHANGE_RATE = 100,
    ENABLE_EXCHANGE_100S_TO_1S = false,
    RELIC_2ND_UPGRADE_WAIT_TIME = 7200,
    RELIC_3RD_UPGRADE_WAIT_TIME = 3600,
    FREE_COP_DYNAMIS = 0,

    COSMO_CLEANSE_BASE_COST = 15000,

    AF1_QUEST_LEVEL = 40,
    AF2_QUEST_LEVEL = 50,
    AF3_QUEST_LEVEL = 50,
    OLDSCHOOL_G1 = false,
    OLDSCHOOL_G2 = false,
    FRIGICITE_TIME = 30,
    ASSAULT_MINIMUM = 1,

    STONESKIN_CAP = 350,
    BLINK_SHADOWS = 2,
    SPIKE_EFFECT_DURATION = 180,
    ELEMENTAL_DEBUFF_DURATION = 120,
    AQUAVEIL_COUNTER = 1,
    SNEAK_INVIS_DURATION_MULTIPLIER = 1,
    USE_OLD_CURE_FORMULA = false,
    USE_OLD_MAGIC_DAMAGE = false,

    EXPLORER_MOOGLE_LV = 10,
    HALLOWEEN_2005 = 0,
    HALLOWEEN_YEAR_ROUND = 0,
    EGG_HUNT = {
        START = { DAY = 6, MONTH = 4 },
        FINISH = { DAY = 17, MONTH = 4 },
        ERA_2006 = false,
        ERA_2007 = false,
        ERA_2008 = false,
        ERA_2009 = false,
        ERA_2013 = false,
        ERA_2014 = false,
        ERA_2015 = false,
        ERA_2018 = false,
        ERA_2019 = false,
        MINOR_REWARDS = true,
        BONUS_WORDS = { },
    },

    ENABLE_LOGIN_CAMPAIGN = 0,
    AUTO_FISHING_CONTEST = true,
    MAX_FAKE_ENTRIES = 15,

    RUNIC_DISK_SAVE = true,
    ENABLE_NYZUL_CASKETS = true,
    ENABLE_VIGIL_DROPS = true,
    ACTIVATE_LAMP_TIME = 6000,

    ENABLE_CHOCOBO_RAISING = false,
    DEBUG_CHOCOBO_RAISING = false,
    CHOCOBO_RAISING_STAT_POS_MULTIPLIER = 1.0,
    CHOCOBO_RAISING_STAT_NEG_MULTIPLIER = 1.0,
    CHOCOBO_RAISING_GIL_MULTIPLIER = 1.0,
    CHOCOBO_RAISING_DISABLE_RETIREMENT = false,
    CHOCOBO_RAISING_STAT_GROWTH_CAP = 512,

    ENABLE_SYNERGY = false,

    RIVERNE_PORTERS = 120,
    LANTERNS_STAY_LIT = 1200,
    ENABLE_COP_ZONE_CAP = 0,
    ALLOW_MULTIPLE_EXP_RINGS = 0,
    BYPASS_EXP_RING_ONE_PER_WEEK = 0,
    NUMBER_OF_DM_EARRINGS = 1,
    HOMEPOINT_TELEPORT = 1,
    DIG_ABUNDANCE_BONUS = 0,
    DIG_FATIGUE = 100,
    DIG_GRANT_BURROW = 0,
    DIG_GRANT_BORE = 0,
    ENM_COOLDOWN = 120,
    FORCE_SPAWN_QM_RESET_TIME = 300,
    EQUIP_FROM_OTHER_CONTAINERS = false,
    REGIME_REWARD_THRESHOLD = 15,
    PERSIST_SEAL_TIMERS = false,

    DISABLE_INACTIVITY_WATCHDOG = false,
    INACTIVITY_WATCHDOG_PERIOD = 2000,
}
'''
    return template % config


def generate_soloboost_code(config: Dict[str, Any]) -> str:
    """Generate SoloBoost code to inject into player.lua."""
    if not config.get("solo_boost", False):
        return ""

    return '''
    -- Solo Boost Mode (configured by installer)
    -- Applied to ALL players on login
    local soloBoostEnabled = true
    if soloBoostEnabled then
        -- HP/MP Boost (+200%)
        player:addStatusEffect(xi.effect.MAX_HP_BOOST, 200, 0, 0)
        player:addStatusEffect(xi.effect.MAX_MP_BOOST, 200, 0, 0)
        -- Stat boosts (+50 all)
        player:addMod(xi.mod.STR, 50)
        player:addMod(xi.mod.DEX, 50)
        player:addMod(xi.mod.VIT, 50)
        player:addMod(xi.mod.AGI, 50)
        player:addMod(xi.mod.INT, 50)
        player:addMod(xi.mod.MND, 50)
        player:addMod(xi.mod.CHR, 50)
        -- Combat boosts (+200)
        player:addMod(xi.mod.ACC, 200)
        player:addMod(xi.mod.ATT, 200)
        player:addMod(xi.mod.DEF, 200)
        -- Regen/Refresh
        player:addStatusEffect(xi.effect.REGEN, 100, 0, 0)
        player:addStatusEffect(xi.effect.REFRESH, 100, 0, 0)
    end
'''


# ============================================================
# INSTALLER GUI
# ============================================================

class InstallerApp:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title(f"{APP_NAME} Installer v{APP_VERSION}")
        self.root.geometry("600x700")
        self.root.resizable(False, False)

        # Try to set icon
        try:
            if getattr(sys, 'frozen', False):
                # Running as compiled exe
                icon_path = os.path.join(sys._MEIPASS, 'ffxi_icon.ico')
            else:
                icon_path = os.path.join(os.path.dirname(__file__), 'ffxi_icon.ico')
            if os.path.exists(icon_path):
                self.root.iconbitmap(icon_path)
        except:
            pass

        self.install_path = tk.StringVar(value=DEFAULT_INSTALL_PATH)
        self.xp_rate = tk.StringVar(value="4x (Fast)")
        self.mob_difficulty = tk.StringVar(value="Trivial (4x weaker)")
        self.start_gil = tk.StringVar(value="100,000 (Comfortable)")
        self.solo_boost = tk.BooleanVar(value=True)

        self.create_widgets()

    def create_widgets(self):
        # Main container with padding
        main_frame = ttk.Frame(self.root, padding="20")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # Title
        title_label = ttk.Label(main_frame, text=APP_NAME,
                                font=('Segoe UI', 18, 'bold'))
        title_label.pack(pady=(0, 5))

        subtitle_label = ttk.Label(main_frame,
                                   text="Solo Play Server Installer",
                                   font=('Segoe UI', 10))
        subtitle_label.pack(pady=(0, 20))

        # Pre-flight checks section
        checks_frame = ttk.LabelFrame(main_frame, text="System Requirements",
                                       padding="10")
        checks_frame.pack(fill=tk.X, pady=(0, 15))

        self.check_labels = {}
        checks = [
            ("windows", "Windows 10/11"),
            ("admin", "Administrator Privileges"),
            ("vcredist", "VC++ 2022 Runtime (x86)"),
            ("directplay", "DirectPlay Enabled")
        ]

        for check_id, check_name in checks:
            frame = ttk.Frame(checks_frame)
            frame.pack(fill=tk.X, pady=2)

            status_label = ttk.Label(frame, text="[ ? ]", width=6)
            status_label.pack(side=tk.LEFT)

            name_label = ttk.Label(frame, text=check_name)
            name_label.pack(side=tk.LEFT)

            self.check_labels[check_id] = status_label

        ttk.Button(checks_frame, text="Run Checks",
                   command=self.run_preflight_checks).pack(pady=(10, 0))

        # Installation path section
        path_frame = ttk.LabelFrame(main_frame, text="Installation Path",
                                     padding="10")
        path_frame.pack(fill=tk.X, pady=(0, 15))

        path_entry_frame = ttk.Frame(path_frame)
        path_entry_frame.pack(fill=tk.X)

        ttk.Entry(path_entry_frame, textvariable=self.install_path,
                  width=50).pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Button(path_entry_frame, text="Browse...",
                   command=self.browse_path).pack(side=tk.RIGHT, padx=(10, 0))

        # Game settings section
        settings_frame = ttk.LabelFrame(main_frame, text="Game Settings",
                                         padding="10")
        settings_frame.pack(fill=tk.X, pady=(0, 15))

        # XP Rate
        xp_frame = ttk.Frame(settings_frame)
        xp_frame.pack(fill=tk.X, pady=5)
        ttk.Label(xp_frame, text="XP Rate:", width=15).pack(side=tk.LEFT)
        xp_combo = ttk.Combobox(xp_frame, textvariable=self.xp_rate,
                                 values=list(XP_RATES.keys()), state="readonly")
        xp_combo.pack(side=tk.LEFT, fill=tk.X, expand=True)

        # Mob Difficulty
        mob_frame = ttk.Frame(settings_frame)
        mob_frame.pack(fill=tk.X, pady=5)
        ttk.Label(mob_frame, text="Mob Difficulty:", width=15).pack(side=tk.LEFT)
        mob_combo = ttk.Combobox(mob_frame, textvariable=self.mob_difficulty,
                                  values=list(MOB_DIFFICULTY.keys()), state="readonly")
        mob_combo.pack(side=tk.LEFT, fill=tk.X, expand=True)

        # Starting Gil
        gil_frame = ttk.Frame(settings_frame)
        gil_frame.pack(fill=tk.X, pady=5)
        ttk.Label(gil_frame, text="Starting Gil:", width=15).pack(side=tk.LEFT)
        gil_combo = ttk.Combobox(gil_frame, textvariable=self.start_gil,
                                  values=list(STARTING_GIL.keys()), state="readonly")
        gil_combo.pack(side=tk.LEFT, fill=tk.X, expand=True)

        # Solo Boost
        boost_frame = ttk.Frame(settings_frame)
        boost_frame.pack(fill=tk.X, pady=5)
        ttk.Checkbutton(boost_frame, text="Enable SoloBoost (HP/MP/Stats/Regen buffs on login)",
                        variable=self.solo_boost).pack(side=tk.LEFT)

        # Progress section
        progress_frame = ttk.LabelFrame(main_frame, text="Progress", padding="10")
        progress_frame.pack(fill=tk.X, pady=(0, 15))

        self.progress_var = tk.DoubleVar()
        self.progress_bar = ttk.Progressbar(progress_frame, variable=self.progress_var,
                                             maximum=100)
        self.progress_bar.pack(fill=tk.X)

        self.status_label = ttk.Label(progress_frame, text="Ready to install")
        self.status_label.pack(pady=(5, 0))

        # Buttons
        button_frame = ttk.Frame(main_frame)
        button_frame.pack(fill=tk.X, pady=(10, 0))

        self.install_button = ttk.Button(button_frame, text="Install",
                                          command=self.start_installation)
        self.install_button.pack(side=tk.RIGHT, padx=(10, 0))

        ttk.Button(button_frame, text="Exit",
                   command=self.root.quit).pack(side=tk.RIGHT)

        # Log area
        log_frame = ttk.LabelFrame(main_frame, text="Log", padding="10")
        log_frame.pack(fill=tk.BOTH, expand=True, pady=(15, 0))

        self.log_text = tk.Text(log_frame, height=8, wrap=tk.WORD,
                                 font=('Consolas', 9))
        self.log_text.pack(fill=tk.BOTH, expand=True)

        scrollbar = ttk.Scrollbar(self.log_text, command=self.log_text.yview)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.log_text.config(yscrollcommand=scrollbar.set)

    def log(self, message: str):
        """Add message to log."""
        self.log_text.insert(tk.END, message + "\n")
        self.log_text.see(tk.END)
        self.root.update()

    def update_status(self, message: str):
        """Update status label."""
        self.status_label.config(text=message)
        self.root.update()

    def update_progress(self, value: float):
        """Update progress bar."""
        self.progress_var.set(value)
        self.root.update()

    def set_check_status(self, check_id: str, passed: bool, message: str = None):
        """Update preflight check status."""
        if passed:
            self.check_labels[check_id].config(text="[ OK ]", foreground="green")
        else:
            self.check_labels[check_id].config(text="[FAIL]", foreground="red")
        if message:
            self.log(f"  {check_id}: {message}")

    def browse_path(self):
        """Open folder browser dialog."""
        path = filedialog.askdirectory(initialdir=self.install_path.get())
        if path:
            self.install_path.set(path)

    def run_preflight_checks(self):
        """Run all preflight checks."""
        self.log("Running preflight checks...")
        all_passed = True

        # Windows version
        win_ok, win_msg = check_windows_version()
        self.set_check_status("windows", win_ok, win_msg)
        if not win_ok:
            all_passed = False

        # Admin privileges
        admin_ok = is_admin()
        self.set_check_status("admin", admin_ok,
                              "Running as administrator" if admin_ok else "Not administrator")
        if not admin_ok:
            all_passed = False
            if messagebox.askyesno("Admin Required",
                                    "Administrator privileges are required.\n"
                                    "Restart as administrator?"):
                run_as_admin()

        # VC++ Runtime
        vc_ok = check_vcredist()
        self.set_check_status("vcredist", vc_ok,
                              "Installed" if vc_ok else "Not found")
        if not vc_ok:
            if messagebox.askyesno("VC++ Runtime Missing",
                                    "VC++ 2022 x86 Runtime is required.\n"
                                    "Download and install now?"):
                self.log("Installing VC++ Runtime...")
                if install_vcredist(lambda msg: self.update_status(msg)):
                    self.set_check_status("vcredist", True, "Installed successfully")
                else:
                    self.log("  Failed to install VC++ Runtime")
                    all_passed = False

        # DirectPlay
        dp_ok = check_directplay()
        self.set_check_status("directplay", dp_ok,
                              "Enabled" if dp_ok else "Disabled")
        if not dp_ok:
            if messagebox.askyesno("DirectPlay Disabled",
                                    "DirectPlay is required for FFXI.\n"
                                    "Enable it now?"):
                self.log("Enabling DirectPlay...")
                self.update_status("Enabling DirectPlay (this may take a moment)...")
                if enable_directplay():
                    self.set_check_status("directplay", True, "Enabled successfully")
                else:
                    self.log("  Failed to enable DirectPlay")
                    all_passed = False

        if all_passed:
            self.log("All preflight checks passed!")
            self.update_status("Ready to install")
        else:
            self.log("Some checks failed. Please resolve issues before installing.")
            self.update_status("Preflight checks incomplete")

        return all_passed

    def start_installation(self):
        """Start the installation process."""
        # Disable install button
        self.install_button.config(state=tk.DISABLED)

        # Run in thread to keep GUI responsive
        thread = threading.Thread(target=self.run_installation)
        thread.start()

    def run_installation(self):
        """Main installation routine."""
        try:
            self.log("=" * 50)
            self.log("Starting installation...")
            self.update_progress(0)

            install_path = self.install_path.get()
            ffxi_path = os.path.join(install_path, "FINAL FANTASY XI")
            pol_path = os.path.join(install_path, "SquareEnix", "PlayOnlineViewer")
            server_path = os.path.join(install_path, "landsandboat")

            # Build config from selections
            config = {
                "exp_rate": XP_RATES[self.xp_rate.get()],
                "mob_hp": MOB_DIFFICULTY[self.mob_difficulty.get()]["hp"],
                "mob_stat": MOB_DIFFICULTY[self.mob_difficulty.get()]["stat"],
                "start_gil": STARTING_GIL[self.start_gil.get()],
                "solo_boost": self.solo_boost.get()
            }

            # Step 1: Create directories
            self.update_status("Creating directories...")
            self.update_progress(10)
            os.makedirs(install_path, exist_ok=True)
            os.makedirs(ffxi_path, exist_ok=True)
            os.makedirs(pol_path, exist_ok=True)
            self.log(f"Created install directory: {install_path}")

            # Step 2: Check for existing FFXI installation or prompt for download
            self.update_status("Checking FFXI client...")
            self.update_progress(20)

            ffxi_dll = os.path.join(ffxi_path, "FFXi.dll")
            if not os.path.exists(ffxi_dll):
                self.log("FFXI client not found.")
                self.log("Please download FFXI from: https://www.playonline.com/ff11us/download/")
                self.log("Or copy existing FFXI files to: " + ffxi_path)
                messagebox.showinfo("FFXI Client Required",
                                     f"FFXI client files not found.\n\n"
                                     f"Please either:\n"
                                     f"1. Download from playonline.com\n"
                                     f"2. Copy existing installation to:\n"
                                     f"   {ffxi_path}\n\n"
                                     f"Required files: FFXi.dll, FFXiMain.dll, polcore.dll, etc.")
            else:
                self.log(f"Found FFXI client at: {ffxi_path}")

            # Step 3: Configure registry
            self.update_status("Configuring registry...")
            self.update_progress(40)

            self.log("Setting COM registrations...")
            if configure_com_registration(ffxi_path):
                self.log("  COM registrations configured successfully")
            else:
                self.log("  WARNING: Some COM registrations failed")

            self.log("Setting InstallFolder values...")
            if configure_install_folders(ffxi_path, pol_path):
                self.log("  InstallFolder configured successfully")
            else:
                self.log("  WARNING: InstallFolder configuration failed")

            self.log("Setting Uninstall registry...")
            if configure_uninstall_registry(ffxi_path, pol_path):
                self.log("  Uninstall registry configured successfully")
            else:
                self.log("  WARNING: Uninstall registry configuration failed")

            self.update_progress(50)

            # Step 4: Generate config files
            self.update_status("Generating configuration files...")
            self.update_progress(60)

            settings_path = os.path.join(server_path, "settings")
            os.makedirs(settings_path, exist_ok=True)

            # Write map.lua
            map_lua_path = os.path.join(settings_path, "map.lua")
            with open(map_lua_path, 'w', encoding='utf-8') as f:
                f.write(generate_map_lua(config))
            self.log(f"Generated: {map_lua_path}")

            # Write main.lua
            main_lua_path = os.path.join(settings_path, "main.lua")
            with open(main_lua_path, 'w', encoding='utf-8') as f:
                f.write(generate_main_lua(config))
            self.log(f"Generated: {main_lua_path}")

            self.update_progress(70)

            # Step 5: Inject SoloBoost if enabled
            if config["solo_boost"]:
                self.update_status("Configuring SoloBoost...")
                player_lua_path = os.path.join(server_path, "scripts", "globals", "player.lua")

                if os.path.exists(player_lua_path):
                    with open(player_lua_path, 'r', encoding='utf-8') as f:
                        content = f.read()

                    # Check if SoloBoost already exists
                    if "Solo Boost Mode" not in content:
                        # Find insertion point (before god mode)
                        insertion_marker = "    -- god mode"
                        if insertion_marker in content:
                            soloboost_code = generate_soloboost_code(config)
                            content = content.replace(
                                insertion_marker,
                                soloboost_code + "\n" + insertion_marker
                            )

                            with open(player_lua_path, 'w', encoding='utf-8') as f:
                                f.write(content)
                            self.log("Injected SoloBoost into player.lua")
                        else:
                            self.log("WARNING: Could not find injection point in player.lua")
                    else:
                        self.log("SoloBoost already present in player.lua")
                else:
                    self.log(f"WARNING: player.lua not found at {player_lua_path}")

            self.update_progress(80)

            # Step 6: Add Windows Defender exclusion
            self.update_status("Adding Defender exclusion...")
            if add_defender_exclusion(install_path):
                self.log(f"Added Defender exclusion for: {install_path}")
            else:
                self.log("WARNING: Could not add Defender exclusion")

            self.update_progress(85)

            # Step 7: Create shortcuts
            self.update_status("Creating shortcuts...")

            # Desktop shortcut
            desktop = os.path.join(os.environ["USERPROFILE"], "Desktop")
            desktop_shortcut = os.path.join(desktop, "Play FFXI.lnk")

            play_bat = os.path.join(install_path, "Play FFXI.bat")
            icon_path = os.path.join(install_path, "ffxi_icon.ico")

            # Create Play FFXI.bat if it doesn't exist
            if not os.path.exists(play_bat):
                bat_content = f'''@echo off
echo Starting FFXI Preservation Server...

cd /d "{server_path}"

:: Start server processes
start "" /B xi_connect.exe
timeout /t 2 /nobreak > nul
start "" /B xi_world.exe
timeout /t 2 /nobreak > nul
start "" /B xi_map.exe
timeout /t 2 /nobreak > nul
start "" /B xi_search.exe
timeout /t 3 /nobreak > nul

:: Launch client
cd /d "{ffxi_path}"
xiloader.exe --server 127.0.0.1 --hairpin

pause
'''
                with open(play_bat, 'w') as f:
                    f.write(bat_content)
                self.log(f"Created: {play_bat}")

            if create_shortcut(play_bat, desktop_shortcut, icon_path,
                               install_path, "Launch FFXI Preservation Server"):
                self.log(f"Created desktop shortcut: {desktop_shortcut}")
            else:
                self.log("WARNING: Could not create desktop shortcut")

            # Start Menu shortcut
            start_menu = os.path.join(os.environ["APPDATA"],
                                       "Microsoft", "Windows", "Start Menu", "Programs")
            start_menu_folder = os.path.join(start_menu, "FFXI Preservation")
            os.makedirs(start_menu_folder, exist_ok=True)

            start_shortcut = os.path.join(start_menu_folder, "Play FFXI.lnk")
            if create_shortcut(play_bat, start_shortcut, icon_path,
                               install_path, "Launch FFXI Preservation Server"):
                self.log(f"Created Start Menu shortcut")

            self.update_progress(100)

            # Done!
            self.log("=" * 50)
            self.log("Installation complete!")
            self.log("")
            self.log("Next steps:")
            self.log("1. Ensure FFXI client files are in:")
            self.log(f"   {ffxi_path}")
            self.log("2. Ensure LandSandBoat server files are in:")
            self.log(f"   {server_path}")
            self.log("3. Set up MariaDB database")
            self.log("4. Use 'Play FFXI' shortcut to launch")
            self.log("")
            self.update_status("Installation complete!")

            messagebox.showinfo("Installation Complete",
                                 "FFXI Preservation Kit has been configured!\n\n"
                                 "A 'Play FFXI' shortcut has been created on your desktop.\n\n"
                                 "Make sure your FFXI client and LandSandBoat server files "
                                 "are in place before launching.")

        except Exception as e:
            self.log(f"ERROR: {str(e)}")
            self.update_status(f"Error: {str(e)}")
            messagebox.showerror("Installation Error", str(e))

        finally:
            # Re-enable install button
            self.root.after(0, lambda: self.install_button.config(state=tk.NORMAL))

    def run(self):
        """Start the application."""
        self.root.mainloop()


# ============================================================
# MAIN
# ============================================================

def main():
    # Check for admin on startup
    if not is_admin():
        if messagebox.askyesno("Administrator Required",
                                f"{APP_NAME} requires administrator privileges.\n"
                                "Restart as administrator?"):
            run_as_admin()
        else:
            sys.exit(1)

    app = InstallerApp()
    app.run()


if __name__ == "__main__":
    main()
