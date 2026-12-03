# NBA 2K17 Offline MyCAREER Customization Suite Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a reversible, CrossOver-safe offline MyCAREER customization suite (Animations, Accessories, Shoes, Tattoos) for NBA 2K17 PC (Patch 1.12 CODEX on macOS `arm64`) using an in-process MinGW `dinput8.dll` proxy and a stdlib-only macOS Python CLI over atomic file IPC with a Live-Game RAM Catalog Cache.

**Architecture:** Single-export `dinput8.dll` proxy compiled via `x86_64-w64-mingw32-gcc` loaded directly by `NBA2K17.exe` (`0x1412e2040`), applying synchronous startup runtime patches from `NBA 2K17/mod_ipc/config.json` and servicing atomic `command.json` -> `response.json` IPC requests from `nba2k17_mod.py` (Python 3 stdlib). Edits mutate `PLAYERDATA`/`UserDataTattoos` in-memory using verified engine getters/setters and persist via the game's native save flow.

**Tech Stack:** C11 (`/opt/homebrew/bin/x86_64-w64-mingw32-gcc`, Win32 API only, zero third-party C libs), Python 3 (`/opt/homebrew/bin/python3`, stdlib only + `unittest`), macOS CrossOver (`Windows 10 Bottle`).

**Spec:** `docs/superpowers/specs/2026-12-02-nba2k17-offline-customization-design.md`

---

## Global Constraints

- Workspace root is `/Users/beng/Library/Application Support/CrossOver/Bottles/Windows 10 Bottle/drive_c/Games/NBA.2K17-SteamRIP.com` (NOT a git repository — skip `git commit` steps; use atomic writes `*.tmp` -> `os.replace` and `.bak` backups instead).
- Target executable: `NBA 2K17/NBA2K17.exe` (`65,101,904` B, Patch 1.12 CODEX; original `.bak` SHA-256 `26c318a652aab89d7c8ac8607707d030fa56471f90dcd3b8d819c6203bdd4f42`). Do NOT alter `NBA2K17.exe` on disk; `python3 patch_nba2k17_offline_currency.py --status` and `python3 -m unittest test_patch_nba2k17.py` must continue to pass cleanly.
- CrossOver bottle `user.reg`: `/Users/beng/Library/Application Support/CrossOver/Bottles/Windows 10 Bottle/user.reg`.
- Saves directory: `/Users/beng/Library/Application Support/CrossOver/Bottles/Windows 10 Bottle/drive_c/users/Public/Documents/Steam/CODEX/385760/remote/`.
- Proxy DLL path: `NBA 2K17/dinput8.dll`; IPC directory: `NBA 2K17/mod_ipc/` (`config.json`, `command.json`, `response.json`, `status.json`, `roster_dump.json`, `catalog_cache.json`, `presets/`, `mod_debug.log`).
- All verified VAs on ImageBase `0x140000000` (compute runtime addresses as `(uintptr_t)GetModuleHandleA(NULL) + (VA - 0x140000000)` to remain ASLR-safe):
  - `VCController_DINPUT_GetDirectInput8Create`: `0x1412e2040`
  - `GetMyPlayer`: `0x140bc8060` (`[0x149516258]`), `GetPlayerCount`: `0x1409a9810`, `GetPlayerByIndex`: `0x1409a9ec0`
  - `GetPlayerProperty`: `0x140d241f0`, `SetPlayerProperty`: `0x140d800e0`
  - `GetUserData`: `0x1407964d0` (`0x146018d40`, valid if `[0x146177ec8] != -1`), `USERDATA_MYPLAYER` offset `+0xdcb0`, `USERDATA_MYPLAYER::ValidateClothes`: `0x1407a0510`
  - `ONLINE_STORE_INV_ARR`: `0x143c03130`, `ONLINE_STORE_INV_COUNT`: `0x144bb4a70` (Phase 4 minimal owned-tattoo spoof fallback boundary only)
  - 43 verified Animation/Dunk getter/setter pairs (`0x14017c450`..`0x14017d140` / `0x1404e3180`..`0x1404e3640`, `0x1409dd3d0`, `0x1409dd170`) with exact max counts (`0x5`, `0xdb`, `0xc3`, `0x4`, `0x9a`, `0x31`, `0x16`, `0x21`, `0x13`, `0xf`, `0xa`, `0x10`, `0x3`, `0xc`, `0x11`, `0xd`, `0x1a`, `0x19`, `0xf`, `0xc`, `0x11`, `0xc`, `0x16`, 15x `0x5d`, 2x `0x52`, `0x1f`, 2x `0x2`)
  - 20 verified Accessory slots (`PLAYERDATA` `+0x138..+0x144` via `0x1405565c0` & `0x14055cbd0`) + 32 Accessory Color getters (`0x14017cce0`...) & setters (`0x14057acc0`...)
  - Local tattoo texture paths hardcoded in `.rdata` starting at `0x141b77970` (167 paths referenced at `0x140a6bb30`)

## Review Focus

1. **Main-menu / No MyCAREER loaded (`GetMyPlayer() == NULL` or `GetPlayerCount() == 0`):** DLL returns `{"ok":false,"error":"myplayer_not_loaded"}` without crashing; CLI surfaces clear error. *(Pinned in Task 2 & Task 4.)*
2. **CrossOver `user.reg` existing entries (`"nvapi64"=""`) or CRLF/header formatting corrupted during setup/uninstall:** Must preserve unrelated keys, back up once to `user.reg.nba2k17mod.bak` without clobbering, and revert cleanly on `uninstall`. *(Pinned in Task 1.)*
3. **Game not running or stale `response.json` with old `req_id`:** CLI must strictly match `req_id`, time out cleanly with actionable message, and never accept stale responses. *(Pinned in Task 2.)*
4. **Missing `config.json` on first launch or unexpected original bytes at a runtime patch target:** Missing `config.json` auto-initializes defaults (`true, true, true`) synchronously before save load; byte mismatch aborts only that patch, logs mismatch in `mod_debug.log`, and never corrupts code. *(Pinned in Task 3 & Task 7.)*
5. **Catalog lookup before first live game run (`catalog_cache.json` missing) & tattoo multi-slot overflow/invalid zone:** CLI gracefully reports first-run prerequisite while allowing local `.rdata` tattoo search and numeric IDs; `tattoos inject` returns `slots_full` / `invalid_zone` instead of overflowing `UserDataTattoos`. *(Pinned in Task 4, Task 6, & Task 9.)*

---

## File Structure

- `mod_src/dinput8.def` — MinGW DLL export definition exposing `DirectInput8Create`.
- `mod_src/dinput8_proxy.c` — `DllMain`, `DirectInput8Create` pass-through, process/binary fingerprint check, synchronous startup patch trigger, worker thread lifecycle.
- `mod_src/mem_patch.h` / `mod_src/mem_patch.c` — Safe `VirtualProtect` byte-verified patcher & unpatcher with logging.
- `mod_src/mod_ipc.h` / `mod_src/mod_ipc.c` — Minimal dependency-free C JSON parser/serializer, `config.json` loader/saver, atomic `command.json` -> `response.json` & `status.json` writer.
- `mod_src/game_api.h` / `mod_src/game_api.c` — ASLR-safe VA resolver, `GetMyPlayer`, `GetPlayerCount`, `GetPlayerByIndex`, player name reader, `roster_dump.json` & `catalog_cache.json` exporter.
- `mod_src/mod_animations.h` / `mod_src/mod_animations.c` — Phase 2: 43-entry animation/dunk table, `anim_get`/`anim_set`/`anim_copy`, animation name dump.
- `mod_src/mod_accessories_shoes.h` / `mod_src/mod_accessories_shoes.c` — Phase 3: `PLAYER_APPEARANCE_*`, 32 accessory colors, shoe fields, `ValidateClothes`/MyCAREER strip bypasses, shoe/accessory RAM dump.
- `mod_src/mod_tattoos.h` / `mod_src/mod_tattoos.c` — Phase 4: offline `Tattoos` menu gate patch, `UserDataTattoos` slot reader/writer, minimal owned-tattoo spoof fallback, tattoo catalog export.
- `mod_cli/wine_reg.py` — CrossOver `user.reg` `[Software\\Wine\\DllOverrides]` safe backup, `"dinput8"="native,builtin"` installer, and restorer.
- `mod_cli/save_backup.py` — Timestamped backup & restore for `CODEX/385760/remote/`.
- `mod_cli/ipc_client.py` — Atomic `command.json` writer, `req_id` response poller, `config.json` & `presets/*.json` manager.
- `mod_cli/build_dll.py` — `x86_64-w64-mingw32-gcc` build & deploy driver for `NBA 2K17/dinput8.dll`.
- `mod_cli/catalog.py` — `catalog_cache.json` & `.rdata` tattoo fallback resolver (name/brand/zone search).
- `nba2k17_mod.py` — Main stdlib-only macOS CLI entry point.
- `tests/test_wine_reg.py`, `tests/test_save_backup.py`, `tests/test_ipc_client.py`, `tests/test_build_dll.py`, `tests/test_catalog_and_cli.py` — `unittest` suite.

---

## Phase 1: Foundation & Proxy Bridge

### Task 1: CrossOver `user.reg` DllOverride Manager & Save Backup/Restore

**Files:**
- Create: `mod_cli/__init__.py`
- Create: `mod_cli/wine_reg.py`
- Create: `mod_cli/save_backup.py`
- Test: `tests/test_wine_reg.py`
- Test: `tests/test_save_backup.py`

**Interfaces:**
- Consumes: CrossOver `user.reg` path, `CODEX/385760/remote/` path.
- Produces:
  - `mod_cli.wine_reg.install_dinput8_override(reg_path: Path, backup_path: Path) -> str`
  - `mod_cli.wine_reg.restore_user_reg(reg_path: Path, backup_path: Path) -> str`
  - `mod_cli.save_backup.backup_saves(remote_dir: Path, backup_root: Path) -> Path`
  - `mod_cli.save_backup.restore_saves(backup_dir: Path, remote_dir: Path) -> list[str]`

- [ ] **Step 1: Write failing tests in `tests/test_wine_reg.py` and `tests/test_save_backup.py`**
  - `test_install_preserves_existing_overrides_and_creates_single_backup`: assert `"nvapi64"=""` remains intact, `"dinput8"="native,builtin"` is added under `[Software\\Wine\\DllOverrides]`, and `user.reg.nba2k17mod.bak` is not clobbered on a second call.
  - `test_restore_reverts_exact_bytes`: assert `restore_user_reg` restores original `user.reg` byte-for-byte.
  - `test_backup_and_restore_saves`: assert `userdata` and `userdatatattoos` are copied atomically to a timestamped directory and restored cleanly.
- [ ] **Step 2: Run tests to verify they fail**
  - Run: `python3 -m unittest tests/test_wine_reg.py tests/test_save_backup.py -v`
  - Expected: FAIL (`ModuleNotFoundError: No module named 'mod_cli'`).
- [ ] **Step 3: Implement `mod_cli/wine_reg.py` and `mod_cli/save_backup.py`**
  - Preserve Wine header, CRLF/LF line endings, and existing `[Software\\Wine\\DllOverrides]` keys; write via `.tmp` + `os.replace`.
- [ ] **Step 4: Run tests to verify they pass**
  - Run: `python3 -m unittest tests/test_wine_reg.py tests/test_save_backup.py -v`
  - Expected: PASS (all tests OK).

### Task 2: Atomic File IPC Client, `config.json`, & Preset Storage

**Files:**
- Create: `mod_cli/ipc_client.py`
- Test: `tests/test_ipc_client.py`

**Interfaces:**
- Consumes: `NBA 2K17/mod_ipc/` directory path.
- Produces:
  - `mod_cli.ipc_client.IPCClient(ipc_dir: Path, timeout_sec: float = 5.0)`
  - `.send_command(cmd: str, payload: dict | None = None) -> dict`
  - `.read_status() -> dict | None`
  - `.load_config() -> dict` / `.save_config(cfg: dict) -> None`
  - `.save_preset(name: str, data: dict) -> Path` / `.load_preset(name: str) -> dict` / `.list_presets() -> list[str]`

- [ ] **Step 1: Write failing tests in `tests/test_ipc_client.py`**
  - `test_send_command_matches_req_id_and_ignores_stale_response`: pre-seed `response.json` with old `req_id`, then update with matching `req_id` from a background thread; assert `send_command` returns only the matching response.
  - `test_send_command_timeout_raises_clear_error`: assert `TimeoutError` is raised when no matching `response.json` arrives.
  - `test_default_config_and_myplayer_not_loaded_error`: assert missing `config.json` yields `{"bypass_accessory_restrictions": True, "bypass_shoe_restrictions": True, "unlock_tattoos_menu": True}`, and `{"ok": False, "error": "myplayer_not_loaded"}` propagates cleanly.
  - `test_preset_save_load_list`: assert `presets/<name>.json` round-trips cleanly.
- [ ] **Step 2: Run tests to verify they fail**
  - Run: `python3 -m unittest tests/test_ipc_client.py -v`
  - Expected: FAIL (`ModuleNotFoundError`).
- [ ] **Step 3: Implement `mod_cli/ipc_client.py`**
  - Use UUID/timestamp `req_id`, atomic write `command.json.tmp` -> `os.replace`, 50ms poll interval.
- [ ] **Step 4: Run tests to verify they pass**
  - Run: `python3 -m unittest tests/test_ipc_client.py -v`
  - Expected: PASS.

### Task 3: Core `dinput8.dll` Proxy, Safe Runtime Patch Engine, C IPC Loop, & MinGW Build Driver

**Files:**
- Create: `mod_src/dinput8.def`
- Create: `mod_src/mem_patch.h`, `mod_src/mem_patch.c`
- Create: `mod_src/mod_ipc.h`, `mod_src/mod_ipc.c`
- Create: `mod_src/dinput8_proxy.c`
- Create: `mod_cli/build_dll.py`
- Test: `tests/test_build_dll.py`

**Interfaces:**
- Consumes: `x86_64-w64-mingw32-gcc`, `NBA 2K17/mod_ipc/config.json`.
- Produces:
  - `NBA 2K17/dinput8.dll` (PE32+ x86-64 DLL exporting `DirectInput8Create`)
  - `mem_patch_apply(uintptr_t va, const uint8_t *orig, const uint8_t *patched, size_t len, const char *name) -> int`
  - `mod_ipc_log(const char *fmt, ...)` and `mod_ipc_poll_once(...)`
  - `mod_cli.build_dll.build_dinput8_dll(src_dir: Path, out_dll: Path) -> Path`

- [ ] **Step 1: Write failing test in `tests/test_build_dll.py`**
  - `test_build_dinput8_dll_produces_valid_pe64_with_directinput8create`: compile into a temp path, verify `MZ`/`PE` x86-64 magic and `DirectInput8Create` export string.
- [ ] **Step 2: Run test to verify it fails**
  - Run: `python3 -m unittest tests/test_build_dll.py -v`
  - Expected: FAIL (`ModuleNotFoundError`).
- [ ] **Step 3: Implement `mod_src/` core files (`dinput8.def`, `mem_patch.c/.h`, `mod_ipc.c/.h`, `dinput8_proxy.c`) and `mod_cli/build_dll.py`**
  - `dinput8_proxy.c` loads `%SystemRoot%\System32\dinput8.dll` via `GetSystemDirectoryA`, verifies `NBA2K17.exe` process name + PE timestamp `0x58dece37`, ensures `mod_ipc/config.json` exists with defaults (`true, true, true`), applies enabled startup patches synchronously, then spawns the IPC worker thread.
- [ ] **Step 4: Run test to verify it passes**
  - Run: `python3 -m unittest tests/test_build_dll.py -v`
  - Expected: PASS.

### Task 4: Live Game Bridge (`game_api`), Catalog Resolver, CLI Core, & Phase 1 CrossOver Smoke Test

**Files:**
- Create: `mod_src/game_api.h`, `mod_src/game_api.c`
- Create: `mod_cli/catalog.py`
- Create: `nba2k17_mod.py`
- Test: `tests/test_catalog_and_cli.py`

**Interfaces:**
- Consumes: `mod_cli/wine_reg.py`, `mod_cli/save_backup.py`, `mod_cli/ipc_client.py`, `mod_cli/build_dll.py`, `game_api` VAs (`0x140bc8060`, `0x1409a9810`, `0x1409a9ec0`).
- Produces:
  - `game_api_get_myplayer() -> void*`, `game_api_get_player_count() -> int`, `game_api_get_player(int idx) -> void*`, `game_api_dump_roster(...)`
  - `mod_cli.catalog.CatalogResolver(cache_path: Path, exe_path: Path | None)`
  - `nba2k17_mod.py` CLI (`setup`, `uninstall`, `status`, `backup-saves`, `restore-saves`, `roster`, `catalog refresh`)

- [ ] **Step 1: Write failing tests in `tests/test_catalog_and_cli.py`**
  - `test_catalog_missing_cache_reports_first_run_and_allows_rdata_tattoos`: assert missing `catalog_cache.json` returns clear first-run message for shoes/animations while still listing the 167 `.rdata` tattoo paths from `NBA2K17.exe.bak`.
  - `test_cli_status_and_roster_parsing`: mock `IPCClient` responses and verify `status` & `roster --search` output.
- [ ] **Step 2: Run test to verify it fails**
  - Run: `python3 -m unittest tests/test_catalog_and_cli.py -v`
  - Expected: FAIL.
- [ ] **Step 3: Implement `mod_src/game_api.c/.h`, `mod_cli/catalog.py`, and `nba2k17_mod.py` core**
- [ ] **Step 4: Run unit tests & Phase 1 CrossOver Live Smoke Verification**
  - Run: `python3 -m unittest discover -s tests -v` -> PASS.
  - Run: `python3 nba2k17_mod.py setup`, launch NBA 2K17 in CrossOver, run `python3 nba2k17_mod.py status` and `python3 nba2k17_mod.py roster --search "Curry"` -> verify `status.json` and `roster_dump.json` populate without crashing.

---

## Phase 2: Animations Module

### Task 5: C Animations & Dunk Packages Module

**Files:**
- Create: `mod_src/mod_animations.h`, `mod_src/mod_animations.c`
- Modify: `mod_src/mod_ipc.c`, `mod_cli/build_dll.py`

**Interfaces:**
- Consumes: `game_api_get_myplayer()`, `game_api_get_player()`, `mod_ipc`.
- Produces:
  - `anim_handle_get()`, `anim_handle_set(field, value)`, `anim_handle_copy(src_idx, categories)`
  - `anim_dump_catalog(...)` -> populates `"animations"` section of `catalog_cache.json`.

- [ ] **Step 1: Implement `mod_src/mod_animations.h/.c` with all 43 verified `SIG_*` & `PLAYERDATA_DUNK_PACKAGE` getter/setter VAs and max bounds**
  - Categories: `jumpshot` (`SIG_SHOT_JUMPER`, `SIG_SHOT_RELEASE`, `SIG_SHOT_TIMING`, `SIG_SHOT_CONTESTED`), `freethrow` (`SIG_FREE_THROW`), `dribble` (`SIG_ISO_*`, `SIG_SHOT_DRIBBLE_PULLUP`, `SIG_SHOT_SPIN`, `SIG_SHOT_SIDE_HOP`), `post` (`SIG_POST_*`), `layup` (`SIG_LAYUP`), `dunk` (`PLAYERDATA_DUNK_PACKAGE` slots 1–15), `intro` (`SIG_PREGAME_INTRO`, `SIG_JUMPBALL_STAND`).
  - Reject out-of-range values `[0..max]` with `{"ok":false,"error":"value_out_of_range"}`; return `{"ok":false,"error":"myplayer_not_loaded"}` if `GetMyPlayer() == NULL`.
- [ ] **Step 2: Wire `anim_get`, `anim_set`, `anim_copy`, and `catalog_refresh` into `mod_ipc.c` and rebuild `dinput8.dll`**
  - Run: `python3 -m unittest tests/test_build_dll.py -v` -> PASS.

### Task 6: CLI `animations` & `preset` Commands + Phase 2 Live Verification

**Files:**
- Modify: `mod_cli/catalog.py`, `nba2k17_mod.py`
- Modify: `tests/test_catalog_and_cli.py`

**Interfaces:**
- Consumes: `IPCClient`, `CatalogResolver`.
- Produces: `animations list|get|set|copy` and `preset save|apply|list` CLI subcommands.

- [ ] **Step 1: Add unit tests in `tests/test_catalog_and_cli.py`**
  - `test_animations_set_resolves_name_from_catalog_cache`
  - `test_animations_copy_only_filter_passes_categories`
- [ ] **Step 2: Implement `animations` and `preset` commands in `nba2k17_mod.py`**
- [ ] **Step 3: Run unit tests & Phase 2 CrossOver Live Verification**
  - Run: `python3 -m unittest discover -s tests -v` -> PASS.
  - Live in CrossOver: `python3 nba2k17_mod.py animations copy --from "Stephen Curry" --only jumpshot,dribble`, save MyCAREER in-game, reload save, run `animations get` to verify persistence.

---

## Phase 3: Accessories & Shoes Module + Restriction Bypass

### Task 7: Disassembly Verification & C Accessories/Shoes Module

**Files:**
- Create: `mod_src/mod_accessories_shoes.h`, `mod_src/mod_accessories_shoes.c`
- Modify: `mod_src/dinput8_proxy.c`, `mod_src/mod_ipc.c`, `mod_cli/build_dll.py`

**Interfaces:**
- Consumes: `mem_patch_apply`, `game_api`, `config.json`.
- Produces:
  - `acc_handle_get()`, `acc_handle_set(slot, value, color)`, `acc_handle_copy(src_idx)`, `acc_set_unlock(bool)`
  - `shoe_handle_get()`, `shoe_handle_set(shoe_id)`, `shoe_handle_copy(src_idx)`, `shoe_set_unlock(bool)`
  - `acc_shoe_dump_catalog(...)` -> populates `"accessories"` and `"shoes"` in `catalog_cache.json`.

- [ ] **Step 1: Verify exact `PLAYERDATA` bitfield/byte offsets and strip-bypass VAs in `NBA2K17.exe.bak`**
  - Extract exact bitfield masks/offsets from `0x14055cbd0` / `0x140d75b80..0x140d76af0` (20 accessory slots), 32 accessory color setters (`0x14057acc0`...), shoe field getter/setter (`0x140d7560c` / `AddShoesToResourceList`), and `USERDATA_MYPLAYER::ValidateClothes` (`0x1407a0510`) + MyCAREER clothing/shoe restriction checks.
- [ ] **Step 2: Implement `mod_src/mod_accessories_shoes.h/.c` and wire synchronous startup patches in `dinput8_proxy.c`**
  - Apply `bypass_accessory_restrictions` and `bypass_shoe_restrictions` synchronously at DLL init when `config.json` flags are `true`.
- [ ] **Step 3: Rebuild `dinput8.dll` and verify `tests/test_build_dll.py`**
  - Run: `python3 -m unittest tests/test_build_dll.py -v` -> PASS.

### Task 8: CLI `accessories` & `shoes` Commands + Phase 3 Live Verification

**Files:**
- Modify: `mod_cli/catalog.py`, `nba2k17_mod.py`
- Modify: `tests/test_catalog_and_cli.py`

**Interfaces:**
- Consumes: `IPCClient`, `CatalogResolver`.
- Produces: `accessories list|get|set|copy|unlock` and `shoes list|get|set|copy|unlock` CLI subcommands.

- [ ] **Step 1: Add unit tests in `tests/test_catalog_and_cli.py`**
  - `test_shoes_list_filters_by_brand_and_search`
  - `test_unlock_toggles_persist_to_config_json`
- [ ] **Step 2: Implement `accessories` and `shoes` commands in `nba2k17_mod.py`**
- [ ] **Step 3: Run unit tests & Phase 3 CrossOver Live Verification**
  - Run: `python3 -m unittest discover -s tests -v` -> PASS.
  - Live in CrossOver: equip arm sleeve + shoes, enter an NBA game, confirm gear/shoes render on court, save & reload MyCAREER, confirm persistence.

---

## Phase 4: Tattoos Module

### Task 9: Disassembly Verification & C Tattoos Module

**Files:**
- Create: `mod_src/mod_tattoos.h`, `mod_src/mod_tattoos.c`
- Modify: `mod_src/dinput8_proxy.c`, `mod_src/mod_ipc.c`, `mod_cli/build_dll.py`

**Interfaces:**
- Consumes: `mem_patch_apply`, `GetUserData` (`0x1407964d0`), `config.json`.
- Produces:
  - `tattoo_set_unlock(bool)` (patches offline `MyPLAYER Appearance > Tattoos` menu gate)
  - `tattoo_handle_slots()`, `tattoo_handle_inject(zone, style_id, slot_idx)` (default append to next free slot, or overwrite if `slot_idx >= 0`; returns `slots_full` / `invalid_zone` on error), `tattoo_handle_remove(slot_idx)`, `tattoo_handle_clear()`
  - `tattoo_dump_catalog(...)` -> populates `"tattoos"` in `catalog_cache.json`.

- [ ] **Step 1: Disassemble offline `MyPLAYER Appearance > Tattoos` gate & `UserDataTattoos` in-memory slot layout in `NBA2K17.exe.bak`**
  - Identify exact VA & original bytes for the offline tattoo menu lock; map `UserDataTattoos` slot struct (`zone`, `style_id`, `x`, `y`, `scale`, `rotation`); check if native editor requires `ONLINE_STORE_INV_ARR` (`0x143c03130`) membership (if yes, implement minimal in-memory spoof for injected tattoo IDs only).
- [ ] **Step 2: Implement `mod_src/mod_tattoos.h/.c` and wire synchronous startup patch in `dinput8_proxy.c`**
- [ ] **Step 3: Rebuild `dinput8.dll` and verify `tests/test_build_dll.py`**
  - Run: `python3 -m unittest tests/test_build_dll.py -v` -> PASS.

### Task 10: CLI `tattoos` Commands, Full Regression Suite, & Phase 4 Live Verification

**Files:**
- Modify: `mod_cli/catalog.py`, `nba2k17_mod.py`
- Modify: `tests/test_catalog_and_cli.py`

**Interfaces:**
- Consumes: `IPCClient`, `CatalogResolver`.
- Produces: `tattoos unlock|list|slots|inject|remove|clear` CLI subcommands.

- [ ] **Step 1: Add unit tests in `tests/test_catalog_and_cli.py`**
  - `test_tattoos_inject_append_vs_overwrite_and_slots_full_error`
  - `test_tattoos_list_searches_rdata_and_cache`
- [ ] **Step 2: Implement `tattoos` commands in `nba2k17_mod.py`**
- [ ] **Step 3: Run full unit test & existing patcher regression suite**
  - Run: `python3 -m unittest discover -s tests -v` -> PASS.
  - Run: `python3 -m unittest test_patch_nba2k17.py` -> PASS.
  - Run: `python3 patch_nba2k17_offline_currency.py --status` -> all 13 patches `patched`, PE CheckSum `VALID`.
- [ ] **Step 4: Phase 4 CrossOver Live Verification**
  - Live in CrossOver: inject a tattoo via `tattoos inject --zone chest --style ...`, open `Options > MyPLAYER Appearance > Tattoos`, scale/position/save in native editor, reload MyCAREER, and confirm tattoo persists in `remote/userdatatattoos`.
