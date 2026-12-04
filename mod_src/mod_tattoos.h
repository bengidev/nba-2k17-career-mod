#ifndef MOD_TATTOOS_H
#define MOD_TATTOOS_H

#include <stdbool.h>
#include <stddef.h>

/*
 * Apply startup runtime patches for the offline tattoo menu gate (and optional owned-tattoo spoof).
 */
void tattoo_apply_startup_patches(bool unlock_tattoos);

/*
 * Toggle the offline tattoo menu gate patch at runtime. Returns true on success.
 */
bool tattoo_set_unlock(bool enable);

/*
 * Handle `tattoo_slots`: read all active UserDataTattoos slots into `out_json`.
 */
void tattoo_handle_slots(char *out_json, size_t out_sz);

/*
 * Handle `tattoo_inject`: insert or overwrite a tattoo in UserDataTattoos.
 * If `has_slot` is false, appends to the first empty slot [0..99].
 * If `has_slot` is true, overwrites [0..count-1] or appends at `count`.
 */
void tattoo_handle_inject(int zone, int tattoo_id,
                          bool has_slot, int slot_idx,
                          bool has_x, float x,
                          bool has_y, float y,
                          bool has_scale, float scale,
                          bool has_rotation, float rotation,
                          char *out_json, size_t out_sz);

/*
 * Handle `tattoo_remove`: remove slot `slot_idx`, shift remaining slots left, clear tail, mark dirty.
 */
void tattoo_handle_remove(int slot_idx, char *out_json, size_t out_sz);

/*
 * Handle `tattoo_clear`: clear all 100 UserDataTattoos slots and mark dirty.
 */
void tattoo_handle_clear(char *out_json, size_t out_sz);

/*
 * Dump valid 1..1163 tattoo IDs and .iff paths via VA_TATTOO_GET_IFF atomically to `catalog_path`.
 */
bool tattoo_dump_catalog(const char *catalog_path);
void tattoo_refresh_on_main_thread(void);
void tattoo_sync_on_mycourt_entry(void);
void tattoo_ensure_live_render_targets(void);
void tattoo_install_hooks(void);

#endif /* MOD_TATTOOS_H */
