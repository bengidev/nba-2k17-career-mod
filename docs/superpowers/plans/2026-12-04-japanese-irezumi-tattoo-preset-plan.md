# Japanese Irezumi Tattoo Preset (Greyscale) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a mathematically verified, non-overlapping Japanese irezumi greyscale tattoo preset (`japanese_irezumi_greyscale`, 27 slots covering chest+stomach, back, left arm full sleeve, right arm full sleeve, and neck) to the NBA 2K17 offline mod (`mod_cli/tattoo_presets.py`, CLI `nba2k17_mod.py`, and Web Studio `mod_cli/web_ui.py`), save the approved spec/plan docs, back up saves, and apply the preset live to the currently running MyCAREER.

**Architecture:** Mirror `mod_cli/superstars.py` with a dedicated stdlib-only `mod_cli/tattoo_presets.py` module that defines preset data, exact NBA 2K17 `int8` quantization (`floor(v * 127.5 - 0.5)` -> `(q + 1) / 127.5`), compositor UV footprint & non-overlap validation (matching `0x140a5c000` + `0x140a9e340..0x140a9ef50`), and atomic IPC application (`tattoo_clear` + `tattoo_inject` sequence). Expose the preset through both `nba2k17_mod.py tattoos preset list|apply` and Web Studio `/api/tattoos/presets` + `/api/tattoos/presets/apply`.

**Tech Stack:** Python 3.10+ standard library only (`unittest`, `http.server`, `argparse`, `json`, `math`, `copy`). No C/DLL changes.

## Global Constraints
- Python 3 stdlib only (no third-party packages).
- Do NOT modify `mod_src/` or rebuild `dinput8.dll`.
- Do NOT kill the running `NBA2K17` process or the user's running `nba2k17_mod.py ui` process.
- Always back up saves (`python3 nba2k17_mod.py backup-saves`) BEFORE injecting tattoos into the live MyCAREER.
- All preset tattoo IDs must be valid `[1..1163]` greyscale assets verified in `NBA 2K17/mod_ipc/tattoo_catalog_cache.json`.
- Zero overlap across all slots in every zone AFTER NBA 2K17 `int8` quantization, and chest/back slots must stay strictly within `x in [-0.47, +0.47]` so front and back never wrap into each other.

## Review Focus (Must Be Pinned by Tests)
1. **Mid-apply IPC failure:** If `tattoo_clear` or any `tattoo_inject` returns `{"ok": false, "error": "..."}`, `apply_tattoo_preset` stops immediately and returns `{"ok": False, "error": ..., "stage": ..., "applied_tattoos": <count_so_far>}` without pretending all slots succeeded.
2. **Keep-existing mode & invalid `clear_existing`:** `clear_existing=False` skips `tattoo_clear` and appends via `tattoo_inject`; Web API rejects non-boolean `clear_existing` with HTTP 400.
3. **Unknown / empty `preset_id`:** `get_tattoo_preset` raises `ValueError`; CLI exits with rc=1 and stderr error; Web API returns HTTP 400.
4. **Post-quantization AABB non-overlap & wrap-around:** `validate_tattoo_preset` quantizes `(x, y, scale)` using exact NBA 2K17 `int8` math before checking pairwise overlap (with circular `±2.0` wrap checks on `left_arm`, `right_arm`, `head_neck` and `[-0.47, +0.47]` bounds on `chest`, `back`).
5. **Catalog integrity (greyscale & ID accuracy):** When `NBA 2K17/mod_ipc/tattoo_catalog_cache.json` exists, test confirms every `tattoo_id` in `japanese_irezumi_greyscale` exists in the catalog and ends with `_greyscale.iff`.

---

### Task 1: Save Approved Design Spec & Implementation Plan Docs

**Files:**
- Create: `docs/superpowers/specs/2026-12-04-japanese-irezumi-tattoo-preset-design.md`
- Create: `docs/superpowers/plans/2026-12-04-japanese-irezumi-tattoo-preset-plan.md`

- [x] **Step 1: Write approved design spec and implementation plan documents.**

---

### Task 2: Create `mod_cli/tattoo_presets.py` and `tests/test_tattoo_presets.py` (TDD)

**Files:**
- Create: `mod_cli/tattoo_presets.py`
- Create: `tests/test_tattoo_presets.py`

**Interfaces:**
- Produces `TATTOO_ALPHA_BBOXES`, `TATTOO_PRESETS`, `quantize_tattoo_value`, `list_tattoo_presets`, `get_tattoo_preset`, `validate_tattoo_preset`, `validate_all_tattoo_presets`, `apply_tattoo_preset`.

- [ ] **Step 1: Write the failing tests in `tests/test_tattoo_presets.py`**
- [ ] **Step 2: Run `python3 -m unittest tests/test_tattoo_presets.py -v` and confirm failure**
- [ ] **Step 3: Implement `mod_cli/tattoo_presets.py`**
- [ ] **Step 4: Run `python3 -m unittest tests/test_tattoo_presets.py -v` and confirm pass**

---

### Task 3: Add CLI Subcommands `tattoos preset list|apply` in `nba2k17_mod.py` (TDD)

**Files:**
- Modify: `nba2k17_mod.py`
- Modify: `tests/test_catalog_and_cli.py`

- [ ] **Step 1: Write failing CLI tests in `tests/test_catalog_and_cli.py`**
- [ ] **Step 2: Run `python3 -m unittest tests/test_catalog_and_cli.py -v` and confirm failure**
- [ ] **Step 3: Implement `_cmd_tattoos_preset_list`, `_cmd_tattoos_preset_apply`, and parser in `nba2k17_mod.py`**
- [ ] **Step 4: Run `python3 -m unittest tests/test_catalog_and_cli.py -v` and confirm pass**

---

### Task 4: Add Web Studio API & 1-Click Tattoo Presets UI in `mod_cli/web_ui.py` (TDD)

**Files:**
- Modify: `mod_cli/web_ui.py`
- Modify: `tests/test_web_ui.py`

- [ ] **Step 1: Write failing Web UI tests in `tests/test_web_ui.py`**
- [ ] **Step 2: Run `python3 -m unittest tests/test_web_ui.py -v` and confirm failure**
- [ ] **Step 3: Implement `/api/tattoos/presets`, `/api/tattoos/presets/apply`, and Tab 5 card + JS in `mod_cli/web_ui.py`**
- [ ] **Step 4: Run `python3 -m unittest tests/test_web_ui.py -v` and confirm pass**

---

### Task 5: Full Test Verification, Save Backup, Live Injection & Verification, Commit

- [ ] **Step 1: Run `python3 -m unittest discover -s tests -v` and `python3 test_patch_nba2k17.py`**
- [ ] **Step 2: Run `python3 nba2k17_mod.py status` to confirm live game and MyPLAYER loaded**
- [ ] **Step 3: Run `python3 nba2k17_mod.py backup-saves`**
- [ ] **Step 4: Run `python3 nba2k17_mod.py tattoos preset apply japanese_irezumi_greyscale`**
- [ ] **Step 5: Verify `python3 nba2k17_mod.py tattoos slots` shows 27/100 slots and `NBA 2K17/mod_ipc/mod_debug.log` confirms live refresh**
- [ ] **Step 6: Commit code, tests, spec, and plan cleanly**
