#ifndef GAME_API_H
#define GAME_API_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/*
 * Initialize the game API bridge (caches the main module base address for ASLR-safe VA resolution).
 */
void game_api_init(void);

/*
 * Translate a static 64-bit NBA2K17.exe VA (based at 0x140000000) to the live process address.
 */
uintptr_t game_va(uint64_t va);

/*
 * Check whether [ptr, ptr + size) is committed, readable, and non-guard memory.
 */
bool game_api_is_readable(const void *ptr, size_t size);

/*
 * Return the active MyPLAYER pointer, or NULL if not loaded (e.g. main menu).
 */
void *game_api_get_myplayer(void);

/*
 * Return the number of loaded players in the roster, or 0 if not loaded.
 */
int game_api_get_player_count(void);

/*
 * Return the PLAYERDATA pointer for player index `idx`, or NULL if unavailable.
 */
void *game_api_get_player(int idx);

/*
 * Return the active CareerData pointer (*(void **)0x149516258), or NULL if not loaded.
 */
void *game_api_get_career_data(void);

/*
 * Return the active UserData pointer, or NULL if not loaded.
 */
void *game_api_get_user_data(void);

/*
 * Return the persistent USERDATA_MYPLAYER embedded PLAYERDATA pointer (UserData + 0x118),
 * or NULL if not loaded.
 */
void *game_api_get_myplayer_userdata(void);

/*
 * Return true if called on the game's main UI/simulation thread (0x140758af0).
 */
bool game_api_is_main_thread(void);

/*
 * Return the active temporary UI Edit MyPLAYER copy *(void **)0x149515ea0 if readable, or NULL.
 */
void *game_api_get_ui_edit_player(void);

/*
 * Query [[0x149516e08]]->vtable+0x530() safely for the active mode's player copy, or NULL.
 * Must only be called when safe (returns NULL if uninitialized or unreadable).
 */
void *game_api_get_mode_active_player(void);

/*
 * Return the MyCOURT template player pointer *(void **)0x149517950 if readable, or NULL.
 */
void *game_api_get_court_template_player(void);

/*
 * Return one of the two static court PLAYERDATA copies (slot 0: 0x146a06008, slot 1: 0x146a064d0)
 * populated by 0x140b2ce30 during MyCOURT initialization, or NULL if unreadable.
 */
void *game_api_get_static_court_player(int slot);

/*
 * Ensure embedded UserData+0x118 sub-struct pointers (+0x80/+0x88/+0x90/+0xc8) are
 * linked to their inline USERDATA blocks (+0x460/+0x628/+0x864/+0x6ac) when NULL.
 */
void game_api_ensure_userdata_ext_ptrs(void *ud_player);

/*
 * Read a player's FirstName (+0x24) and LastName (+0x00) safely.
 */
void game_api_get_player_name(const void *player,
                              char *first_out, size_t first_cap,
                              char *last_out, size_t last_cap);

/*
 * Dump the current roster to `path` as JSON atomically.
 * Returns true on success (and sets *out_count if non-NULL), false if MyPLAYER/roster is not loaded.
 */
bool game_api_dump_roster(const char *path, int *out_count);

#endif /* GAME_API_H */
