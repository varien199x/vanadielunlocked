# Customization Guide

Fine-tune your FFXI server experience.

## Configuration Files

Your server settings are stored in Lua files under `landsandboat/settings/`:

| File | Purpose |
|------|---------|
| `main.lua` | Game content, XP rates, starting conditions |
| `map.lua` | Map server settings, mob stats, drop rates |
| `login.lua` | Login server settings |
| `network.lua` | Network configuration |

## Common Settings

### Experience Rate

In `settings/map.lua`:
```lua
EXP_RATE = 4.0,  -- 4x XP from kills
```

In `settings/main.lua`:
```lua
EXP_RATE = 4.0,        -- 4x XP from scripts
BOOK_EXP_RATE = 4.0,   -- 4x XP from FoV/GoV
ROE_EXP_RATE = 4.0,    -- 4x XP from Records of Eminence
```

### Mob Difficulty

In `settings/map.lua`:
```lua
-- HP Multipliers (0.25 = 4x weaker)
MOB_HP_MULTIPLIER = 0.25,
NM_HP_MULTIPLIER = 0.25,

-- Stat Multipliers
MOB_STAT_MULTIPLIER = 0.25,
NM_STAT_MULTIPLIER = 0.25,
```

### Starting Character

In `settings/main.lua`:
```lua
START_GIL = 100000,           -- Starting money
START_INVENTORY = 80,         -- Inventory slots
INITIAL_LEVEL_CAP = 99,       -- Level cap
SUBJOB_QUEST_LEVEL = 0,       -- 0 = start with subjob
ADVANCED_JOB_LEVEL = 0,       -- 0 = start with all jobs
ALL_MAPS = 1,                 -- 1 = start with all maps
UNLOCK_OUTPOST_WARPS = 2,     -- 2 = all warps including Tu'Lia
```

### Drop Rates

In `settings/map.lua`:
```lua
DROP_RATE_MULTIPLIER = 2.0,   -- 2x drop rates
MOB_GIL_MULTIPLIER = 1.0,     -- Gil from mobs
CASKET_DROP_RATE = 0.1,       -- 10% chance for treasure caskets
```

## SoloBoost System

SoloBoost applies automatic buffs when you log in. It's configured in `scripts/globals/player.lua`.

### Default SoloBoost Settings

```lua
-- HP/MP Boost (+200% = 3x total)
player:addStatusEffect(xi.effect.MAX_HP_BOOST, 200, 0, 0)
player:addStatusEffect(xi.effect.MAX_MP_BOOST, 200, 0, 0)

-- Stat boosts (+50 to each)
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
```

### Disabling SoloBoost

In `scripts/globals/player.lua`, find:
```lua
local soloBoostEnabled = true
```

Change to:
```lua
local soloBoostEnabled = false
```

### Customizing SoloBoost

Adjust the numbers to your preference:

| Value | Effect |
|-------|--------|
| `MAX_HP_BOOST, 100` | +100% HP (2x total) |
| `MAX_HP_BOOST, 200` | +200% HP (3x total) |
| `MAX_HP_BOOST, 300` | +300% HP (4x total) |
| `xi.mod.STR, 25` | +25 STR |
| `xi.mod.STR, 50` | +50 STR |
| `xi.effect.REGEN, 50` | 50 HP/tick |
| `xi.effect.REFRESH, 50` | 50 MP/tick |

## Trust Settings

In `settings/main.lua`:
```lua
ENABLE_TRUST_CASTING = 1,     -- Allow trusts
ENABLE_TRUST_QUESTS = 1,      -- Require quests (0 = all unlocked)
```

## Crafting Settings

In `settings/map.lua`:
```lua
SKILLUP_CHANCE_MULTIPLIER = 2.0,  -- Faster skill-ups
CRAFT_CHANCE_MULTIPLIER = 1.0,    -- Craft success rate
CRAFT_HQ_CHANCE_MULTIPLIER = 1.0, -- HQ chance
```

## Movement Speed

In `settings/map.lua`:
```lua
BASE_SPEED = 50,     -- Default walking speed
SPEED_LIMIT = 80,    -- Max speed with buffs
MOUNT_SPEED = 80,    -- Mount speed
```

## Applying Changes

After editing configuration files:

1. **Lua files** (`main.lua`, `map.lua`): Restart `xi_map.exe`
2. **Player scripts** (`player.lua`): Takes effect on next login
3. **Database changes**: May require server restart

### Quick Restart Script

Create `restart_map.bat`:
```batch
@echo off
taskkill /IM xi_map.exe /F
timeout /t 2
cd /d C:\FFXI\landsandboat
start "" xi_map.exe
```

## GM Commands

If you need to make on-the-fly changes, use GM commands:

1. Set GM level in database:
   ```sql
   UPDATE chars SET gmlevel = 5 WHERE charname = 'YourCharacter';
   ```

2. Common GM commands (type in game chat):
   ```
   !setlevel 99
   !addgil 1000000
   !additem 65535
   !speed 100
   !hp 9999
   ```

See LandSandBoat wiki for full GM command list.
