#include "mod_animations.h"
#include "game_api.h"
#include "mem_patch.h"

#include <stdio.h>
#include <string.h>
#include <windows.h>

typedef int (*AnimGetterFn)(void *player);
typedef void (*AnimSetterFn)(void *player, int value);
typedef const void *(*GetAnimBankFn)(int bank_id);
typedef const void *(*GetAnimEntryFn)(const void *bank, int value);
typedef uint32_t (*GetFreeThrowHashFn)(int value);
typedef const uint16_t *(*GetLocWStringFn)(const void *loc_table, uint32_t hash);

#define VA_GET_ANIM_BANK    0x1410426b0ULL
#define VA_GET_ANIM_ENTRY   0x141042fe0ULL
#define VA_GET_FT_HASH      0x141043670ULL
#define VA_GET_LOC_WSTRING  0x1412d8110ULL
#define VA_LOC_STRING_TABLE 0x143ad9880ULL

/*
 * IsAnimationOwned at 0x140bf69a0
 * Prologue: 48 89 5c 24 08 57 (mov qword ptr [rsp+8], rbx; push rdi)
 * Patched:  b8 01 00 00 00 c3 (mov eax, 1; ret)
 */
#define VA_IS_ANIMATION_OWNED 0x140bf69a0ULL
static const uint8_t kIsAnimOwnedOrig[6]    = { 0x48, 0x89, 0x5c, 0x24, 0x08, 0x57 };
static const uint8_t kIsAnimOwnedPatched[6] = { 0xb8, 0x01, 0x00, 0x00, 0x00, 0xc3 };

bool anim_set_unlock(bool enable) {
    if (enable) {
        return mem_patch_apply(game_va(VA_IS_ANIMATION_OWNED),
                               kIsAnimOwnedOrig, kIsAnimOwnedPatched,
                               sizeof(kIsAnimOwnedOrig), "IsAnimationOwned") == 0;
    } else {
        return mem_patch_revert(game_va(VA_IS_ANIMATION_OWNED),
                                kIsAnimOwnedOrig, kIsAnimOwnedPatched,
                                sizeof(kIsAnimOwnedOrig), "IsAnimationOwned") == 0;
    }
}

void anim_apply_startup_patch(bool unlock_animations) {
    (void)anim_set_unlock(unlock_animations);
}

/*
 * 44 animation & dunk package slots with verified leaf getter/setter VAs
 * (plus inline bitfield for rhythm_dribble) in NBA2K17.exe.bak.
 */
static const AnimSlotDef g_anim_slots[44] = {
    /* jumpshot (4) */
    { "shot_timing",         "jumpshot",    4, 0x14017d110ULL, 0x1404e35e0ULL, 0x6a86cu },
    { "shot_release",        "jumpshot",  218, 0x14017c460ULL, 0x1404e3590ULL, 0x6a8acu },
    { "shot_jumper",         "jumpshot",  194, 0x14017c450ULL, 0x1404e3580ULL, 0x6a8b0u },
    { "shot_contested",      "jumpshot",    3, 0x14017d0d0ULL, 0x1404e3540ULL, 0x6a8b4u },
    /* freethrow (1) */
    { "free_throw",          "freethrow", 153, 0x14017ca70ULL, 0x1404e3360ULL, 0x6a864u },
    /* dribble (12) */
    { "shot_dribble_pullup", "dribble",    48, 0x14017d0e0ULL, 0x1404e3560ULL, 0x6a8b8u },
    { "shot_spin",           "dribble",    21, 0x14017d100ULL, 0x1404e35c0ULL, 0x6a8bcu },
    { "shot_side_hop",       "dribble",    32, 0x14017d0f0ULL, 0x1404e35a0ULL, 0x6a8c0u },
    { "rhythm_dribble",      "dribble",    38, 0ULL,           0ULL,           0x6a884u },
    { "iso_sizeup",          "dribble",    11, 0x14017cbe0ULL, 0x1404e33d0ULL, 0x6a880u },
    { "iso_sizeup_hes",      "dribble",    16, 0x14017cc10ULL, 0x1404e3430ULL, 0x6a888u },
    { "iso_sizeup_bhb",      "dribble",    12, 0x14017cbf0ULL, 0x1404e33f0ULL, 0x6a894u },
    { "iso_sizeup_cross",    "dribble",    25, 0x14017cc00ULL, 0x1404e3410ULL, 0x6a88cu },
    { "iso_sizeup_tween",    "dribble",    24, 0x14017cc20ULL, 0x1404e3440ULL, 0x6a890u },
    { "iso_crossover",       "dribble",    14, 0x14017cbc0ULL, 0x1404e3390ULL, 0x6a870u },
    { "iso_behindback",      "dribble",    11, 0x14017cbb0ULL, 0x1404e3370ULL, 0x6a874u },
    { "iso_spin",            "dribble",    16, 0x14017cc30ULL, 0x1404e3460ULL, 0x6a878u },
    { "iso_hesitation",      "dribble",    11, 0x14017cbd0ULL, 0x1404e33b0ULL, 0x6a87cu },
    /* post (5) */
    { "post_roll",           "post",       18, 0x14017ce90ULL, 0x1404e3500ULL, 0x6a898u },
    { "post_hook",           "post",       14, 0x14017ce60ULL, 0x1404e34a0ULL, 0x6a89cu },
    { "post_1step_pullup",   "post",        9, 0x14017ce70ULL, 0x1404e34c0ULL, 0x6a8a0u },
    { "post_shimmy_shot",    "post",       15, 0x14017cea0ULL, 0x1404e3520ULL, 0x6a8a4u },
    { "post_protect_jumper", "post",        2, 0x14017ce80ULL, 0x1404e34e0ULL, 0x6a8a8u },
    /* layup (1) */
    { "layup",               "layup",      21, 0x14017cc70ULL, 0x1404e3480ULL, 0x6a860u },
    /* dunk (15) */
    { "dunk_1",              "dunk",       92, 0x14017c9b0ULL, 0x1404e3240ULL, 0x6a7f0u },
    { "dunk_2",              "dunk",       92, 0x14017c9c0ULL, 0x1404e3260ULL, 0x6a7f4u },
    { "dunk_3",              "dunk",       92, 0x14017c9d0ULL, 0x1404e3280ULL, 0x6a7f8u },
    { "dunk_4",              "dunk",       92, 0x14017c9e0ULL, 0x1404e32a0ULL, 0x6a7fcu },
    { "dunk_5",              "dunk",       92, 0x14017c9f0ULL, 0x1404e32c0ULL, 0x6a800u },
    { "dunk_6",              "dunk",       92, 0x14017ca00ULL, 0x1404e32e0ULL, 0x6a804u },
    { "dunk_7",              "dunk",       92, 0x14017ca10ULL, 0x1404e3300ULL, 0x6a808u },
    { "dunk_8",              "dunk",       92, 0x14017ca20ULL, 0x1404e3320ULL, 0x6a80cu },
    { "dunk_9",              "dunk",       92, 0x14017ca30ULL, 0x1404e3340ULL, 0x6a810u },
    { "dunk_10",             "dunk",       92, 0x14017c950ULL, 0x1404e3180ULL, 0x6a814u },
    { "dunk_11",             "dunk",       92, 0x14017c960ULL, 0x1404e31a0ULL, 0x6a818u },
    { "dunk_12",             "dunk",       92, 0x14017c970ULL, 0x1404e31c0ULL, 0x6a81cu },
    { "dunk_13",             "dunk",       92, 0x14017c980ULL, 0x1404e31e0ULL, 0x6a820u },
    { "dunk_14",             "dunk",       92, 0x14017c990ULL, 0x1404e3200ULL, 0x6a824u },
    { "dunk_15",             "dunk",       92, 0x14017c9a0ULL, 0x1404e3220ULL, 0x6a828u },
    /* intro (5) */
    { "pregame_intro_1",     "intro",      81, 0x14017d130ULL, 0x1404e3620ULL, 0x6a848u },
    { "pregame_intro_2",     "intro",      81, 0x14017d140ULL, 0x1404e3640ULL, 0x6a84cu },
    { "jumpball_stand",      "intro",      30, 0x14017d120ULL, 0x1404e3600ULL, 0x6a868u },
    { "best_hand",           "intro",       1, 0x14017cda0ULL, 0x1409dd3d0ULL, 0u },
    { "best_dunk_hand",      "intro",       1, 0x14017ca80ULL, 0x1409dd170ULL, 0u },
};

const AnimSlotDef *anim_get_slots(size_t *out_count) {
    if (out_count != NULL) {
        *out_count = sizeof(g_anim_slots) / sizeof(g_anim_slots[0]);
    }
    return g_anim_slots;
}

static bool slot_matches_filter(const AnimSlotDef *def, const char *category, const char *slot) {
    if (category != NULL && category[0] != '\0' && strcmp(def->category, category) != 0) {
        return false;
    }
    if (slot != NULL && slot[0] != '\0' && strcmp(def->name, slot) != 0) {
        return false;
    }
    return true;
}

static const AnimSlotDef *find_slot(const char *slot_name) {
    if (slot_name == NULL || slot_name[0] == '\0') {
        return NULL;
    }
    size_t count = sizeof(g_anim_slots) / sizeof(g_anim_slots[0]);
    for (size_t i = 0; i < count; i++) {
        if (strcmp(g_anim_slots[i].name, slot_name) == 0) {
            return &g_anim_slots[i];
        }
    }
    return NULL;
}

static int read_anim_slot_player(const void *player, const AnimSlotDef *def) {
    if (player == NULL) {
        return 0;
    }
    if (def->getter_va != 0) {
        AnimGetterFn getter = (AnimGetterFn)game_va(def->getter_va);
        return getter((void *)player);
    }
    if (strcmp(def->name, "rhythm_dribble") == 0 &&
        game_api_is_readable((const uint8_t *)player + 0x2fc, sizeof(uint32_t))) {
        uint32_t v = *(const uint32_t *)((const uint8_t *)player + 0x2fc);
        return (int)((v >> 23) & 0x3fu);
    }
    return 0;
}

static void write_anim_slot_player(void *player, const AnimSlotDef *def, int value) {
    if (player == NULL) {
        return;
    }
    if (def->setter_va != 0) {
        AnimSetterFn setter = (AnimSetterFn)game_va(def->setter_va);
        setter(player, value);
        return;
    }
    if (strcmp(def->name, "rhythm_dribble") == 0 &&
        game_api_is_readable((const uint8_t *)player + 0x2fc, sizeof(uint32_t))) {
        uint32_t *ptr = (uint32_t *)((uint8_t *)player + 0x2fc);
        *ptr = (*ptr & ~0x1f800000u) | (((uint32_t)value & 0x3fu) << 23);
    }
}

void anim_handle_get(const char *category, const char *slot, char *out_json, size_t out_sz) {
    if (out_json == NULL || out_sz == 0) {
        return;
    }

    void *myplayer = game_api_get_myplayer();
    void *ud_player = game_api_get_myplayer_userdata();
    void *read_p = myplayer ? myplayer : ud_player;
    if (read_p == NULL) {
        snprintf(out_json, out_sz, "{\"ok\":false,\"error\":\"myplayer_not_loaded\"}\n");
        return;
    }

    if (out_sz < 4) {
        out_json[0] = '\0';
        return;
    }

    size_t pos = 0;
    int n = snprintf(out_json + pos, out_sz - pos - 3, "{\"ok\":true,\"slots\":[");
    if (n < 0 || (size_t)n >= out_sz - pos - 3) {
        snprintf(out_json, out_sz, "{\"ok\":false,\"error\":\"buffer_too_small\"}\n");
        return;
    }
    pos += (size_t)n;

    size_t count = sizeof(g_anim_slots) / sizeof(g_anim_slots[0]);
    bool first = true;
    for (size_t i = 0; i < count; i++) {
        const AnimSlotDef *def = &g_anim_slots[i];
        if (!slot_matches_filter(def, category, slot)) {
            continue;
        }
        int val = read_anim_slot_player(read_p, def);

        if (out_sz - pos <= 4) {
            break;
        }
        n = snprintf(out_json + pos, out_sz - pos - 3,
                     "%s{\"name\":\"%s\",\"category\":\"%s\",\"value\":%d,\"max\":%d}",
                     first ? "" : ",", def->name, def->category, val, def->max_val);
        if (n < 0 || (size_t)n >= out_sz - pos - 3) {
            break;
        }
        pos += (size_t)n;
        first = false;
    }

    snprintf(out_json + pos, out_sz - pos, "]}\n");
}

static void clear_custom_jumper_flag(void *player) {
    if (player == NULL || !game_api_is_readable((const uint8_t *)player + 0xc8, sizeof(void *))) {
        return;
    }
    uint8_t *custom = *(uint8_t *const *)((const uint8_t *)player + 0xc8);
    if (custom != NULL && game_api_is_readable(custom + 0x10, sizeof(uint32_t))) {
        *(uint32_t *)(custom + 0x10) &= 0xffffc07fu;
    }
}

static void write_anim_slot_all(void *myplayer, void *ud_player, void *career,
                                const AnimSlotDef *def, int value) {
    write_anim_slot_player(myplayer, def, value);
    if (ud_player != NULL && ud_player != myplayer) {
        write_anim_slot_player(ud_player, def, value);
    }
    if (strcmp(def->name, "shot_release") == 0) {
        clear_custom_jumper_flag(myplayer);
        if (ud_player != myplayer) {
            clear_custom_jumper_flag(ud_player);
        }
    }
    if (career != NULL && def->career_offset != 0 &&
        game_api_is_readable((const uint8_t *)career + def->career_offset, sizeof(uint32_t))) {
        *(uint32_t *)((uint8_t *)career + def->career_offset) = (uint32_t)value;
    }
}

void anim_handle_set(const char *slot, int value, char *out_json, size_t out_sz) {
    if (out_json == NULL || out_sz == 0) {
        return;
    }

    void *myplayer = game_api_get_myplayer();
    void *ud_player = game_api_get_myplayer_userdata();
    void *read_p = myplayer ? myplayer : ud_player;
    if (read_p == NULL) {
        snprintf(out_json, out_sz, "{\"ok\":false,\"error\":\"myplayer_not_loaded\"}\n");
        return;
    }

    const AnimSlotDef *def = find_slot(slot);
    if (def == NULL) {
        snprintf(out_json, out_sz, "{\"ok\":false,\"error\":\"unknown_slot\"}\n");
        return;
    }

    if (value < 0 || value > def->max_val) {
        snprintf(out_json, out_sz, "{\"ok\":false,\"error\":\"value_out_of_range\"}\n");
        return;
    }

    void *career = game_api_get_career_data();
    write_anim_slot_all(myplayer, ud_player, career, def, value);

    snprintf(out_json, out_sz,
             "{\"ok\":true,\"slot\":\"%s\",\"value\":%d}\n",
             def->name, value);
}

void anim_handle_copy(int from_index, const char *category, char *out_json, size_t out_sz) {
    if (out_json == NULL || out_sz == 0) {
        return;
    }

    void *myplayer = game_api_get_myplayer();
    void *ud_player = game_api_get_myplayer_userdata();
    void *read_p = myplayer ? myplayer : ud_player;
    if (read_p == NULL) {
        snprintf(out_json, out_sz, "{\"ok\":false,\"error\":\"myplayer_not_loaded\"}\n");
        return;
    }

    void *src_player = game_api_get_player(from_index);
    if (src_player == NULL) {
        snprintf(out_json, out_sz, "{\"ok\":false,\"error\":\"invalid_player_index\"}\n");
        return;
    }

    void *career = game_api_get_career_data();
    size_t count = sizeof(g_anim_slots) / sizeof(g_anim_slots[0]);
    int copied = 0;
    for (size_t i = 0; i < count; i++) {
        const AnimSlotDef *def = &g_anim_slots[i];
        if (!slot_matches_filter(def, category, NULL)) {
            continue;
        }
        int val = read_anim_slot_player(src_player, def);
        if (val >= 0 && val <= def->max_val) {
            write_anim_slot_all(myplayer, ud_player, career, def, val);
            copied++;
        }
    }

    snprintf(out_json, out_sz,
             "{\"ok\":true,\"from_index\":%d,\"copied\":%d}\n",
             from_index, copied);
}

static int get_anim_bank_id(const char *slot_name) {
    if (strcmp(slot_name, "shot_release") == 0)        return 0x12;
    if (strcmp(slot_name, "shot_jumper") == 0)         return 0x13;
    if (strcmp(slot_name, "shot_contested") == 0)      return 0x15;
    if (strcmp(slot_name, "shot_dribble_pullup") == 0) return 0x16;
    if (strcmp(slot_name, "shot_spin") == 0)           return 0x18;
    if (strcmp(slot_name, "shot_side_hop") == 0)       return 0x19;
    if (strcmp(slot_name, "post_roll") == 0)           return 0x0a;
    if (strcmp(slot_name, "post_hook") == 0)           return 0x0b;
    if (strcmp(slot_name, "post_1step_pullup") == 0)   return 0x0c;
    if (strcmp(slot_name, "post_shimmy_shot") == 0)    return 0x0d;
    if (strcmp(slot_name, "post_protect_jumper") == 0) return 0x11;
    return -1;
}

static bool wstr_to_json_escaped_utf8(const uint16_t *wstr, char *out, size_t out_sz) {
    if (!wstr || !out || out_sz == 0) {
        return false;
    }
    int wlen = 0;
    while (wlen < 128) {
        if (!game_api_is_readable(&wstr[wlen], sizeof(uint16_t))) {
            return false;
        }
        if (wstr[wlen] == 0) {
            break;
        }
        wlen++;
    }
    if (wlen == 0) {
        out[0] = '\0';
        return false;
    }
    char utf8[256];
    int ulen = WideCharToMultiByte(CP_UTF8, 0, (const wchar_t *)wstr, wlen,
                                   utf8, (int)sizeof(utf8) - 1, NULL, NULL);
    if (ulen <= 0) {
        out[0] = '\0';
        return false;
    }
    utf8[ulen] = '\0';

    size_t j = 0;
    for (int i = 0; i < ulen && j + 2 < out_sz; i++) {
        unsigned char c = (unsigned char)utf8[i];
        if (c == '"' || c == '\\') {
            if (j + 2 >= out_sz) break;
            out[j++] = '\\';
            out[j++] = (char)c;
        } else if (c < 0x20) {
            if (j + 6 >= out_sz) break;
            j += (size_t)snprintf(out + j, out_sz - j, "\\u%04x", (unsigned int)c);
        } else {
            out[j++] = (char)c;
        }
    }
    out[j] = '\0';
    return j > 0;
}

bool anim_dump_catalog(const char *catalog_path) {
    if (catalog_path == NULL || catalog_path[0] == '\0') {
        return false;
    }

    char tmp_path[520];
    int n = snprintf(tmp_path, sizeof(tmp_path), "%s.tmp", catalog_path);
    if (n < 0 || (size_t)n >= sizeof(tmp_path)) {
        return false;
    }

    FILE *f = fopen(tmp_path, "wb");
    if (!f) {
        return false;
    }

    GetAnimBankFn get_anim_bank = (GetAnimBankFn)game_va(VA_GET_ANIM_BANK);
    GetAnimEntryFn get_anim_entry = (GetAnimEntryFn)game_va(VA_GET_ANIM_ENTRY);
    GetFreeThrowHashFn get_ft_hash = (GetFreeThrowHashFn)game_va(VA_GET_FT_HASH);
    GetLocWStringFn get_loc_wstring = (GetLocWStringFn)game_va(VA_GET_LOC_WSTRING);
    const void *loc_table = (const void *)game_va(VA_LOC_STRING_TABLE);

    bool ok = (fprintf(f, "{\"animations\":[") >= 0);
    size_t count = sizeof(g_anim_slots) / sizeof(g_anim_slots[0]);
    for (size_t i = 0; ok && i < count; i++) {
        const AnimSlotDef *def = &g_anim_slots[i];
        if (fprintf(f, "%s{\"name\":\"%s\",\"category\":\"%s\",\"max\":%d",
                    (i == 0) ? "" : ",", def->name, def->category, def->max_val) < 0) {
            ok = false;
            break;
        }

        int bank_id = get_anim_bank_id(def->name);
        bool is_ft = (strcmp(def->name, "free_throw") == 0);
        if (bank_id >= 0 || is_ft) {
            const void *bank = (bank_id >= 0) ? get_anim_bank(bank_id) : NULL;
            if (is_ft || (bank != NULL && game_api_is_readable(bank, 0x38))) {
                bool wrote_header = false;
                bool first_opt = true;
                for (int v = 0; ok && v <= def->max_val; v++) {
                    uint32_t hash = 0;
                    if (is_ft) {
                        hash = get_ft_hash(v);
                    } else {
                        const void *entry = get_anim_entry(bank, v);
                        if (entry != NULL && game_api_is_readable(entry, 8)) {
                            hash = *(const uint32_t *)((const uint8_t *)entry + 4);
                        }
                    }
                    if (hash == 0) {
                        continue;
                    }
                    const uint16_t *wstr = get_loc_wstring(loc_table, hash);
                    char esc_label[512];
                    if (wstr_to_json_escaped_utf8(wstr, esc_label, sizeof(esc_label))) {
                        if (!wrote_header) {
                            if (fprintf(f, ",\"options\":{") < 0) {
                                ok = false;
                                break;
                            }
                            wrote_header = true;
                        }
                        if (fprintf(f, "%s\"%d\":\"%s\"",
                                    first_opt ? "" : ",", v, esc_label) < 0) {
                            ok = false;
                            break;
                        }
                        first_opt = false;
                    }
                }
                if (ok && wrote_header && fprintf(f, "}") < 0) {
                    ok = false;
                }
            }
        }

        if (ok && fprintf(f, "}") < 0) {
            ok = false;
        }
    }
    if (ok && fprintf(f, "]}\n") < 0) {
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
