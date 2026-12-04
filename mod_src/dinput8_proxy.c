#include "game_api.h"
#include "mem_patch.h"
#include "mod_accessories_shoes.h"
#include "mod_animations.h"
#include "mod_ipc.h"
#include "mod_tattoos.h"

#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <windows.h>

#define EXPECTED_NBA2K17_TIMESTAMP 0x58dece37u
#define VA_IAT_PEEKMESSAGEA        0x141594968ULL

typedef HRESULT(WINAPI *DirectInput8Create_t)(
    HINSTANCE hinst,
    DWORD dwVersion,
    REFIID riidltf,
    LPVOID *ppvOut,
    LPUNKNOWN punkOuter
);

typedef BOOL(WINAPI *PeekMessageA_t)(
    LPMSG lpMsg,
    HWND hWnd,
    UINT wMsgFilterMin,
    UINT wMsgFilterMax,
    UINT wRemoveMsg
);

static HMODULE g_real_dinput8 = NULL;
static DirectInput8Create_t g_real_DirectInput8Create = NULL;
static PeekMessageA_t g_orig_PeekMessageA = NULL;
static volatile LONG g_stop_worker = 0;
static HANDLE g_worker_thread = NULL;

static BOOL WINAPI hook_PeekMessageA(
    LPMSG lpMsg,
    HWND hWnd,
    UINT wMsgFilterMin,
    UINT wMsgFilterMax,
    UINT wRemoveMsg
) {
    static volatile LONG s_in_dispatch = 0;
    if (InterlockedCompareExchange(&s_in_dispatch, 1, 0) == 0) {
        if (InterlockedCompareExchange(&g_stop_worker, 0, 0) == 0 && game_api_is_main_thread()) {
            tattoo_ensure_live_render_targets();
            mod_ipc_run_pending_main_actions();
        }
        InterlockedExchange(&s_in_dispatch, 0);
    }
    return g_orig_PeekMessageA(lpMsg, hWnd, wMsgFilterMin, wMsgFilterMax, wRemoveMsg);
}

static BOOL CALLBACK init_real_dinput8_once(PINIT_ONCE InitOnce, PVOID Parameter, PVOID *Context) {
    (void)InitOnce;
    (void)Parameter;
    (void)Context;

    char sys_dir[MAX_PATH] = {0};
    UINT len = GetSystemDirectoryA(sys_dir, sizeof(sys_dir));
    if (len == 0 || len >= sizeof(sys_dir)) {
        return FALSE;
    }
    char dll_path[MAX_PATH] = {0};
    snprintf(dll_path, sizeof(dll_path), "%s\\dinput8.dll", sys_dir);
    g_real_dinput8 = LoadLibraryA(dll_path);
    if (!g_real_dinput8) {
        return FALSE;
    }
    g_real_DirectInput8Create =
        (DirectInput8Create_t)(void *)GetProcAddress(g_real_dinput8, "DirectInput8Create");
    if (g_real_DirectInput8Create == NULL) {
        FreeLibrary(g_real_dinput8);
        g_real_dinput8 = NULL;
        return FALSE;
    }
    return TRUE;
}

static bool load_real_dinput8(void) {
    static INIT_ONCE once = INIT_ONCE_STATIC_INIT;
    InitOnceExecuteOnce(&once, init_real_dinput8_once, NULL, NULL);
    return g_real_DirectInput8Create != NULL;
}

HRESULT WINAPI DirectInput8Create(
    HINSTANCE hinst,
    DWORD dwVersion,
    REFIID riidltf,
    LPVOID *ppvOut,
    LPUNKNOWN punkOuter
) {
    if (!load_real_dinput8()) {
        return E_FAIL;
    }
    return g_real_DirectInput8Create(hinst, dwVersion, riidltf, ppvOut, punkOuter);
}

static bool ends_with_ci(const char *str, const char *suffix) {
    size_t slen = strlen(str);
    size_t suflen = strlen(suffix);
    if (slen < suflen) {
        return false;
    }
    return _stricmp(str + (slen - suflen), suffix) == 0;
}

static bool verify_nba2k17_target(char *out_game_dir, size_t out_sz) {
    char exe_path[MAX_PATH] = {0};
    DWORD n = GetModuleFileNameA(NULL, exe_path, sizeof(exe_path));
    if (n == 0 || n >= sizeof(exe_path)) {
        return false;
    }
    if (!ends_with_ci(exe_path, "\\NBA2K17.exe") && _stricmp(exe_path, "NBA2K17.exe") != 0) {
        return false;
    }

    HMODULE base = GetModuleHandleA(NULL);
    if (!base) {
        return false;
    }
    const IMAGE_DOS_HEADER *dos = (const IMAGE_DOS_HEADER *)base;
    if (dos->e_magic != IMAGE_DOS_SIGNATURE) {
        return false;
    }
    const IMAGE_NT_HEADERS *nt =
        (const IMAGE_NT_HEADERS *)((const uint8_t *)base + dos->e_lfanew);
    if (nt->Signature != IMAGE_NT_SIGNATURE) {
        return false;
    }
    if (nt->FileHeader.TimeDateStamp != EXPECTED_NBA2K17_TIMESTAMP) {
        return false;
    }

    /* Extract directory containing NBA2K17.exe */
    char *last_slash = strrchr(exe_path, '\\');
    if (!last_slash) {
        return false;
    }
    *last_slash = '\0';
    snprintf(out_game_dir, out_sz, "%s", exe_path);
    return true;
}

static void apply_startup_patches(const ModConfig *cfg) {
    acc_shoes_apply_startup_patches(cfg->bypass_accessory_restrictions,
                                    cfg->bypass_shoe_restrictions);
    acc_shoes_apply_offline_save_patch();
    tattoo_apply_startup_patches(cfg->unlock_tattoos_menu);
    career_menus_apply_startup_patch(cfg->unlock_career_menus);
    anim_apply_startup_patch(cfg->unlock_animations, cfg->enable_park_anims_in_nba);
    tattoo_install_hooks();
    acc_shoes_install_mycourt_hook();

    HMODULE user32 = GetModuleHandleA("USER32.dll");
    PeekMessageA_t real_peek =
        user32 ? (PeekMessageA_t)(void *)GetProcAddress(user32, "PeekMessageA") : NULL;
    if (real_peek != NULL) {
        g_orig_PeekMessageA = real_peek;
    }
    mem_patch_iat(game_va(VA_IAT_PEEKMESSAGEA),
                  (void *)hook_PeekMessageA,
                  (void **)&g_orig_PeekMessageA,
                  "IAT_PeekMessageA");

    mod_ipc_log("[startup] Config loaded: accessory=%d shoe=%d tattoos=%d career_menus=%d animations=%d park_in_nba=%d",
                cfg->bypass_accessory_restrictions ? 1 : 0,
                cfg->bypass_shoe_restrictions ? 1 : 0,
                cfg->unlock_tattoos_menu ? 1 : 0,
                cfg->unlock_career_menus ? 1 : 0,
                cfg->unlock_animations ? 1 : 0,
                cfg->enable_park_anims_in_nba ? 1 : 0);
}

static DWORD WINAPI ipc_worker_proc(LPVOID param) {
    (void)param;
    mod_ipc_log("[ipc_worker] Started (200ms poll)");
    DWORD tick_count = 0;
    bool auto_dumped = false;
    while (InterlockedCompareExchange(&g_stop_worker, 0, 0) == 0) {
        mod_ipc_poll_once();
        if (!auto_dumped && game_api_get_myplayer() != NULL) {
            void *mp = game_api_get_myplayer();
            void *ud_mp = game_api_get_myplayer_userdata();
            char first[64] = {0};
            char last[64] = {0};
            game_api_get_player_name(mp, first, sizeof(first), last, sizeof(last));
            mod_ipc_log("[ipc_worker] MyPLAYER loaded: %s %s (roster_ptr=0x%llx userdata_ptr=0x%llx players=%d)",
                        first, last,
                        (unsigned long long)(uintptr_t)mp,
                        (unsigned long long)(uintptr_t)ud_mp,
                        game_api_get_player_count());
            mod_ipc_dump_all_catalogs();
            auto_dumped = true;
        }
        if ((tick_count % 25) == 0) {
            ModConfig cfg;
            mod_ipc_load_or_create_config(&cfg);
            mod_ipc_write_status(true, &cfg);
        }
        tick_count++;
        Sleep(200);
    }
    mod_ipc_log("[ipc_worker] Stopped");
    return 0;
}

BOOL WINAPI DllMain(HINSTANCE hinstDLL, DWORD fdwReason, LPVOID lpvReserved) {
    if (fdwReason == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(hinstDLL);

        char game_dir[MAX_PATH] = {0};
        if (verify_nba2k17_target(game_dir, sizeof(game_dir))) {
            game_api_init();
            mod_ipc_init(game_dir);
            mod_ipc_log("[dinput8_proxy] Attached to NBA2K17.exe (timestamp=0x%08x)",
                        EXPECTED_NBA2K17_TIMESTAMP);

            ModConfig cfg;
            mod_ipc_load_or_create_config(&cfg);
            apply_startup_patches(&cfg);
            mod_ipc_write_status(true, &cfg);

            g_worker_thread = CreateThread(NULL, 0, ipc_worker_proc, NULL, 0, NULL);
        }
    } else if (fdwReason == DLL_PROCESS_DETACH) {
        if (lpvReserved == NULL) {
            InterlockedExchange(&g_stop_worker, 1);
            if (g_orig_PeekMessageA != NULL) {
                mem_patch_iat(game_va(VA_IAT_PEEKMESSAGEA),
                              (void *)g_orig_PeekMessageA,
                              NULL,
                              "IAT_PeekMessageA_revert");
            }
            if (g_worker_thread != NULL) {
                CloseHandle(g_worker_thread);
                g_worker_thread = NULL;
            }
        }
    }
    return TRUE;
}
