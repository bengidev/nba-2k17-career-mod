#ifndef MOD_IPC_H
#define MOD_IPC_H

#include <stdbool.h>
#include <windows.h>

#define MAIN_ACTION_REFRESH_TATTOOS  (1L << 0)
#define MAIN_ACTION_REFRESH_GEAR     (1L << 1)
#define MAIN_ACTION_REFRESH_ANIMS    (1L << 2)
#define MAIN_ACTION_SYNC_ALL_LIVE    (MAIN_ACTION_REFRESH_TATTOOS | MAIN_ACTION_REFRESH_GEAR | MAIN_ACTION_REFRESH_ANIMS)

typedef struct {
    bool bypass_accessory_restrictions;
    bool bypass_shoe_restrictions;
    bool unlock_tattoos_menu;
    bool unlock_career_menus;
    bool unlock_animations;
    bool enable_park_anims_in_nba;
} ModConfig;

/*
 * Initialize IPC paths under `<game_dir>\mod_ipc` and create the directory if needed.
 */
void mod_ipc_init(const char *game_dir);

/*
 * Append a formatted line to `<game_dir>\mod_ipc\mod_debug.log` (thread-safe).
 */
void mod_ipc_log(const char *fmt, ...);

/*
 * Queue one or more MAIN_ACTION_* flags to be executed on the main game thread.
 */
void mod_ipc_request_main_actions(LONG mask);

/*
 * Drain and execute any pending MAIN_ACTION_* work on the main game thread.
 */
void mod_ipc_run_pending_main_actions(void);

/*
 * Ensure `<game_dir>\mod_ipc\config.json` exists with default values, then load it.
 */
void mod_ipc_load_or_create_config(ModConfig *out_cfg);

/*
 * Write `<game_dir>\mod_ipc\status.json` atomically.
 */
void mod_ipc_write_status(bool active, const ModConfig *cfg);

/*
 * Poll `<game_dir>\mod_ipc\command.json` once, process any pending command,
 * write `response.json.tmp` and atomically rename to `response.json`.
 */
void mod_ipc_poll_once(void);

/*
 * Dump animation, shoe, and tattoo catalogs to `<game_dir>\mod_ipc\`.
 */
void mod_ipc_dump_all_catalogs(void);

#endif /* MOD_IPC_H */
