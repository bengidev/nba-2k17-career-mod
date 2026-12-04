#ifndef MOD_ACCESSORIES_SHOES_H
#define MOD_ACCESSORIES_SHOES_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

typedef struct {
    const char *name;
    uint32_t offset;
    uint8_t shift;
    uint32_t mask;
    int max_val;
} AccSlotDef;

typedef struct {
    const char *name;
    int max_val;
    uint64_t getter_va;
    uint64_t setter_va;
} AccColorDef;

/*
 * Apply startup runtime patches for accessory/shoe strip bypasses.
 */
void acc_shoes_apply_startup_patches(bool unlock_acc, bool unlock_shoes);

/*
 * Apply always-on offline MyPLAYER save patch (skip online texture upload popup at 0x140798301).
 */
void acc_shoes_apply_offline_save_patch(void);

/*
 * Install MyCOURT accessory persistence / appearance refresh detour hook.
 */
void acc_shoes_install_mycourt_hook(void);

/*
 * Sync accessories, colors, and shoes from persistent UserData+0x118 onto `dst_player`.
 */
void acc_shoes_sync_userdata_to_player(void *dst_player);

/*
 * Execute a pending live accessory/shoe appearance rebuild on the main thread.
 */
void acc_shoes_refresh_on_main_thread(void);

/*
 * Toggle accessory restriction bypass at runtime. Returns true on success.
 */
bool acc_set_unlock(bool enable);

/*
 * Toggle shoe restriction bypass at runtime. Returns true on success.
 */
bool shoe_set_unlock(bool enable);

/*
 * Apply startup runtime patch to unlock native MyCAREER sidebar menus offline.
 */
void career_menus_apply_startup_patch(bool unlock_menus);

/*
 * Toggle native MyCAREER sidebar menu unlock patch at runtime. Returns true on success.
 */
bool career_menus_set_unlock(bool enable);

/*
 * Handle `acc_get`: read accessory and color slots for MyPLAYER.
 */
void acc_handle_get(const char *slot, char *out_json, size_t out_sz);

/*
 * Handle `acc_set`: set an accessory or color slot on MyPLAYER.
 */
void acc_handle_set(const char *slot, int value, char *out_json, size_t out_sz);

/*
 * Handle `acc_copy`: copy all accessory & color slots from `from_index` to MyPLAYER.
 */
void acc_handle_copy(int from_index, char *out_json, size_t out_sz);

/*
 * Handle `shoe_get`: read home/away shoe IDs and custom IDs for MyPLAYER.
 */
void shoe_handle_get(char *out_json, size_t out_sz);

/*
 * Handle `shoe_set`: set `home` or `away` shoe_id and optional custom_id on MyPLAYER.
 */
void shoe_handle_set(const char *side, int shoe_id, uint32_t custom_id, bool has_custom_id,
                     char *out_json, size_t out_sz);

/*
 * Handle `shoe_copy`: copy shoe fields from `from_index` to MyPLAYER.
 */
void shoe_handle_copy(int from_index, char *out_json, size_t out_sz);

/*
 * Dump live RAM shoe & accessory catalog to `catalog_path` (atomic temp+rename).
 */
bool acc_shoes_dump_catalog(const char *catalog_path);

#endif /* MOD_ACCESSORIES_SHOES_H */
