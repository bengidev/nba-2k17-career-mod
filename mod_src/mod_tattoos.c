#include "mod_tattoos.h"
#include "game_api.h"
#include "mem_patch.h"
#include "mod_ipc.h"

#include <stdio.h>
#include <string.h>
#include <wchar.h>
#include <windows.h>

/* UserDataTattoos layout */
#define TATTOO_ARRAY_OFFSET 0xd6c0u
#define TATTOO_SLOT_COUNT   100
#define TATTOO_SLOT_STRIDE  12u
#define TATTOO_ARRAY_BYTES  (TATTOO_SLOT_COUNT * TATTOO_SLOT_STRIDE) /* 0x4b0 */

#define TATTOO_ID_MASK      0x7ffu
#define TATTOO_ZONE_SHIFT   11u
#define TATTOO_ZONE_MASK    0x7u
#define TATTOO_SLOT_BITS    0x3fffu
#define TATTOO_MIN_ID       1
#define TATTOO_MAX_ID       1163
#define TATTOO_MAX_ZONE     6

/* Verified native engine VAs (NBA2K17.exe, TimeDateStamp 0x58dece37) */
#define VA_TATTOO_GET_POS    0x140797eb0ULL
#define VA_TATTOO_GET_ROT    0x140797f60ULL
#define VA_TATTOO_GET_SCALE  0x140797fd0ULL
#define VA_TATTOO_CLEAR      0x140798020ULL
#define VA_TATTOO_SET_POS    0x140798040ULL
#define VA_TATTOO_SET_ROT    0x1407980d0ULL
#define VA_TATTOO_SET_SCALE  0x140798160ULL
#define VA_TATTOO_GET_IFF           0x140a6b7a0ULL
#define VA_TATTOO_MARK_DIRTY        0x140797950ULL
#define VA_CLEAR_TATTOO_CACHE       0x1409a8a20ULL
/*
 * NOTE: 0x1409a8a50 is GameModePictureTaker_TakePictures (a modal sub-GameMode),
 * NOT an in-frame helper — never call it from PeekMessageA or hooks. Keep
 * VA_REBUILD_TATTOO_OFFLINE (0x1409a8b69) patched so engine transitions work offline.
 */
#define VA_REBUILD_TATTOO_OFFLINE   0x1409a8b69ULL
#define VA_BAKE_TATTOO_ONLINE_CALL  0x140798301ULL

/* Live 3D TattooCompositor D3D11 RenderTargets & Edit MyPLAYER staging globals */
#define VA_UI_TATTOO_STAGING        0x14956a178ULL
#define VA_GFX_CONFIG_PTR           0x1496cf330ULL
#define VA_ENGINE_ALLOC             0x14126a470ULL
#define VA_RT_VTABLE                0x1415b8ec0ULL
#define VA_RT_CREATE                0x1412fb450ULL
#define VA_RT_RELEASE_GPU           0x1412f9cc0ULL
#define VA_TATTOO_RT_ACTIVE_FLAG    0x14958939cULL
#define VA_TATTOO_RT_CHEST          0x1495893a0ULL
#define VA_TATTOO_RT_ARMS           0x1495893b0ULL
#define VA_TATTOO_RT_NECK           0x1495893c0ULL
#define VA_TATTOO_RT_LEGS           0x1495893d0ULL
#define VA_EDIT_MP_TATTOO_INIT            0x140d2e0e0ULL
#define VA_EDIT_MP_TATTOO_CLOSE           0x140d0fc50ULL
#define VA_EDIT_MP_UNLOAD_PLAYERCREATE    0x140d0fc93ULL
#define VA_EDIT_MP_LOAD_PLAYERCREATE_CALL 0x140d2e1fbULL
#define VA_FLUSH_TATTOO_COMPOSITOR_CACHE  0x140a3e240ULL
#define VA_FLUSH_RENDER_UPDATES           0x140bd2440ULL
#define VA_RESOURCE_MGR                   0x142202c90ULL
#define VA_PLAYERCREATE_ARCHIVE_HANDLE    0x149566ae0ULL
#define VA_PLAYERCREATE_IFF_WSTR          0x141c1ccd8ULL
#define VA_ARCHIVE_REGISTRY               0x1496cde38ULL
#define VA_LOAD_RESOURCE_ARCHIVE          0x1407136e0ULL
#define VA_UNLOAD_RESOURCE_ARCHIVE        0x14071c070ULL
#define VA_FIND_ARCHIVE_BY_HASH           0x14130bee0ULL
#define HASH_PLAYERCREATE_IFF             0x2fae3e31u

/* Verified offline tattoo menu, rebuild & bake-save patches (zero conflict with currency patches) */
#define VA_TATTOO_MENU_GATE  0x140d273bcULL
static const uint8_t kTattooMenuGateOrig[6]             = { 0x0f, 0x85, 0x17, 0x01, 0x00, 0x00 };
static const uint8_t kTattooMenuGatePatched[6]          = { 0x90, 0x90, 0x90, 0x90, 0x90, 0x90 };
static const uint8_t kRebuildTattooOfflineOrig[2]       = { 0x75, 0x18 };
static const uint8_t kRebuildTattooOfflinePatch[2]      = { 0xeb, 0x18 };
static const uint8_t kBakeTattooOnlineOrig[5]           = { 0xe8, 0x8a, 0x01, 0x00, 0x00 };
static const uint8_t kBakeTattooOnlinePatch[5]          = { 0xb8, 0x01, 0x00, 0x00, 0x00 };
static const uint8_t kEditMpUnloadPlayercreateOrig[5]   = { 0xe8, 0xd8, 0xc3, 0xa0, 0xff };
static const uint8_t kEditMpUnloadPlayercreatePatch[5]  = { 0x90, 0x90, 0x90, 0x90, 0x90 };
static const uint8_t kEditMpLoadPlayercreateCallOrig[5] = { 0xe8, 0xe0, 0x54, 0x9e, 0xff };
static const uint8_t kEditMpTattooInitPrologue[5]       = { 0x48, 0x89, 0x5c, 0x24, 0x08 };
static const uint8_t kEditMpTattooClosePrologue[9]      = { 0x40, 0x56, 0x48, 0x81, 0xec, 0x90, 0x00, 0x00, 0x00 };

/* Optional minimal owned-tattoo spoof inside ONLINE_STORE_INV_ARR */
#define VA_ONLINE_STORE_INV_ARR   0x143c03130ULL
#define VA_ONLINE_STORE_INV_COUNT 0x144bb4a70ULL
#define VA_TATTOO_HASH_TABLE      0x141c1ce80ULL
#define ONLINE_INV_STRIDE         0xbb0u
#define ONLINE_INV_NAME_OFF       0x300u
#define ONLINE_INV_HASH_OFF       0xb2cu
#define ONLINE_INV_OWNED_OFF      0xb4cu
#define TATTOO_HASH_TABLE_LEN     0x48cu
#define ONLINE_INV_NAME_MAX_CHARS 256u

typedef void (*TattooGetPosFn)(const void *slot, float *x, float *y);
typedef void (*TattooGetRotFn)(const void *slot, float *rot);
typedef void (*TattooGetScaleFn)(const void *slot, float *sx, float *sy);
typedef void (*TattooClearFn)(void *slot);
typedef void (*TattooSetPosFn)(void *slot, float x, float y);
typedef void (*TattooSetRotFn)(void *slot, float rot);
typedef void (*TattooSetScaleFn)(void *slot, float sx, float sy);
typedef const uint16_t *(*TattooGetIffFn)(int tattoo_id);
typedef void (*TattooMarkDirtyFn)(void *user_data, int dirty);
typedef void (*ClearTattooCacheFn)(void);
typedef void *(*EngineAllocFn)(size_t size, uint32_t tag, uint32_t line,
                               uint32_t align, uint32_t flags);
typedef int (*RtCreateFn)(void *rt, uint32_t fmt, uint32_t width, uint32_t height,
                          uint32_t a5, uint32_t a6, uint32_t a7, void *a8,
                          uint32_t a9, uint32_t a10, void *debug_name,
                          uint32_t tag2, uint32_t tag1, uint32_t line);
typedef void (*RtReleaseGpuFn)(void *rt);
typedef void (*RtVirtualDtorFn)(void *rt, int del_flag);
typedef void (*EditMpTattooLifecycleFn)(void *self);
typedef void (*FlushTattooCompositorCacheFn)(void);
typedef void (*FlushRenderUpdatesFn)(void);
typedef void *(*FindArchiveByHashFn)(void *registry, uint32_t hash);
typedef int (*LoadResourceArchiveFn)(
    void *res_mgr, void *archive_handle, uint32_t hash, const wchar_t *wname,
    void *a5, void *a6, void *a7, void *a8, void *a9, uint32_t a10,
    void *a11, uint32_t a12, uint32_t a13, uint32_t tag, uint32_t line);
typedef void (*UnloadResourceArchiveFn)(
    void *res_mgr, uint32_t hash, void *sub_reg, void *cb, void *cb_ctx);

static bool g_spoofed_owned_tattoos = false;
static bool g_tattoos_unlocked = false;
static bool g_own_live_rts = false;
static bool g_own_playercreate_iff = false;
static bool g_pc_load_pending = false;
static bool g_tattoo_hooks_installed = false;
static EditMpTattooLifecycleFn g_orig_edit_mp_tattoo_init = NULL;
static EditMpTattooLifecycleFn g_orig_edit_mp_tattoo_close = NULL;

static uint8_t *get_tattoo_array(void **out_user_data);
static int count_occupied_slots(const uint8_t *base);
static void sync_ui_tattoo_staging(const uint8_t *base);
static void tattoo_release_own_render_targets(void);
static void tattoo_release_own_playercreate_archive(void);

static void json_escape_str(const char *src, char *dst, size_t dst_sz) {
    if (!dst || dst_sz == 0) {
        return;
    }
    size_t o = 0;
    for (size_t j = 0; src && src[j] != '\0'; j++) {
        unsigned char ch = (unsigned char)src[j];
        if (ch == '"' || ch == '\\') {
            if (o + 2 >= dst_sz) break;
            dst[o++] = '\\';
            dst[o++] = (char)ch;
        } else if (ch == '\b') {
            if (o + 2 >= dst_sz) break;
            dst[o++] = '\\';
            dst[o++] = 'b';
        } else if (ch == '\f') {
            if (o + 2 >= dst_sz) break;
            dst[o++] = '\\';
            dst[o++] = 'f';
        } else if (ch == '\n') {
            if (o + 2 >= dst_sz) break;
            dst[o++] = '\\';
            dst[o++] = 'n';
        } else if (ch == '\r') {
            if (o + 2 >= dst_sz) break;
            dst[o++] = '\\';
            dst[o++] = 'r';
        } else if (ch == '\t') {
            if (o + 2 >= dst_sz) break;
            dst[o++] = '\\';
            dst[o++] = 't';
        } else if (ch < 0x20) {
            if (o + 6 >= dst_sz) break;
            int en = snprintf(dst + o, dst_sz - o, "\\u%04x", (unsigned int)ch);
            if (en < 0 || o + (size_t)en >= dst_sz) break;
            o += (size_t)en;
        } else {
            if (o + 1 >= dst_sz) break;
            dst[o++] = (char)ch;
        }
    }
    dst[o] = '\0';
}

static bool get_tattoo_iff_utf8(int tattoo_id, char *out_utf8, size_t out_sz) {
    if (!out_utf8 || out_sz == 0) {
        return false;
    }
    out_utf8[0] = '\0';
    if (tattoo_id < TATTOO_MIN_ID || tattoo_id > TATTOO_MAX_ID) {
        return false;
    }
    TattooGetIffFn get_iff = (TattooGetIffFn)(void *)game_va(VA_TATTOO_GET_IFF);
    const uint16_t *wpath = get_iff(tattoo_id);
    if (!wpath || !game_api_is_readable(wpath, sizeof(uint16_t)) || wpath[0] == 0) {
        return false;
    }
    size_t wlen = wcsnlen((const wchar_t *)wpath, 255);
    if (wlen == 0) {
        return false;
    }
    int conv = WideCharToMultiByte(CP_UTF8, 0, (const wchar_t *)wpath, (int)wlen,
                                   out_utf8, (int)out_sz - 1, NULL, NULL);
    if (conv <= 0 || (size_t)conv >= out_sz) {
        out_utf8[0] = '\0';
        return false;
    }
    out_utf8[conv] = '\0';
    return true;
}

static void apply_owned_tattoo_spoof_if_empty(void) {
    int32_t *inv_count = (int32_t *)game_va(VA_ONLINE_STORE_INV_COUNT);
    uint8_t *inv_arr = (uint8_t *)game_va(VA_ONLINE_STORE_INV_ARR);
    const uint32_t *hash_tbl = (const uint32_t *)game_va(VA_TATTOO_HASH_TABLE);

    if (!game_api_is_readable(inv_count, sizeof(int32_t)) ||
        !game_api_is_readable(hash_tbl, TATTOO_HASH_TABLE_LEN * sizeof(uint32_t)) ||
        !game_api_is_readable(inv_arr, (size_t)TATTOO_MAX_ID * ONLINE_INV_STRIDE)) {
        return;
    }

    if (*inv_count != 0) {
        return;
    }

    TattooGetIffFn get_iff = (TattooGetIffFn)(void *)game_va(VA_TATTOO_GET_IFF);
    for (int id = TATTOO_MIN_ID; id <= TATTOO_MAX_ID; id++) {
        uint8_t *entry = inv_arr + (size_t)(id - 1) * ONLINE_INV_STRIDE;
        memset(entry, 0, ONLINE_INV_STRIDE);

        *(uint32_t *)(entry + ONLINE_INV_HASH_OFF) = hash_tbl[id];
        *(uint32_t *)(entry + ONLINE_INV_OWNED_OFF) = 1u;

        const uint16_t *wname = get_iff(id);
        if (wname && game_api_is_readable(wname, sizeof(uint16_t)) && wname[0] != 0) {
            uint16_t *dst_name = (uint16_t *)(entry + ONLINE_INV_NAME_OFF);
            size_t wlen = wcsnlen((const wchar_t *)wname, ONLINE_INV_NAME_MAX_CHARS - 1);
            memcpy(dst_name, wname, wlen * sizeof(uint16_t));
            dst_name[wlen] = 0;
        }
    }

    *inv_count = TATTOO_MAX_ID;
    g_spoofed_owned_tattoos = true;
    mod_ipc_log("[tattoos] Populated %d owned tattoo entries in inventory cache", TATTOO_MAX_ID);
}

static void revert_owned_tattoo_spoof_if_active(void) {
    if (!g_spoofed_owned_tattoos) {
        return;
    }
    int32_t *inv_count = (int32_t *)game_va(VA_ONLINE_STORE_INV_COUNT);
    if (game_api_is_readable(inv_count, sizeof(int32_t))) {
        *inv_count = 0;
    }
    g_spoofed_owned_tattoos = false;
    mod_ipc_log("[tattoos] Reverted spoofed owned tattoo inventory count to 0");
}

void tattoo_apply_startup_patches(bool unlock_tattoos) {
    (void)tattoo_set_unlock(unlock_tattoos);
}

bool tattoo_set_unlock(bool enable) {
    if (enable) {
        if (mem_patch_apply(game_va(VA_TATTOO_MENU_GATE),
                            kTattooMenuGateOrig, kTattooMenuGatePatched,
                            sizeof(kTattooMenuGateOrig), "TattooMenuGate") != 0) {
            return false;
        }
        if (mem_patch_apply(game_va(VA_REBUILD_TATTOO_OFFLINE),
                            kRebuildTattooOfflineOrig, kRebuildTattooOfflinePatch,
                            sizeof(kRebuildTattooOfflineOrig), "RebuildTattooOffline") != 0) {
            return false;
        }
        if (mem_patch_apply(game_va(VA_BAKE_TATTOO_ONLINE_CALL),
                            kBakeTattooOnlineOrig, kBakeTattooOnlinePatch,
                            sizeof(kBakeTattooOnlineOrig), "BakeTattooOnlineCall") != 0) {
            return false;
        }
        if (mem_patch_apply(game_va(VA_EDIT_MP_UNLOAD_PLAYERCREATE),
                            kEditMpUnloadPlayercreateOrig, kEditMpUnloadPlayercreatePatch,
                            sizeof(kEditMpUnloadPlayercreateOrig), "EditMpUnloadPlayercreate") != 0) {
            return false;
        }
        apply_owned_tattoo_spoof_if_empty();
        g_tattoos_unlocked = true;
        return true;
    } else {
        bool ok = true;
        if (mem_patch_revert(game_va(VA_TATTOO_MENU_GATE),
                             kTattooMenuGateOrig, kTattooMenuGatePatched,
                             sizeof(kTattooMenuGateOrig), "TattooMenuGate") != 0) {
            ok = false;
        }
        if (mem_patch_revert(game_va(VA_REBUILD_TATTOO_OFFLINE),
                             kRebuildTattooOfflineOrig, kRebuildTattooOfflinePatch,
                             sizeof(kRebuildTattooOfflineOrig), "RebuildTattooOffline") != 0) {
            ok = false;
        }
        if (mem_patch_revert(game_va(VA_BAKE_TATTOO_ONLINE_CALL),
                             kBakeTattooOnlineOrig, kBakeTattooOnlinePatch,
                             sizeof(kBakeTattooOnlineOrig), "BakeTattooOnlineCall") != 0) {
            ok = false;
        }
        if (mem_patch_revert(game_va(VA_EDIT_MP_UNLOAD_PLAYERCREATE),
                             kEditMpUnloadPlayercreateOrig, kEditMpUnloadPlayercreatePatch,
                             sizeof(kEditMpUnloadPlayercreateOrig), "EditMpUnloadPlayercreate") != 0) {
            ok = false;
        }
        if (game_api_is_main_thread()) {
            tattoo_release_own_render_targets();
            tattoo_release_own_playercreate_archive();
        }
        revert_owned_tattoo_spoof_if_active();
        g_tattoos_unlocked = false;
        return ok;
    }
}

static void sync_ui_tattoo_staging(const uint8_t *base) {
    if (!base) {
        return;
    }
    uint8_t *staging = (uint8_t *)game_va(VA_UI_TATTOO_STAGING);
    if (staging != base && game_api_is_readable(staging, TATTOO_ARRAY_BYTES)) {
        memcpy(staging, base, TATTOO_ARRAY_BYTES);
    }
}

static uint8_t *get_tattoo_array(void **out_user_data) {
    void *ud = game_api_get_user_data();
    if (!ud) {
        return NULL;
    }
    uint8_t *base = (uint8_t *)ud + TATTOO_ARRAY_OFFSET;
    if (!game_api_is_readable(base, TATTOO_ARRAY_BYTES)) {
        return NULL;
    }
    if (out_user_data) {
        *out_user_data = ud;
    }
    return base;
}

static int count_occupied_slots(const uint8_t *base) {
    int count = 0;
    for (int i = 0; i < TATTOO_SLOT_COUNT; i++) {
        const uint8_t *slot = base + (size_t)i * TATTOO_SLOT_STRIDE;
        uint32_t dw = *(const uint32_t *)(slot + 8);
        if ((dw & TATTOO_ID_MASK) == 0u) {
            break;
        }
        count++;
    }
    return count;
}

void tattoo_handle_slots(char *out_json, size_t out_sz) {
    if (!out_json || out_sz == 0) {
        return;
    }

    uint8_t *base = get_tattoo_array(NULL);
    if (!base) {
        snprintf(out_json, out_sz,
                 "{\"ok\":false,\"error\":\"myplayer_not_loaded\"}\n");
        return;
    }

    int count = count_occupied_slots(base);
    const size_t end_reserve = 3; /* "]}\n" */
    if (out_sz < 64) {
        snprintf(out_json, out_sz,
                 "{\"ok\":false,\"error\":\"buffer_too_small\"}\n");
        return;
    }

    size_t pos = 0;
    int n = snprintf(out_json + pos, out_sz - pos - end_reserve,
                     "{\"ok\":true,\"count\":%d,\"max_slots\":%d,\"slots\":[",
                     count, TATTOO_SLOT_COUNT);
    if (n < 0 || (size_t)n >= out_sz - pos - end_reserve) {
        snprintf(out_json, out_sz,
                 "{\"ok\":false,\"error\":\"buffer_too_small\"}\n");
        return;
    }
    pos += (size_t)n;

    TattooGetPosFn get_pos = (TattooGetPosFn)(void *)game_va(VA_TATTOO_GET_POS);
    TattooGetRotFn get_rot = (TattooGetRotFn)(void *)game_va(VA_TATTOO_GET_ROT);
    TattooGetScaleFn get_scale = (TattooGetScaleFn)(void *)game_va(VA_TATTOO_GET_SCALE);

    for (int i = 0; i < count; i++) {
        if (out_sz - pos <= end_reserve + 1) {
            break;
        }
        const uint8_t *slot = base + (size_t)i * TATTOO_SLOT_STRIDE;
        uint32_t dw = *(const uint32_t *)(slot + 8);
        int tattoo_id = (int)(dw & TATTOO_ID_MASK);
        int zone = (int)((dw >> TATTOO_ZONE_SHIFT) & TATTOO_ZONE_MASK);

        float x = 0.0f;
        float y = 0.0f;
        float sx = 0.0f;
        float sy = 0.0f;
        float rot = 0.0f;
        get_pos(slot, &x, &y);
        get_scale(slot, &sx, &sy);
        get_rot(slot, &rot);

        char iff_utf8[256] = {0};
        char iff_esc[512] = {0};
        if (get_tattoo_iff_utf8(tattoo_id, iff_utf8, sizeof(iff_utf8))) {
            json_escape_str(iff_utf8, iff_esc, sizeof(iff_esc));
        }

        size_t avail = out_sz - pos - end_reserve;
        n = snprintf(out_json + pos, avail,
                     "%s{\"slot\":%d,\"zone\":%d,\"tattoo_id\":%d,"
                     "\"x\":%.4f,\"y\":%.4f,\"scale_x\":%.4f,\"scale_y\":%.4f,"
                     "\"rotation\":%.4f,\"iff\":\"%s\"}",
                     i == 0 ? "" : ",", i, zone, tattoo_id,
                     (double)x, (double)y, (double)sx, (double)sy, (double)rot, iff_esc);
        if (n < 0 || (size_t)n >= avail) {
            out_json[pos] = '\0';
            break;
        }
        pos += (size_t)n;
    }

    snprintf(out_json + pos, out_sz - pos, "]}\n");
}

static void get_default_zone_transform(int zone, float *out_x, float *out_y, float *out_scale) {
    /* Native per-zone placement defaults from TattooUI (0x140d2b351..0x140d2b3df) */
    switch (zone) {
    case 0: /* left_arm */
        *out_x = 0.21f;
        *out_y = -0.27f;
        *out_scale = 0.40f;
        break;
    case 1: /* right_arm */
        *out_x = 0.13f;
        *out_y = -0.27f;
        *out_scale = 0.40f;
        break;
    case 4: /* left_leg */
    case 5: /* right_leg */
        *out_x = -0.09f;
        *out_y = -0.16f;
        *out_scale = 0.30f;
        break;
    case 6: /* head_neck */
        *out_x = -0.47f;
        *out_y = 0.31f;
        *out_scale = 0.25f;
        break;
    default: /* 2: chest, 3: back */
        *out_x = 0.0f;
        *out_y = 0.0f;
        *out_scale = 0.25f;
        break;
    }
}

void tattoo_handle_inject(int zone, int tattoo_id,
                          bool has_slot, int slot_idx,
                          bool has_x, float x,
                          bool has_y, float y,
                          bool has_scale, float scale,
                          bool has_rotation, float rotation,
                          char *out_json, size_t out_sz) {
    if (!out_json || out_sz == 0) {
        return;
    }

    void *user_data = NULL;
    uint8_t *base = get_tattoo_array(&user_data);
    if (!base) {
        snprintf(out_json, out_sz,
                 "{\"ok\":false,\"error\":\"myplayer_not_loaded\"}\n");
        return;
    }

    if (zone < 0 || zone > TATTOO_MAX_ZONE) {
        snprintf(out_json, out_sz,
                 "{\"ok\":false,\"error\":\"invalid_zone\",\"max\":%d}\n", TATTOO_MAX_ZONE);
        return;
    }

    if (tattoo_id < TATTOO_MIN_ID || tattoo_id > TATTOO_MAX_ID) {
        snprintf(out_json, out_sz,
                 "{\"ok\":false,\"error\":\"value_out_of_range\",\"min\":%d,\"max\":%d}\n",
                 TATTOO_MIN_ID, TATTOO_MAX_ID);
        return;
    }

    int count = count_occupied_slots(base);
    int target_slot = -1;
    if (!has_slot) {
        if (count >= TATTOO_SLOT_COUNT) {
            snprintf(out_json, out_sz,
                     "{\"ok\":false,\"error\":\"slots_full\",\"max_slots\":%d}\n",
                     TATTOO_SLOT_COUNT);
            return;
        }
        target_slot = count;
    } else {
        if (slot_idx < 0 || slot_idx >= TATTOO_SLOT_COUNT || slot_idx > count) {
            int max_allowed = (count < TATTOO_SLOT_COUNT) ? count : (TATTOO_SLOT_COUNT - 1);
            snprintf(out_json, out_sz,
                     "{\"ok\":false,\"error\":\"value_out_of_range\",\"max\":%d}\n",
                     max_allowed);
            return;
        }
        target_slot = slot_idx;
    }

    uint8_t *slot = base + (size_t)target_slot * TATTOO_SLOT_STRIDE;
    TattooClearFn clear_fn = (TattooClearFn)(void *)game_va(VA_TATTOO_CLEAR);
    TattooSetPosFn set_pos = (TattooSetPosFn)(void *)game_va(VA_TATTOO_SET_POS);
    TattooSetScaleFn set_scale = (TattooSetScaleFn)(void *)game_va(VA_TATTOO_SET_SCALE);
    TattooSetRotFn set_rot = (TattooSetRotFn)(void *)game_va(VA_TATTOO_SET_ROT);
    TattooMarkDirtyFn mark_dirty = (TattooMarkDirtyFn)(void *)game_va(VA_TATTOO_MARK_DIRTY);

    clear_fn(slot);

    uint32_t cur = *(uint32_t *)(slot + 8);
    uint32_t packed = (cur & ~TATTOO_SLOT_BITS) |
                      ((uint32_t)tattoo_id & TATTOO_ID_MASK) |
                      (((uint32_t)zone & TATTOO_ZONE_MASK) << TATTOO_ZONE_SHIFT);
    *(uint32_t *)(slot + 8) = packed;

    float def_x = 0.0f;
    float def_y = 0.0f;
    float def_scale = 0.25f;
    get_default_zone_transform(zone, &def_x, &def_y, &def_scale);

    float use_x = has_x ? x : def_x;
    float use_y = has_y ? y : def_y;
    float use_scale = has_scale ? scale : def_scale;
    float use_rot = has_rotation ? rotation : 0.0f;

    set_pos(slot, use_x, use_y);
    set_scale(slot, use_scale, use_scale);
    set_rot(slot, use_rot);
    sync_ui_tattoo_staging(base);
    mark_dirty(user_data, 1);
    mod_ipc_request_main_actions(MAIN_ACTION_REFRESH_TATTOOS);

    int new_count = (target_slot == count) ? (count + 1) : count;
    snprintf(out_json, out_sz,
             "{\"ok\":true,\"slot\":%d,\"zone\":%d,\"tattoo_id\":%d,\"count\":%d}\n",
             target_slot, zone, tattoo_id, new_count);
}

void tattoo_handle_remove(int slot_idx, char *out_json, size_t out_sz) {
    if (!out_json || out_sz == 0) {
        return;
    }

    void *user_data = NULL;
    uint8_t *base = get_tattoo_array(&user_data);
    if (!base) {
        snprintf(out_json, out_sz,
                 "{\"ok\":false,\"error\":\"myplayer_not_loaded\"}\n");
        return;
    }

    int count = count_occupied_slots(base);
    if (slot_idx < 0 || slot_idx >= count) {
        snprintf(out_json, out_sz,
                 "{\"ok\":false,\"error\":\"value_out_of_range\",\"count\":%d}\n", count);
        return;
    }

    if (slot_idx < count - 1) {
        memmove(base + (size_t)slot_idx * TATTOO_SLOT_STRIDE,
                base + (size_t)(slot_idx + 1) * TATTOO_SLOT_STRIDE,
                (size_t)(count - 1 - slot_idx) * TATTOO_SLOT_STRIDE);
    }

    TattooClearFn clear_fn = (TattooClearFn)(void *)game_va(VA_TATTOO_CLEAR);
    TattooMarkDirtyFn mark_dirty = (TattooMarkDirtyFn)(void *)game_va(VA_TATTOO_MARK_DIRTY);

    clear_fn(base + (size_t)(count - 1) * TATTOO_SLOT_STRIDE);
    sync_ui_tattoo_staging(base);
    mark_dirty(user_data, 1);
    mod_ipc_request_main_actions(MAIN_ACTION_REFRESH_TATTOOS);

    snprintf(out_json, out_sz,
             "{\"ok\":true,\"removed_slot\":%d,\"count\":%d}\n",
             slot_idx, count - 1);
}

void tattoo_handle_clear(char *out_json, size_t out_sz) {
    if (!out_json || out_sz == 0) {
        return;
    }

    void *user_data = NULL;
    uint8_t *base = get_tattoo_array(&user_data);
    if (!base) {
        snprintf(out_json, out_sz,
                 "{\"ok\":false,\"error\":\"myplayer_not_loaded\"}\n");
        return;
    }

    int prev_count = count_occupied_slots(base);
    TattooClearFn clear_fn = (TattooClearFn)(void *)game_va(VA_TATTOO_CLEAR);
    TattooMarkDirtyFn mark_dirty = (TattooMarkDirtyFn)(void *)game_va(VA_TATTOO_MARK_DIRTY);

    for (int i = 0; i < TATTOO_SLOT_COUNT; i++) {
        clear_fn(base + (size_t)i * TATTOO_SLOT_STRIDE);
    }
    sync_ui_tattoo_staging(base);
    mark_dirty(user_data, 1);
    mod_ipc_request_main_actions(MAIN_ACTION_REFRESH_TATTOOS);

    snprintf(out_json, out_sz,
             "{\"ok\":true,\"cleared\":%d}\n", prev_count);
}

bool tattoo_dump_catalog(const char *catalog_path) {
    if (!catalog_path || catalog_path[0] == '\0') {
        return false;
    }

    char tmp_path[520];
    int pn = snprintf(tmp_path, sizeof(tmp_path), "%s.tmp", catalog_path);
    if (pn < 0 || (size_t)pn >= sizeof(tmp_path)) {
        return false;
    }

    FILE *f = fopen(tmp_path, "wb");
    if (!f) {
        return false;
    }

    bool ok = (fprintf(f, "{\n  \"tattoos\": [\n") >= 0);
    int written = 0;
    for (int id = TATTOO_MIN_ID; ok && id <= TATTOO_MAX_ID; id++) {
        char iff_utf8[256] = {0};
        if (!get_tattoo_iff_utf8(id, iff_utf8, sizeof(iff_utf8))) {
            continue;
        }
        char iff_esc[512] = {0};
        json_escape_str(iff_utf8, iff_esc, sizeof(iff_esc));
        if (fprintf(f, "%s    {\"id\":%d,\"name\":\"%s\",\"path\":\"%s\"}",
                    written == 0 ? "" : ",\n", id, iff_esc, iff_esc) < 0) {
            ok = false;
        } else {
            written++;
        }
    }
    if (ok && fprintf(f, "\n  ]\n}\n") < 0) {
        ok = false;
    }
    if (fclose(f) != 0) {
        ok = false;
    }
    if (!ok) {
        DeleteFileA(tmp_path);
        return false;
    }
    if (!MoveFileExA(tmp_path, catalog_path, MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) {
        DeleteFileA(tmp_path);
        return false;
    }
    return true;
}

static void tattoo_release_own_render_targets(void) {
    if (!g_own_live_rts || !game_api_is_main_thread()) {
        return;
    }
    int32_t *active_flag = (int32_t *)game_va(VA_TATTOO_RT_ACTIVE_FLAG);
    if (game_api_is_readable(active_flag, sizeof(int32_t))) {
        *active_flag = 0;
    }

    const uint64_t slot_vas[4] = {
        VA_TATTOO_RT_CHEST,
        VA_TATTOO_RT_ARMS,
        VA_TATTOO_RT_NECK,
        VA_TATTOO_RT_LEGS,
    };
    RtReleaseGpuFn release_gpu = (RtReleaseGpuFn)(void *)game_va(VA_RT_RELEASE_GPU);

    for (int i = 0; i < 4; i++) {
        uint8_t *slot = (uint8_t *)game_va(slot_vas[i]);
        if (!game_api_is_readable(slot, 16)) {
            continue;
        }
        void *rt = *(void **)slot;
        int32_t created_ok = *(int32_t *)(slot + 8);
        if (created_ok != 0 && rt != NULL && game_api_is_readable(rt, sizeof(void *))) {
            release_gpu(rt);
        }
        *(int32_t *)(slot + 8) = 0;
        *(int32_t *)(slot + 12) = 0;
    }

    for (int i = 0; i < 4; i++) {
        uint8_t *slot = (uint8_t *)game_va(slot_vas[i]);
        if (!game_api_is_readable(slot, 16)) {
            continue;
        }
        void *rt = *(void **)slot;
        *(void **)slot = NULL;
        if (rt != NULL && game_api_is_readable(rt, sizeof(void *))) {
            const uintptr_t *vt = *(const uintptr_t *const *)rt;
            if (game_api_is_readable(vt, sizeof(void *))) {
                RtVirtualDtorFn dtor = (RtVirtualDtorFn)(void *)vt[0];
                if (dtor != NULL) {
                    dtor(rt, 1);
                }
            }
        }
    }

    g_own_live_rts = false;
}

static bool alloc_single_tattoo_rt(uint64_t slot_va, uint32_t dim,
                                   uint32_t alloc_line, uint32_t create_line) {
    uint8_t *slot = (uint8_t *)game_va(slot_va);
    if (!game_api_is_readable(slot, 16)) {
        return false;
    }

    EngineAllocFn engine_alloc = (EngineAllocFn)(void *)game_va(VA_ENGINE_ALLOC);
    RtCreateFn rt_create = (RtCreateFn)(void *)game_va(VA_RT_CREATE);
    uintptr_t rt_vtable = game_va(VA_RT_VTABLE);

    uint8_t *rt = (uint8_t *)engine_alloc(0x150u, 0xfec12778u, alloc_line, 0x10u, 1u);
    if (!rt || !game_api_is_readable(rt, 0x150u)) {
        return false;
    }

    *(uintptr_t *)(rt + 0x00) = rt_vtable;
    *(uint32_t *)(rt + 0x14) = 0u;
    *(uint64_t *)(rt + 0x70) = 0ULL;
    *(uint64_t *)(rt + 0x78) = 0ULL;
    *(uint64_t *)(rt + 0x110) = 0ULL;
    *(uint64_t *)(rt + 0x118) = 0ULL;

    *(void **)slot = rt;
    int ok = rt_create(rt, 0x1cu, dim, dim,
                       1u, 1u, 0u, NULL, 0u, 2u, NULL,
                       0xba2fe920u, 0xfec12778u, create_line);
    *(int32_t *)(slot + 8) = ok;
    *(int32_t *)(slot + 12) = 0;
    return ok != 0;
}

static bool tattoo_is_playercreate_loaded(void) {
    void *registry = (void *)game_va(VA_ARCHIVE_REGISTRY);
    if (!game_api_is_readable(registry, 0x20)) {
        return false;
    }
    FindArchiveByHashFn find_archive = (FindArchiveByHashFn)(void *)game_va(VA_FIND_ARCHIVE_BY_HASH);
    return find_archive(registry, HASH_PLAYERCREATE_IFF) != NULL;
}

static void tattoo_release_own_playercreate_archive(void) {
    if (!g_own_playercreate_iff || !game_api_is_main_thread()) {
        return;
    }
    void *res_mgr = (void *)game_va(VA_RESOURCE_MGR);
    if (game_api_is_readable(res_mgr, 0x40)) {
        UnloadResourceArchiveFn unload_archive =
            (UnloadResourceArchiveFn)(void *)game_va(VA_UNLOAD_RESOURCE_ARCHIVE);
        unload_archive(res_mgr, HASH_PLAYERCREATE_IFF, NULL, NULL, NULL);
    }
    g_own_playercreate_iff = false;
    g_pc_load_pending = false;
}

static void rebuild_live_tattoos(void *user_data, const uint8_t *base) {
    if (!user_data || !base) {
        return;
    }
    sync_ui_tattoo_staging(base);
    TattooMarkDirtyFn mark_dirty = (TattooMarkDirtyFn)(void *)game_va(VA_TATTOO_MARK_DIRTY);
    ClearTattooCacheFn clear_cache = (ClearTattooCacheFn)(void *)game_va(VA_CLEAR_TATTOO_CACHE);
    FlushTattooCompositorCacheFn flush_comp =
        (FlushTattooCompositorCacheFn)(void *)game_va(VA_FLUSH_TATTOO_COMPOSITOR_CACHE);
    FlushRenderUpdatesFn flush_render =
        (FlushRenderUpdatesFn)(void *)game_va(VA_FLUSH_RENDER_UPDATES);
    mark_dirty(user_data, 1);
    clear_cache();
    flush_comp();
    flush_render();
}

static bool tattoo_ensure_playercreate_archive(bool *out_just_became_ready) {
    if (out_just_became_ready) {
        *out_just_became_ready = false;
    }
    if (!game_api_is_main_thread()) {
        return false;
    }
    if (tattoo_is_playercreate_loaded()) {
        if (g_pc_load_pending) {
            g_pc_load_pending = false;
            if (out_just_became_ready) {
                *out_just_became_ready = true;
            }
        }
        return true;
    }
    if (g_pc_load_pending) {
        return false;
    }
    const int32_t *active_flag = (const int32_t *)game_va(VA_TATTOO_RT_ACTIVE_FLAG);
    if (!g_own_live_rts && game_api_is_readable(active_flag, sizeof(int32_t)) && *active_flag != 0) {
        return false;
    }

    const uint64_t *handle = (const uint64_t *)game_va(VA_PLAYERCREATE_ARCHIVE_HANDLE);
    void *res_mgr = (void *)game_va(VA_RESOURCE_MGR);
    const wchar_t *iff_wstr = (const wchar_t *)game_va(VA_PLAYERCREATE_IFF_WSTR);
    if (!game_api_is_readable(handle, 0x20) ||
        !game_api_is_readable(res_mgr, 0x40) ||
        !game_api_is_readable(iff_wstr, 34)) {
        return false;
    }
    /* Guard against linking assert at 0x141369a8b if handle+0x10 is already non-empty */
    if (handle[2] != 0ULL && handle[2] != (uint64_t)(uintptr_t)handle) {
        return false;
    }

    LoadResourceArchiveFn load_archive =
        (LoadResourceArchiveFn)(void *)game_va(VA_LOAD_RESOURCE_ARCHIVE);
    load_archive(res_mgr, (void *)handle, HASH_PLAYERCREATE_IFF, iff_wstr,
                 NULL, NULL, NULL, NULL, NULL, 0u,
                 NULL, 1u, 2u, 0xfec12778u, 0x29bu);
    g_own_playercreate_iff = true;
    g_pc_load_pending = true;

    static LONG s_queue_logs = 0;
    if (InterlockedIncrement(&s_queue_logs) <= 16) {
        mod_ipc_log("[tattoos] Queued playercreate.iff (0x%08x) load for live 3D TattooCompositor",
                    HASH_PLAYERCREATE_IFF);
    }
    return false;
}

void tattoo_ensure_live_render_targets(void) {
    if (!game_api_is_main_thread()) {
        return;
    }
    if (!game_api_get_myplayer()) {
        return;
    }
    void *user_data = NULL;
    uint8_t *base = get_tattoo_array(&user_data);
    if (!base) {
        return;
    }
    if (!g_tattoos_unlocked && count_occupied_slots(base) == 0) {
        return;
    }

    bool pc_just_ready = false;
    if (!tattoo_ensure_playercreate_archive(&pc_just_ready)) {
        return;
    }

    int32_t *active_flag = (int32_t *)game_va(VA_TATTOO_RT_ACTIVE_FLAG);
    if (!game_api_is_readable(active_flag, sizeof(int32_t))) {
        return;
    }
    if (*active_flag == 0) {
        const void *gfx_slot = (const void *)game_va(VA_GFX_CONFIG_PTR);
        if (!game_api_is_readable(gfx_slot, sizeof(void *))) {
            return;
        }
        const uint8_t *gfx_cfg = *(const uint8_t *const *)gfx_slot;
        if (!gfx_cfg || !game_api_is_readable(gfx_cfg, 0x8b40u)) {
            return;
        }

        uint32_t lod = gfx_cfg[0x8b3f];
        if (lod > 3u) {
            lod = 0u;
        }
        uint32_t dim_chest = 0x400u >> lod;
        uint32_t dim_arms  = 0x800u >> lod;

        g_own_live_rts = true;
        bool ok_arms  = alloc_single_tattoo_rt(VA_TATTOO_RT_ARMS,  dim_arms,  0x2acu, 0x2adu);
        bool ok_chest = alloc_single_tattoo_rt(VA_TATTOO_RT_CHEST, dim_chest, 0x2b0u, 0x2b1u);
        bool ok_neck  = alloc_single_tattoo_rt(VA_TATTOO_RT_NECK,  dim_chest, 0x2b4u, 0x2b5u);
        bool ok_legs  = alloc_single_tattoo_rt(VA_TATTOO_RT_LEGS,  dim_chest, 0x2b8u, 0x2b9u);

        if (ok_arms && ok_chest && ok_neck && ok_legs) {
            *active_flag = 1;
            static LONG s_rt_log_count = 0;
            if (InterlockedIncrement(&s_rt_log_count) <= 8) {
                mod_ipc_log("[tattoos] Initialized live 3D TattooCompositor RTs (arms=%ux%u body=%ux%u occupied=%d pc_loaded=%d)",
                            dim_arms, dim_arms, dim_chest, dim_chest,
                            count_occupied_slots(base), tattoo_is_playercreate_loaded() ? 1 : 0);
            }
        } else {
            tattoo_release_own_render_targets();
            return;
        }
    }

    if (pc_just_ready) {
        int occ = count_occupied_slots(base);
        static LONG s_ready_logs = 0;
        if (InterlockedIncrement(&s_ready_logs) <= 16) {
            mod_ipc_log("[tattoos] playercreate.iff (0x%08x) loaded and ready (occupied_slots=%d rt_active=%d)",
                        HASH_PLAYERCREATE_IFF, occ, *active_flag);
        }
        if (occ > 0) {
            rebuild_live_tattoos(user_data, base);
        }
    }
}

static int hook_edit_mp_load_playercreate(
    void *res_mgr, void *archive_handle, uint32_t hash, const wchar_t *wname,
    void *a5, void *a6, void *a7, void *a8, void *a9, uint32_t a10,
    void *a11, uint32_t a12, uint32_t a13, uint32_t tag, uint32_t line) {
    if (hash == HASH_PLAYERCREATE_IFF && tattoo_is_playercreate_loaded()) {
        g_pc_load_pending = false;
        return 0;
    }
    LoadResourceArchiveFn load_archive =
        (LoadResourceArchiveFn)(void *)game_va(VA_LOAD_RESOURCE_ARCHIVE);
    return load_archive(res_mgr, archive_handle, hash, wname,
                        a5, a6, a7, a8, a9, a10, a11, a12, a13, tag, line);
}

static void hook_edit_mp_tattoo_init(void *self) {
    tattoo_release_own_render_targets();
    if (g_orig_edit_mp_tattoo_init) {
        g_orig_edit_mp_tattoo_init(self);
    }
}

static void hook_edit_mp_tattoo_close(void *self) {
    if (g_orig_edit_mp_tattoo_close) {
        g_orig_edit_mp_tattoo_close(self);
    }
    if (tattoo_is_playercreate_loaded()) {
        g_own_playercreate_iff = true;
        g_pc_load_pending = false;
    }
    tattoo_ensure_live_render_targets();

    const int32_t *active_flag = (const int32_t *)game_va(VA_TATTOO_RT_ACTIVE_FLAG);
    int rt_active = game_api_is_readable(active_flag, sizeof(int32_t)) ? *active_flag : 0;
    uint8_t *base = get_tattoo_array(NULL);
    int occ = base ? count_occupied_slots(base) : 0;
    static LONG s_close_logs = 0;
    if (InterlockedIncrement(&s_close_logs) <= 16) {
        mod_ipc_log("[tattoos] EditMpTattooClose restored live RTs (pc_loaded=%d rt_active=%d occupied=%d)",
                    tattoo_is_playercreate_loaded() ? 1 : 0, rt_active, occ);
    }
}

void tattoo_install_hooks(void) {
    if (g_tattoo_hooks_installed) {
        return;
    }
    bool ok = true;
    if (mem_patch_func_detour(game_va(VA_EDIT_MP_TATTOO_INIT),
                              kEditMpTattooInitPrologue,
                              sizeof(kEditMpTattooInitPrologue),
                              (void *)hook_edit_mp_tattoo_init,
                              (void **)&g_orig_edit_mp_tattoo_init,
                              "EditMpTattooInit") != 0) {
        ok = false;
    }
    if (mem_patch_func_detour(game_va(VA_EDIT_MP_TATTOO_CLOSE),
                              kEditMpTattooClosePrologue,
                              sizeof(kEditMpTattooClosePrologue),
                              (void *)hook_edit_mp_tattoo_close,
                              (void **)&g_orig_edit_mp_tattoo_close,
                              "EditMpTattooClose") != 0) {
        ok = false;
    }
    if (mem_patch_call_detour(game_va(VA_EDIT_MP_LOAD_PLAYERCREATE_CALL),
                              kEditMpLoadPlayercreateCallOrig,
                              (void *)hook_edit_mp_load_playercreate,
                              "EditMpLoadPlayercreate") != 0) {
        ok = false;
    }
    if (ok) {
        g_tattoo_hooks_installed = true;
    }
}

void tattoo_refresh_on_main_thread(void) {
    if (!game_api_is_main_thread()) {
        return;
    }
    void *user_data = NULL;
    uint8_t *base = get_tattoo_array(&user_data);
    if (!base) {
        return;
    }
    tattoo_ensure_live_render_targets();
    rebuild_live_tattoos(user_data, base);

    const int32_t *active_flag = (const int32_t *)game_va(VA_TATTOO_RT_ACTIVE_FLAG);
    int rt_active = game_api_is_readable(active_flag, sizeof(int32_t)) ? *active_flag : 0;
    mod_ipc_log("[tattoos] Refreshed live tattoos (occupied_slots=%d pc_loaded=%d rt_active=%d)",
                count_occupied_slots(base),
                tattoo_is_playercreate_loaded() ? 1 : 0,
                rt_active);
}

void tattoo_sync_on_mycourt_entry(void) {
    if (!game_api_is_main_thread()) {
        return;
    }
    void *user_data = NULL;
    uint8_t *base = get_tattoo_array(&user_data);
    if (!base) {
        return;
    }
    int occ = count_occupied_slots(base);
    if (!g_tattoos_unlocked && occ == 0) {
        return;
    }
    tattoo_ensure_live_render_targets();
    rebuild_live_tattoos(user_data, base);
    mod_ipc_log("[tattoos] Synced MyCOURT tattoo state (unlocked=%d occupied=%d pc_loaded=%d)",
                g_tattoos_unlocked ? 1 : 0, occ, tattoo_is_playercreate_loaded() ? 1 : 0);
}
