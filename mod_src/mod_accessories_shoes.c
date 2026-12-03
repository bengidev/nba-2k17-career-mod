#include "mod_accessories_shoes.h"
#include "game_api.h"
#include "mem_patch.h"
#include "mod_ipc.h"

#include <stdio.h>
#include <string.h>
#include <wchar.h>
#include <windows.h>

typedef int (*AccColorGetterFn)(void *player);
typedef void (*AccColorSetterFn)(void *player, int value);

/*
 * USERDATA_MYPLAYER::ValidateClothes at 0x1407a0510
 * Prologue: 48 89 5c 24 08 (mov qword ptr [rsp+8], rbx)
 * Patched:  c3 90 90 90 90 (ret; nop; nop; nop; nop)
 */
#define VA_VALIDATE_CLOTHES 0x1407a0510ULL
static const uint8_t kValidateClothesOrig[5]    = { 0x48, 0x89, 0x5c, 0x24, 0x08 };
static const uint8_t kValidateClothesPatched[5] = { 0xc3, 0x90, 0x90, 0x90, 0x90 };

/*
 * Retail Shoe DB getter, localized string lookup, and string table
 */
#define VA_GET_RETAIL_SHOE_DB 0x140bc84e0ULL
#define VA_GET_LOC_WSTRING    0x1412d8110ULL
#define VA_LOC_STRING_TABLE   0x143ad9880ULL

/*
 * NavMenu offline gate at 0x1407a9528
 * Original: e8 e3 ce 20 00 (call ...)
 * Patched:  e9 2f 03 00 00 (jmp +0x32f)
 */
#define VA_NAVMENU_OFFLINE_GATE 0x1407a9528ULL
static const uint8_t kNavMenuOfflineGateOrig[5]    = { 0xe8, 0xe3, 0xce, 0x20, 0x00 };
static const uint8_t kNavMenuOfflineGatePatched[5] = { 0xe9, 0x2f, 0x03, 0x00, 0x00 };

static bool g_acc_unlocked = false;
static bool g_shoe_unlocked = false;

static bool sync_validate_clothes_patch(void) {
    if (g_acc_unlocked || g_shoe_unlocked) {
        return mem_patch_apply(game_va(VA_VALIDATE_CLOTHES),
                               kValidateClothesOrig, kValidateClothesPatched,
                               sizeof(kValidateClothesOrig), "ValidateClothes") == 0;
    } else {
        return mem_patch_revert(game_va(VA_VALIDATE_CLOTHES),
                                kValidateClothesOrig, kValidateClothesPatched,
                                sizeof(kValidateClothesOrig), "ValidateClothes") == 0;
    }
}

void acc_shoes_apply_startup_patches(bool unlock_acc, bool unlock_shoes) {
    g_acc_unlocked = unlock_acc;
    g_shoe_unlocked = unlock_shoes;
    (void)sync_validate_clothes_patch();
}

bool acc_set_unlock(bool enable) {
    bool prev = g_acc_unlocked;
    g_acc_unlocked = enable;
    if (!sync_validate_clothes_patch()) {
        g_acc_unlocked = prev;
        return false;
    }
    return true;
}

bool shoe_set_unlock(bool enable) {
    bool prev = g_shoe_unlocked;
    g_shoe_unlocked = enable;
    if (!sync_validate_clothes_patch()) {
        g_shoe_unlocked = prev;
        return false;
    }
    return true;
}

bool career_menus_set_unlock(bool enable) {
    if (enable) {
        return mem_patch_apply(game_va(VA_NAVMENU_OFFLINE_GATE),
                               kNavMenuOfflineGateOrig, kNavMenuOfflineGatePatched,
                               sizeof(kNavMenuOfflineGateOrig), "NavMenuOfflineGate") == 0;
    } else {
        return mem_patch_revert(game_va(VA_NAVMENU_OFFLINE_GATE),
                                kNavMenuOfflineGateOrig, kNavMenuOfflineGatePatched,
                                sizeof(kNavMenuOfflineGateOrig), "NavMenuOfflineGate") == 0;
    }
}

void career_menus_apply_startup_patch(bool unlock_menus) {
    (void)career_menus_set_unlock(unlock_menus);
}

/*
 * 19 accessory slots from the 19-case switch at 0x14055cbd0..0x14055ce96.
 */
static const AccSlotDef g_acc_slots[19] = {
    { "headband",           0x138, 12, 0x3, 1 },   /* case 0 */
    { "undershirt",         0x13c,  4, 0x3, 3 },   /* case 1 */
    { "arm_sleeve_left",    0x13c, 18, 0x7, 6 },   /* case 2 */
    { "elbow_pad_left",     0x140,  0, 0xf, 7 },   /* case 3 */
    { "wristband_left",     0x140, 16, 0xf, 9 },   /* case 4 */
    { "finger_strap_left",  0x144,  0, 0xf, 5 },   /* case 5 */
    { "arm_sleeve_right",   0x13c, 25, 0x7, 6 },   /* case 6 */
    { "elbow_pad_right",    0x140,  8, 0xf, 7 },   /* case 7 */
    { "wristband_right",    0x140, 24, 0xf, 9 },   /* case 8 */
    { "finger_strap_right", 0x144,  8, 0xf, 5 },   /* case 9 */
    { "socks_home",         0x138, 18, 0x7, 7 },   /* case 10 */
    { "socks_away",         0x138, 21, 0x7, 7 },   /* case 11 */
    { "compression_pants",  0x13c, 10, 0xf, 2 },   /* case 12 */
    { "calf_sleeve_left",   0x144, 16, 0xf, 7 },   /* case 13 */
    { "knee_pad_left",      0x148,  0, 0xf, 5 },   /* case 14 */
    { "ankle_brace_left",   0x148, 16, 0xf, 2 },   /* case 15 */
    { "calf_sleeve_right",  0x144, 24, 0xf, 7 },   /* case 16 */
    { "knee_pad_right",     0x148,  8, 0xf, 5 },   /* case 17 */
    { "ankle_brace_right",  0x148, 24, 0xf, 2 },   /* case 18 */
};

/*
 * 32 accessory color getter/setter pairs (0x09d6..0x09f5, max 3).
 */
static const AccColorDef g_acc_colors[32] = {
    { "color_0_home",  3, 0x14017cce0ULL, 0x14057acc0ULL },
    { "color_0_away",  3, 0x14017ccd0ULL, 0x14057aca0ULL },
    { "color_1_home",  3, 0x14017cd00ULL, 0x14057ae40ULL },
    { "color_1_away",  3, 0x14017ccf0ULL, 0x14057ae20ULL },
    { "color_2_home",  3, 0x14017cd80ULL, 0x14057b480ULL },
    { "color_2_away",  3, 0x14017cd70ULL, 0x14057b460ULL },
    { "color_3_home",  3, 0x14017cd20ULL, 0x14057ae80ULL },
    { "color_3_away",  3, 0x14017cd10ULL, 0x14057ae60ULL },
    { "color_4_home",  3, 0x14017cef0ULL, 0x14057d220ULL },
    { "color_4_away",  3, 0x14017cee0ULL, 0x14057d200ULL },
    { "color_5_home",  3, 0x14017cf10ULL, 0x14057d400ULL },
    { "color_5_away",  3, 0x14017cf00ULL, 0x14057d3e0ULL },
    { "color_6_home",  3, 0x14017cf90ULL, 0x14057db70ULL },
    { "color_6_away",  3, 0x14017cf80ULL, 0x14057db50ULL },
    { "color_7_home",  3, 0x14017cf30ULL, 0x14057d440ULL },
    { "color_7_away",  3, 0x14017cf20ULL, 0x14057d420ULL },
    { "color_8_home",  3, 0x14017cd60ULL, 0x14057b220ULL },
    { "color_8_away",  3, 0x14017cd50ULL, 0x14057b200ULL },
    { "color_9_home",  3, 0x14017cd40ULL, 0x14057b030ULL },
    { "color_9_away",  3, 0x14017cd30ULL, 0x14057b010ULL },
    { "color_10_home", 3, 0x14017ccc0ULL, 0x14057abe0ULL },
    { "color_10_away", 3, 0x14017ccb0ULL, 0x14057abc0ULL },
    { "color_11_home", 3, 0x14017cf70ULL, 0x14057d890ULL },
    { "color_11_away", 3, 0x14017cf60ULL, 0x14057d870ULL },
    { "color_12_home", 3, 0x14017cf50ULL, 0x14057d6a0ULL },
    { "color_12_away", 3, 0x14017cf40ULL, 0x14057d680ULL },
    { "color_13_home", 3, 0x14017ced0ULL, 0x14057d140ULL },
    { "color_13_away", 3, 0x14017cec0ULL, 0x14057d120ULL },
    { "color_14_home", 3, 0x14017d0a0ULL, 0x14057dbf0ULL },
    { "color_14_away", 3, 0x14017d090ULL, 0x14057dbd0ULL },
    { "color_15_home", 3, 0x14017d0c0ULL, 0x14057dc80ULL },
    { "color_15_away", 3, 0x14017d0b0ULL, 0x14057dc60ULL },
};

static int read_acc_slot(const void *player, const AccSlotDef *def) {
    if (!player || !game_api_is_readable((const uint8_t *)player + 0x138, 0x14)) {
        return 0;
    }
    const uint8_t *base = (const uint8_t *)player + def->offset;
    uint32_t val = *(const uint32_t *)base;
    return (int)((val >> def->shift) & def->mask);
}

static void write_acc_slot(void *player, const AccSlotDef *def, int value) {
    if (!player || !game_api_is_readable((const uint8_t *)player + 0x138, 0x14)) {
        return;
    }
    uint8_t *base = (uint8_t *)player + def->offset;
    uint32_t cur = *(uint32_t *)base;
    uint32_t cleared = cur & ~(def->mask << def->shift);
    *(uint32_t *)base = cleared | (((uint32_t)value & def->mask) << def->shift);
}

static const AccSlotDef *find_acc_slot(const char *name) {
    if (!name) return NULL;
    for (size_t i = 0; i < sizeof(g_acc_slots) / sizeof(g_acc_slots[0]); i++) {
        if (strcmp(g_acc_slots[i].name, name) == 0) {
            return &g_acc_slots[i];
        }
    }
    return NULL;
}

static const AccColorDef *find_acc_color(const char *name) {
    if (!name) return NULL;
    for (size_t i = 0; i < sizeof(g_acc_colors) / sizeof(g_acc_colors[0]); i++) {
        if (strcmp(g_acc_colors[i].name, name) == 0) {
            return &g_acc_colors[i];
        }
    }
    return NULL;
}

void acc_handle_get(const char *slot, char *out_json, size_t out_sz) {
    if (!out_json || out_sz == 0) return;

    void *mp_roster = game_api_get_myplayer();
    void *mp_ud = game_api_get_myplayer_userdata();
    void *mp = mp_roster ? mp_roster : mp_ud;
    if (!mp || !game_api_is_readable((const uint8_t *)mp + 0x138, 0x14)) {
        snprintf(out_json, out_sz,
                 "{\"ok\":false,\"error\":\"myplayer_not_loaded\"}\n");
        return;
    }

    if (slot && slot[0] != '\0') {
        const AccSlotDef *s = find_acc_slot(slot);
        if (s) {
            int val = read_acc_slot(mp, s);
            snprintf(out_json, out_sz,
                     "{\"ok\":true,\"accessories\":{\"%s\":%d}}\n", s->name, val);
            return;
        }
        const AccColorDef *c = find_acc_color(slot);
        if (c) {
            AccColorGetterFn fn = (AccColorGetterFn)(void *)game_va(c->getter_va);
            int val = fn(mp);
            snprintf(out_json, out_sz,
                     "{\"ok\":true,\"colors\":{\"%s\":%d}}\n", c->name, val);
            return;
        }
        snprintf(out_json, out_sz,
                 "{\"ok\":false,\"error\":\"unknown_slot\"}\n");
        return;
    }

    if (out_sz < 64) {
        snprintf(out_json, out_sz,
                 "{\"ok\":false,\"error\":\"buffer_too_small\"}\n");
        return;
    }

    /* Reserve 14 bytes for "},\"colors\":{}" + "}}\n" (11 + 3) plus NUL */
    const size_t mid_reserve = 14;
    const size_t end_reserve = 3; /* "}}\n" */
    size_t pos = 0;

    int n = snprintf(out_json + pos, out_sz - pos - mid_reserve,
                     "{\"ok\":true,\"accessories\":{");
    if (n < 0 || (size_t)n >= out_sz - pos - mid_reserve) {
        snprintf(out_json, out_sz,
                 "{\"ok\":false,\"error\":\"buffer_too_small\"}\n");
        return;
    }
    pos += (size_t)n;

    for (size_t i = 0; i < sizeof(g_acc_slots) / sizeof(g_acc_slots[0]); i++) {
        if (out_sz - pos <= mid_reserve + 1) {
            break;
        }
        size_t avail = out_sz - pos - mid_reserve;
        int val = read_acc_slot(mp, &g_acc_slots[i]);
        n = snprintf(out_json + pos, avail, "%s\"%s\":%d",
                     i == 0 ? "" : ",", g_acc_slots[i].name, val);
        if (n < 0 || (size_t)n >= avail) {
            out_json[pos] = '\0';
            break;
        }
        pos += (size_t)n;
    }

    if (out_sz - pos <= end_reserve + 1) {
        snprintf(out_json, out_sz,
                 "{\"ok\":false,\"error\":\"buffer_too_small\"}\n");
        return;
    }
    {
        size_t avail = out_sz - pos - end_reserve;
        n = snprintf(out_json + pos, avail, "},\"colors\":{");
        if (n < 0 || (size_t)n >= avail) {
            snprintf(out_json, out_sz,
                     "{\"ok\":false,\"error\":\"buffer_too_small\"}\n");
            return;
        }
        pos += (size_t)n;
    }

    for (size_t i = 0; i < sizeof(g_acc_colors) / sizeof(g_acc_colors[0]); i++) {
        if (out_sz - pos <= end_reserve + 1) {
            break;
        }
        size_t avail = out_sz - pos - end_reserve;
        AccColorGetterFn fn = (AccColorGetterFn)(void *)game_va(g_acc_colors[i].getter_va);
        int val = fn(mp);
        n = snprintf(out_json + pos, avail, "%s\"%s\":%d",
                     i == 0 ? "" : ",", g_acc_colors[i].name, val);
        if (n < 0 || (size_t)n >= avail) {
            out_json[pos] = '\0';
            break;
        }
        pos += (size_t)n;
    }
    snprintf(out_json + pos, out_sz - pos, "}}\n");
}

void acc_handle_set(const char *slot, int value, char *out_json, size_t out_sz) {
    if (!out_json || out_sz == 0) return;

    void *mp = game_api_get_myplayer();
    void *ud_mp = game_api_get_myplayer_userdata();
    bool mp_ok = (mp && game_api_is_readable((const uint8_t *)mp + 0x138, 0x14));
    bool ud_ok = (ud_mp && ud_mp != mp && game_api_is_readable((const uint8_t *)ud_mp + 0x138, 0x14));
    if (!mp_ok && !ud_ok) {
        snprintf(out_json, out_sz,
                 "{\"ok\":false,\"error\":\"myplayer_not_loaded\"}\n");
        return;
    }

    const AccSlotDef *s = find_acc_slot(slot);
    if (s) {
        if (value < 0 || value > s->max_val) {
            snprintf(out_json, out_sz,
                     "{\"ok\":false,\"error\":\"value_out_of_range\",\"max\":%d}\n", s->max_val);
            return;
        }
        if (mp_ok) write_acc_slot(mp, s, value);
        if (ud_ok) write_acc_slot(ud_mp, s, value);
        snprintf(out_json, out_sz,
                 "{\"ok\":true,\"slot\":\"%s\",\"value\":%d}\n", s->name, value);
        return;
    }

    const AccColorDef *c = find_acc_color(slot);
    if (c) {
        if (value < 0 || value > c->max_val) {
            snprintf(out_json, out_sz,
                     "{\"ok\":false,\"error\":\"value_out_of_range\",\"max\":%d}\n", c->max_val);
            return;
        }
        AccColorSetterFn fn = (AccColorSetterFn)(void *)game_va(c->setter_va);
        if (mp_ok) fn(mp, value);
        if (ud_ok) fn(ud_mp, value);
        snprintf(out_json, out_sz,
                 "{\"ok\":true,\"slot\":\"%s\",\"value\":%d}\n", c->name, value);
        return;
    }

    snprintf(out_json, out_sz,
             "{\"ok\":false,\"error\":\"unknown_slot\"}\n");
}

void acc_handle_copy(int from_index, char *out_json, size_t out_sz) {
    if (!out_json || out_sz == 0) return;

    void *mp = game_api_get_myplayer();
    void *ud_mp = game_api_get_myplayer_userdata();
    bool mp_ok = (mp && game_api_is_readable((const uint8_t *)mp + 0x138, 0x14));
    bool ud_ok = (ud_mp && ud_mp != mp && game_api_is_readable((const uint8_t *)ud_mp + 0x138, 0x14));
    if (!mp_ok && !ud_ok) {
        snprintf(out_json, out_sz,
                 "{\"ok\":false,\"error\":\"myplayer_not_loaded\"}\n");
        return;
    }

    void *src = game_api_get_player(from_index);
    if (!src || !game_api_is_readable((const uint8_t *)src + 0x138, 0x14)) {
        snprintf(out_json, out_sz,
                 "{\"ok\":false,\"error\":\"player_not_found\"}\n");
        return;
    }

    int copied = 0;
    for (size_t i = 0; i < sizeof(g_acc_slots) / sizeof(g_acc_slots[0]); i++) {
        int val = read_acc_slot(src, &g_acc_slots[i]);
        if (mp_ok) write_acc_slot(mp, &g_acc_slots[i], val);
        if (ud_ok) write_acc_slot(ud_mp, &g_acc_slots[i], val);
        copied++;
    }
    for (size_t i = 0; i < sizeof(g_acc_colors) / sizeof(g_acc_colors[0]); i++) {
        AccColorGetterFn gfn = (AccColorGetterFn)(void *)game_va(g_acc_colors[i].getter_va);
        AccColorSetterFn sfn = (AccColorSetterFn)(void *)game_va(g_acc_colors[i].setter_va);
        int cval = gfn(src);
        if (mp_ok) sfn(mp, cval);
        if (ud_ok) sfn(ud_mp, cval);
        copied++;
    }

    snprintf(out_json, out_sz,
             "{\"ok\":true,\"copied\":%d,\"from_index\":%d}\n", copied, from_index);
}

void shoe_handle_get(char *out_json, size_t out_sz) {
    if (!out_json || out_sz == 0) return;

    void *mp_roster = game_api_get_myplayer();
    void *mp_ud = game_api_get_myplayer_userdata();
    void *mp = mp_roster ? mp_roster : mp_ud;
    if (!mp) {
        snprintf(out_json, out_sz,
                 "{\"ok\":false,\"error\":\"myplayer_not_loaded\"}\n");
        return;
    }

    const uint8_t *p = (const uint8_t *)mp;
    if (!game_api_is_readable(p + 0x124, 12)) {
        snprintf(out_json, out_sz,
                 "{\"ok\":false,\"error\":\"myplayer_not_loaded\"}\n");
        return;
    }

    uint32_t packed = *(const uint32_t *)(p + 0x124);
    uint32_t home_id = packed & 0x3fffu;
    uint32_t away_id = (packed >> 14) & 0x3fffu;
    uint32_t home_custom = *(const uint32_t *)(p + 0x128);
    uint32_t away_custom = *(const uint32_t *)(p + 0x12c);

    snprintf(out_json, out_sz,
             "{\"ok\":true,\"home_shoe_id\":%u,\"away_shoe_id\":%u,"
             "\"home_shoe_custom_id\":%u,\"away_shoe_custom_id\":%u}\n",
             home_id, away_id, home_custom, away_custom);
}

void shoe_handle_set(const char *side, int shoe_id, uint32_t custom_id, bool has_custom_id,
                     char *out_json, size_t out_sz) {
    if (!out_json || out_sz == 0) return;

    void *mp = game_api_get_myplayer();
    void *ud_mp = game_api_get_myplayer_userdata();
    bool mp_ok = (mp && game_api_is_readable((const uint8_t *)mp + 0x124, 12));
    bool ud_ok = (ud_mp && ud_mp != mp && game_api_is_readable((const uint8_t *)ud_mp + 0x124, 12));
    if (!mp_ok && !ud_ok) {
        snprintf(out_json, out_sz,
                 "{\"ok\":false,\"error\":\"myplayer_not_loaded\"}\n");
        return;
    }

    if (shoe_id < 0 || shoe_id > 0x3fff) {
        snprintf(out_json, out_sz,
                 "{\"ok\":false,\"error\":\"value_out_of_range\",\"max\":16383}\n");
        return;
    }

    uint8_t *targets[2] = { mp_ok ? (uint8_t *)mp : NULL, ud_ok ? (uint8_t *)ud_mp : NULL };
    if (side && strcmp(side, "home") == 0) {
        for (int t = 0; t < 2; t++) {
            if (!targets[t]) continue;
            uint32_t packed = *(uint32_t *)(targets[t] + 0x124);
            *(uint32_t *)(targets[t] + 0x124) = (packed & ~0x3fffu) | ((uint32_t)shoe_id & 0x3fffu);
            if (has_custom_id) {
                *(uint32_t *)(targets[t] + 0x128) = custom_id;
            }
        }
    } else if (side && strcmp(side, "away") == 0) {
        for (int t = 0; t < 2; t++) {
            if (!targets[t]) continue;
            uint32_t packed = *(uint32_t *)(targets[t] + 0x124);
            *(uint32_t *)(targets[t] + 0x124) = (packed & ~(0x3fffu << 14)) | (((uint32_t)shoe_id & 0x3fffu) << 14);
            if (has_custom_id) {
                *(uint32_t *)(targets[t] + 0x12c) = custom_id;
            }
        }
    } else {
        snprintf(out_json, out_sz,
                 "{\"ok\":false,\"error\":\"unknown_slot\"}\n");
        return;
    }

    snprintf(out_json, out_sz,
             "{\"ok\":true,\"side\":\"%s\",\"shoe_id\":%d}\n", side, shoe_id);
}

void shoe_handle_copy(int from_index, char *out_json, size_t out_sz) {
    if (!out_json || out_sz == 0) return;

    void *mp = game_api_get_myplayer();
    void *ud_mp = game_api_get_myplayer_userdata();
    bool mp_ok = (mp && game_api_is_readable((const uint8_t *)mp + 0x124, 12));
    bool ud_ok = (ud_mp && ud_mp != mp && game_api_is_readable((const uint8_t *)ud_mp + 0x124, 12));
    if (!mp_ok && !ud_ok) {
        snprintf(out_json, out_sz,
                 "{\"ok\":false,\"error\":\"myplayer_not_loaded\"}\n");
        return;
    }

    void *src = game_api_get_player(from_index);
    if (!src) {
        snprintf(out_json, out_sz,
                 "{\"ok\":false,\"error\":\"player_not_found\"}\n");
        return;
    }

    const uint8_t *sp = (const uint8_t *)src;
    if (!game_api_is_readable(sp + 0x124, 12)) {
        snprintf(out_json, out_sz,
                 "{\"ok\":false,\"error\":\"player_not_found\"}\n");
        return;
    }

    uint32_t s_packed = *(const uint32_t *)(sp + 0x124);
    uint8_t *targets[2] = { mp_ok ? (uint8_t *)mp : NULL, ud_ok ? (uint8_t *)ud_mp : NULL };
    for (int t = 0; t < 2; t++) {
        if (!targets[t]) continue;
        uint32_t d_packed = *(uint32_t *)(targets[t] + 0x124);
        *(uint32_t *)(targets[t] + 0x124) = (d_packed & ~0x0fffffffu) | (s_packed & 0x0fffffffu);
        *(uint32_t *)(targets[t] + 0x128) = *(const uint32_t *)(sp + 0x128);
        *(uint32_t *)(targets[t] + 0x12c) = *(const uint32_t *)(sp + 0x12c);
    }

    snprintf(out_json, out_sz,
             "{\"ok\":true,\"from_index\":%d}\n", from_index);
}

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

static void wstring_to_json_escaped(const wchar_t *wname, size_t max_chars,
                                    const char *fallback,
                                    char *out_esc, size_t out_esc_sz) {
    char name_utf8[256];
    memset(name_utf8, 0, sizeof(name_utf8));
    if (wname != NULL && game_api_is_readable(wname, 4)) {
        size_t wlen = wcsnlen(wname, max_chars);
        if (wlen > 0) {
            int conv = WideCharToMultiByte(CP_UTF8, 0, wname, (int)wlen,
                                           name_utf8, (int)sizeof(name_utf8) - 1,
                                           NULL, NULL);
            if (conv > 0 && (size_t)conv < sizeof(name_utf8)) {
                name_utf8[conv] = '\0';
            } else {
                name_utf8[0] = '\0';
            }
        }
    }
    if (name_utf8[0] == '\0' && fallback != NULL) {
        snprintf(name_utf8, sizeof(name_utf8), "%s", fallback);
    }
    json_escape_str(name_utf8, out_esc, out_esc_sz);
}

bool acc_shoes_dump_catalog(const char *catalog_path) {
    if (!catalog_path || catalog_path[0] == '\0') {
        return false;
    }

    typedef const uint8_t *(*GetRetailShoeDBFn)(void);
    typedef const wchar_t *(*GetLocWStringFn)(const void *table, uint32_t hash);
    typedef void *(*GetShoeTableFn)(void);

    GetRetailShoeDBFn get_retail_db =
        (GetRetailShoeDBFn)(void *)game_va(VA_GET_RETAIL_SHOE_DB);
    GetLocWStringFn get_loc_wstr =
        (GetLocWStringFn)(void *)game_va(VA_GET_LOC_WSTRING);
    const void *loc_table = (const void *)game_va(VA_LOC_STRING_TABLE);

    const uint8_t *retail_arr = NULL;
    int32_t retail_count = 0;
    const uint8_t *db = get_retail_db();
    if (db != NULL && game_api_is_readable(db, 0x410)) {
        int32_t raw_count = *(const int32_t *)(db + 0x400);
        if (raw_count < 0) {
            raw_count = 0;
        } else if (raw_count > 4096) {
            raw_count = 4096;
        }
        const uint8_t *arr = *(const uint8_t *const *)(db + 0x408);
        if (arr != NULL && raw_count > 0 &&
            game_api_is_readable(arr, (size_t)raw_count * 0x1c)) {
            retail_arr = arr;
            retail_count = raw_count;
        }
    }

    GetShoeTableFn get_table = (GetShoeTableFn)(void *)game_va(0x140bc8300ULL);
    void *table = get_table();
    int32_t custom_count = 0;
    bool custom_ok = false;
    if (table != NULL && game_api_is_readable(table, 4)) {
        int32_t raw_custom = *(const int32_t *)table;
        if (raw_custom >= 0 && raw_custom <= 4096) {
            custom_count = raw_custom;
            custom_ok = true;
        }
    }

    if (retail_count == 0 && !custom_ok) {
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

    bool ok = (fprintf(f, "{\n  \"shoes\": [\n") >= 0);
    int32_t written = 0;

    for (int32_t i = 0; ok && i < retail_count; i++) {
        const uint8_t *entry = retail_arr + (size_t)i * 0x1c;
        uint16_t shoe_id = *(const uint16_t *)(entry + 0x00);
        uint32_t name_hash = *(const uint32_t *)(entry + 0x04);
        const wchar_t *wname = get_loc_wstr(loc_table, name_hash);
        char fallback[32];
        snprintf(fallback, sizeof(fallback), "Shoe #%u", (unsigned int)shoe_id);
        char esc[512];
        wstring_to_json_escaped(wname, 64, fallback, esc, sizeof(esc));
        if (fprintf(f, "%s    {\"id\":%u,\"custom_id\":0,\"name\":\"%s\",\"type\":\"retail\"}",
                    written == 0 ? "" : ",\n", (unsigned int)shoe_id, esc) < 0) {
            ok = false;
        } else {
            written++;
        }
    }

    if (custom_ok) {
        const uint8_t *entries = (const uint8_t *)table + 4;
        for (int32_t i = 0; ok && i < custom_count; i++) {
            const uint8_t *entry = entries + (size_t)i * 0x150;
            if (!game_api_is_readable(entry, 0x50)) {
                break;
            }
            uint32_t custom_uid = *(const uint32_t *)(entry + 0x04);
            uint32_t shoe_id = *(const uint32_t *)(entry + 0x48);
            const wchar_t *wname = (const wchar_t *)(entry + 0x08);
            char esc[512];
            wstring_to_json_escaped(wname, 32, NULL, esc, sizeof(esc));
            if (fprintf(f, "%s    {\"id\":%u,\"custom_id\":%u,\"name\":\"%s\",\"type\":\"custom\"}",
                        written == 0 ? "" : ",\n", shoe_id, custom_uid, esc) < 0) {
                ok = false;
            } else {
                written++;
            }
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
