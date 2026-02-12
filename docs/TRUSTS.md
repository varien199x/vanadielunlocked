# Trusts Guide

Trusts are NPC party members that make solo play viable in FFXI.

## What Are Trusts?

Trusts (also called "Alter Egos") are AI-controlled party members you can summon to fight alongside you. They:

- Fill party roles (tank, healer, damage dealer, support)
- Scale with your level
- Use abilities and magic automatically
- Despawn when you zone or dismiss them

## Getting Started with Trusts

### Unlock Trust Magic

1. **Complete the Tutorial**: Speak to any Trust NPC to begin
2. **Starter Trusts**: You'll receive your first trusts for free:
   - Kupipi (Healer)
   - Valaineral (Tank)
   - Mihli Aliapoh (Support)

### Trust NPCs by Starting City

| City | NPC | Location |
|------|-----|----------|
| San d'Oria | Gondebaud | Northern San d'Oria (E-8) |
| Bastok | Clarion Star | Bastok Mines (I-9) |
| Windurst | Wetata | Windurst Woods (J-10) |

## Summoning Trusts

1. Open your Magic menu
2. Select "Trust" category
3. Cast the trust you want

### Summoning Rules

- Maximum 3 trusts in a standard party
- Maximum 5 trusts with Unity ranking or Records of Eminence rewards
- Cannot summon in certain zones/battlefields
- Cannot summon while in a party with other players (by default)

## Recommended Trust Parties

### Early Game (Levels 1-30)
| Role | Trust | Notes |
|------|-------|-------|
| Tank | Valaineral | Reliable, learns Sentinel |
| Healer | Kupipi | Cures and some support |
| DPS | Tenzen | Good damage early |

### Mid Game (Levels 30-75)
| Role | Trust | Notes |
|------|-------|-------|
| Tank | Amchuchu | PLD/BLU, great enmity |
| Healer | Apururu (UC) | Strong heals, Shell |
| Support | Qultada | Corsair rolls buff the party |
| DPS | Zeid II | Dark Knight, high damage |
| DPS | Shantotto II | Black Mage nukes |

### End Game (Levels 75-99)
| Role | Trust | Notes |
|------|-------|-------|
| Tank | August | Best trust tank |
| Healer | Yoran-Oran (UC) | SCH healer, best overall |
| Support | Uka Totlihn | Geomancer buffs |
| Support | Koru-Moru | RDM refresh/haste |
| DPS | Selh'teus | Very high damage |

## Trust Categories

### Tanks
- **Valaineral** - Starter tank, solid
- **Trion** - San d'Oria, good enmity
- **Amchuchu** - Paladin, excellent
- **August** - Best tank in game

### Healers
- **Kupipi** - Starter healer
- **Mihli Aliapoh** - White Mage
- **Apururu (UC)** - Unity version, very good
- **Yoran-Oran (UC)** - Scholar, best healer

### Support
- **Joachim** - Bard songs
- **Koru-Moru** - RDM refresh/haste
- **Qultada** - COR rolls
- **Uka Totlihn** - GEO bubbles

### Damage Dealers
- **Tenzen** - Samurai
- **Shantotto II** - BLM nukes
- **Zeid II** - DRK damage
- **Selh'teus** - Endgame DPS

## Obtaining More Trusts

### Records of Eminence
Complete RoE objectives to earn Trust: ciphers

### Unity Concord
Join a Unity and accumulate accolades for Unity trusts (UC versions)

### Story Missions
Complete main storylines to unlock story character trusts

### Events
Seasonal events (Alter Ego Extravaganza) offer additional trusts

## Trust Behavior

### Auto-Engage
Trusts automatically engage enemies you attack.

### Ability Usage
- Tanks use enmity abilities and defensive cooldowns
- Healers cure at ~75% HP and below
- Support jobs buff and debuff automatically
- DPS use weapon skills when TP is available

### Trust AI Quirks
- Trusts don't always use abilities optimally
- Some trusts are better than others at the same role
- Trusts won't use items or food

## Tips for Using Trusts

1. **Summon your tank first** - They'll engage and hold hate
2. **Let the tank build enmity** - Wait a few seconds before attacking
3. **Healer trusts are reactive** - They heal after damage, not preemptively
4. **Position matters** - Some abilities are frontal cones
5. **Dismiss and re-summon** - Refreshes their HP/MP if needed

## Enabling All Trusts (Server Config)

If you want all trusts available without quests:

In `settings/main.lua`:
```lua
ENABLE_TRUST_QUESTS = 0,  -- 0 = all trusts unlocked
```

## Trust Commands

### Dismiss Individual Trust
Target the trust and use `/dismiss`

### Dismiss All Trusts
Type `/refa all` in chat

### Release Trust
`/releasetrust` or use the Trust menu

## Troubleshooting

**"You cannot use Trust magic here"**
- Some zones don't allow trusts
- Check if you're in a restricted area

**"Unable to cast magic"**
- You may need to complete the initial trust quest
- Check if trusts are enabled on your server

**Trusts not healing**
- Healer trusts have MP limits
- Dismiss and re-summon to restore MP
- Some healers won't heal until HP drops below threshold

**Trusts not attacking**
- Make sure you've engaged the enemy
- Tank trusts may be waiting to build enmity
