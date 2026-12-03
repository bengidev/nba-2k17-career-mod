# NBA 2K17 Offline MyCAREER Customization Mod

Offline MyCAREER customization suite for **NBA 2K17 (PC / CrossOver / Wine)** combining:
1. **Offline Currency & Upgrade Patcher** (`patch_nba2k17_offline_currency.py`) — enables offline Skill Points/VC upgrades and attribute caps without 2K servers.
2. **In-Process `dinput8.dll` Proxy** (`mod_src/`) — runtime memory patches + atomic file IPC (`NBA 2K17/mod_ipc/`).
3. **Python CLI & Local Web Studio** (`nba2k17_mod.py`, `mod_cli/`) — searchable localized dropdowns, 1-click **NBA Superstar Packs**, save backups, and runtime unlock toggles.

## Features
- **Runtime Unlocks:**
  - `IsAnimationOwned` (`0x140bf69a0`): unlocks all animations in `MyPLAYER INVENTORY` & Store.
  - `ValidateClothes` (`0x1407a0510`): bypasses accessory & shoe restrictions.
  - `TattooMenuGate` (`0x140d273bc`) + 1,163 owned tattoo entries spoofed.
  - `NavMenuOfflineGate` (`0x1407a9528`): unlocks offline `MyPLAYER INVENTORY` & `MyPLAYER STORE` menus.
- **Full MyCAREER Sync:** Writes animations to `PLAYERDATA` (`GetMyCareerPlayer()` + `UserData + 0x118`) and `CareerData` (`0x6a7f0..0x6a8fc`) so edits persist across MyCOURT, Inventory, and games.
- **95 Localized Slots:** 44 animations (including all 10 `NBA DRIBBLE MOVES` slots), 19 accessories, 32 colors, 182+ retail shoes, and 1,163 tattoos.
- **10 Built-in NBA Superstar Packs:** Michael Jordan, Kobe Bryant, Stephen Curry, LeBron James, Kevin Durant, Kyrie Irving, Russell Westbrook, James Harden, Dwyane Wade, and Shaquille O'Neal.

## Requirements
- **Python 3.10+** (stdlib only, no third-party pip packages required)
- **MinGW-w64** (`x86_64-w64-mingw32-gcc`) to compile `dinput8.dll`
- **CrossOver / Wine** (macOS) or Windows

## Quick Start
```bash
# 1. Apply offline currency patches to NBA2K17.exe (creates NBA2K17.exe.bak)
python3 patch_nba2k17_offline_currency.py

# 2. Build dinput8.dll and configure Wine DLL override
python3 nba2k17_mod.py setup

# 3. Launch NBA 2K17, load MyCAREER, then start the Web Studio
python3 nba2k17_mod.py ui
```

## Running Tests
```bash
python3 -m unittest discover -s tests -v
python3 test_patch_nba2k17.py
```
