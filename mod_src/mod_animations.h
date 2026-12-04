#ifndef MOD_ANIMATIONS_H
#define MOD_ANIMATIONS_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

typedef struct {
    const char *name;
    const char *category;
    int max_val;
    uint64_t getter_va;
    uint64_t setter_va;
    uint32_t career_offset;
} AnimSlotDef;

/*
 * Apply startup animation ownership unlock & Park-in-NBA patches.
 */
void anim_apply_startup_patch(bool unlock_animations, bool enable_park_anims_in_nba);

/*
 * Enable or disable runtime animation ownership unlock patch.
 */
bool anim_set_unlock(bool enable);

/*
 * Enable or disable runtime MyCourt/Park animations in NBA matches patch.
 */
bool anim_set_park_in_nba(bool enable);

/*
 * Return the static table of animation & dunk package slots and its count.
 */
const AnimSlotDef *anim_get_slots(size_t *out_count);

/*
 * Handle `anim_get`: write JSON response into `out_json` (up to `out_sz` bytes).
 * Optional `category` and `slot` filters may be NULL or empty.
 */
void anim_handle_get(const char *category, const char *slot, char *out_json, size_t out_sz);

/*
 * Handle `anim_set`: validate `slot` and `value` in [0, max_val], call setter on MyPLAYER,
 * and write JSON response into `out_json`.
 */
void anim_handle_set(const char *slot, int value, char *out_json, size_t out_sz);

/*
 * Handle `anim_copy`: copy all (or `category`-filtered) animation slots from
 * `game_api_get_player(from_index)` to MyPLAYER, writing JSON response into `out_json`.
 */
void anim_handle_copy(int from_index, const char *category, char *out_json, size_t out_sz);

/*
 * Write animation slot metadata into `catalog_path` (atomic temp+rename).
 * Returns true on success.
 */
bool anim_dump_catalog(const char *catalog_path);
void anim_sync_userdata_to_player(void *dst_player);
void anim_refresh_on_main_thread(void);

#endif /* MOD_ANIMATIONS_H */
