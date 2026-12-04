#include "mod_animations.h"
#include "game_api.h"
#include "mem_patch.h"
#include "mod_ipc.h"

#include <stdio.h>
#include <string.h>
#include <windows.h>

typedef int (*AnimGetterFn)(void *player);
typedef void (*AnimSetterFn)(void *player, int value);
typedef const void *(*GetAnimBankFn)(int bank_id);
typedef const void *(*GetAnimEntryFn)(const void *bank, int value);
typedef uint32_t (*GetFreeThrowHashFn)(int value);
typedef const uint16_t *(*GetLocWStringFn)(const void *loc_table, uint32_t hash);

#define VA_GET_ANIM_BANK        0x1410426b0ULL
#define VA_GET_ANIM_ENTRY       0x141042fe0ULL
#define VA_GET_FT_HASH          0x141043670ULL
#define VA_GET_LOC_WSTRING      0x1412d8110ULL
#define VA_LOC_STRING_TABLE     0x143ad9880ULL
#define VA_FLUSH_RENDER_UPDATES 0x140bd2440ULL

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

/*
 * Experimental MyCourt/Park animations in NBA matches patch sites (NBA2K17.exe 1.12).
 * Note: Intentionally does NOT patch 0x14126850a (Park celeb BLACKTOPDATA+0x28..0x38,
 * empty in offline MyCAREER saves) or overwrite 0x141c54b00 (GameType anim bank bitmasks,
 * which would strip NBA 5v5 free-throw/inbound/timeout categories).
 */
#define VA_PARK_DUNK_REPERTOIRE_GATE  0x14061f2dcULL
#define VA_JUMPSHOT_LANDING_GATE      0x140f792f1ULL
#define VA_PARK_ANIM_BANK_LOADER_GATE 0x141176866ULL
#define VA_PARK_AMBIENT_JOG_GATE_1    0x1410d5056ULL
#define VA_PARK_AMBIENT_JOG_GATE_2    0x1410d53f8ULL

static const uint8_t kParkDunkGateOrig[6]     = { 0x0f, 0x84, 0xcb, 0x00, 0x00, 0x00 };
static const uint8_t kParkDunkGatePatched[6]  = { 0x90, 0x90, 0x90, 0x90, 0x90, 0x90 };
static const uint8_t kJumpshotGateOrig[2]     = { 0x74, 0x3d };
static const uint8_t kJumpshotGatePatched[2]  = { 0x90, 0x90 };
static const uint8_t kParkBankGateOrig[2]     = { 0x74, 0x0a };
static const uint8_t kParkBankGatePatched[2]  = { 0x90, 0x90 };
static const uint8_t kParkJog1Orig[3]         = { 0x0f, 0x44, 0xc7 };
static const uint8_t kParkJog1Patched[3]      = { 0x90, 0x90, 0x90 };
static const uint8_t kParkJog2Orig[3]         = { 0x0f, 0x44, 0xee };
static const uint8_t kParkJog2Patched[3]      = { 0x90, 0x90, 0x90 };

typedef struct {
    uint64_t va;
    const uint8_t *orig;
    const uint8_t *patched;
    size_t len;
    const char *name;
} AnimPatchSite;

static const AnimPatchSite g_park_in_nba_sites[5] = {
    { VA_PARK_DUNK_REPERTOIRE_GATE,  kParkDunkGateOrig, kParkDunkGatePatched, sizeof(kParkDunkGateOrig), "ParkDunkRepertoireGate" },
    { VA_JUMPSHOT_LANDING_GATE,      kJumpshotGateOrig, kJumpshotGatePatched, sizeof(kJumpshotGateOrig), "JumpshotLandingGate" },
    { VA_PARK_ANIM_BANK_LOADER_GATE, kParkBankGateOrig, kParkBankGatePatched, sizeof(kParkBankGateOrig), "ParkAnimBankLoaderGate" },
    { VA_PARK_AMBIENT_JOG_GATE_1,    kParkJog1Orig,     kParkJog1Patched,     sizeof(kParkJog1Orig),     "ParkAmbientJogGate1" },
    { VA_PARK_AMBIENT_JOG_GATE_2,    kParkJog2Orig,     kParkJog2Patched,     sizeof(kParkJog2Orig),     "ParkAmbientJogGate2" },
};

bool anim_set_park_in_nba(bool enable) {
    size_t count = sizeof(g_park_in_nba_sites) / sizeof(g_park_in_nba_sites[0]);
    if (enable) {
        for (size_t i = 0; i < count; i++) {
            const AnimPatchSite *s = &g_park_in_nba_sites[i];
            if (mem_patch_apply(game_va(s->va), s->orig, s->patched, s->len, s->name) != 0) {
                for (size_t j = i; j > 0; j--) {
                    const AnimPatchSite *prev = &g_park_in_nba_sites[j - 1];
                    (void)mem_patch_revert(game_va(prev->va), prev->orig, prev->patched, prev->len, prev->name);
                }
                return false;
            }
        }
        return true;
    } else {
        bool all_ok = true;
        for (size_t i = 0; i < count; i++) {
            const AnimPatchSite *s = &g_park_in_nba_sites[i];
            if (mem_patch_revert(game_va(s->va), s->orig, s->patched, s->len, s->name) != 0) {
                all_ok = false;
            }
        }
        return all_ok;
    }
}

void anim_apply_startup_patch(bool unlock_animations, bool enable_park_anims_in_nba) {
    (void)anim_set_unlock(unlock_animations);
    if (enable_park_anims_in_nba) {
        (void)anim_set_park_in_nba(true);
    }
}

/*
 * All 68 CareerData+0x6a7f0..0x6a8fc animation slots plus best_hand,
 * best_dunk_hand, and 9 BLACKTOPDATA+0x3c/+0x40 Contact Dunk & Alley-Oop
 * bitmask packages (79 slots total) with verified getter/setter VAs in NBA2K17.exe.bak.
 */
static const AnimSlotDef g_anim_slots[79] = {
    /* jumpshot (4) */
    { "shot_timing",         "jumpshot",    4, 0x14017d110ULL, 0x1404e35e0ULL, 0x6a86cu },
    { "shot_release",        "jumpshot",  218, 0x14017c460ULL, 0x1404e3590ULL, 0x6a8acu },
    { "shot_jumper",         "jumpshot",  194, 0x14017c450ULL, 0x1404e3580ULL, 0x6a8b0u },
    { "shot_contested",      "jumpshot",    3, 0x14017d0d0ULL, 0x1404e3540ULL, 0x6a8b4u },
    /* freethrow (1) */
    { "free_throw",          "freethrow", 153, 0x14017ca70ULL, 0x1404e3360ULL, 0x6a864u },
    /* dribble (13) */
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
    { "contact_dunk_1",      "dunk",        1, 0ULL,           0ULL,           0u },
    { "contact_dunk_2",      "dunk",        1, 0ULL,           0ULL,           0u },
    { "contact_dunk_3",      "dunk",        1, 0ULL,           0ULL,           0u },
    { "contact_dunk_bigman", "dunk",        1, 0ULL,           0ULL,           0u },
    { "alley_oop_pro",       "dunk",        1, 0ULL,           0ULL,           0u },
    { "alley_oop_elite",     "dunk",        1, 0ULL,           0ULL,           0u },
    /* park_dunk (10) */
    { "park_dunk_1",         "park_dunk",  92, 0x140515090ULL, 0x1405150d0ULL, 0x6a82cu },
    { "park_dunk_2",         "park_dunk",  92, 0x140515da0ULL, 0x140515de0ULL, 0x6a830u },
    { "park_dunk_3",         "park_dunk",  92, 0x140515e30ULL, 0x140515e70ULL, 0x6a834u },
    { "park_dunk_4",         "park_dunk",  92, 0x140515ec0ULL, 0x140515f10ULL, 0x6a838u },
    { "park_dunk_5",         "park_dunk",  92, 0x140515f60ULL, 0x140515fb0ULL, 0x6a83cu },
    { "park_dunk_6",         "park_dunk",  92, 0x140516000ULL, 0x140516050ULL, 0x6a840u },
    { "park_dunk_7",         "park_dunk",  92, 0x140515b40ULL, 0x140515b80ULL, 0x6a844u },
    { "park_alley_oop_1",    "park_dunk",   1, 0ULL,           0ULL,           0u },
    { "park_alley_oop_2",    "park_dunk",   1, 0ULL,           0ULL,           0u },
    { "park_alley_oop_3",    "park_dunk",   1, 0ULL,           0ULL,           0u },
    /* intro (5) */
    { "pregame_intro_1",     "intro",      81, 0x14017d130ULL, 0x1404e3620ULL, 0x6a848u },
    { "pregame_intro_2",     "intro",      81, 0x14017d140ULL, 0x1404e3640ULL, 0x6a84cu },
    { "jumpball_stand",      "intro",      30, 0x14017d120ULL, 0x1404e3600ULL, 0x6a868u },
    { "best_hand",           "intro",       1, 0x14017cda0ULL, 0x1409dd3d0ULL, 0u },
    { "best_dunk_hand",      "intro",       1, 0x14017ca80ULL, 0x1409dd170ULL, 0u },
    /* park (15) */
    { "flashy_pass_1",       "park",        7, 0x140515390ULL, 0x1405153e0ULL, 0x6a8c4u },
    { "flashy_pass_2",       "park",        7, 0x1405151c0ULL, 0x140515200ULL, 0x6a8c8u },
    { "flashy_pass_3",       "park",        7, 0x140515250ULL, 0x1405152a0ULL, 0x6a8ccu },
    { "flashy_pass_4",       "park",        7, 0x140515c70ULL, 0x140515cc0ULL, 0x6a8d0u },
    { "flashy_pass_5",       "park",        7, 0x1405152f0ULL, 0x140515340ULL, 0x6a8d4u },
    { "flashy_pass_6",       "park",        7, 0x140515430ULL, 0x140515480ULL, 0x6a8d8u },
    { "flashy_pass_7",       "park",        7, 0x1405160a0ULL, 0x1405160f0ULL, 0x6a8dcu },
    { "park_walk",           "park",      101, 0x140563350ULL, 0x140579fd0ULL, 0x6a850u },
    { "park_jog",            "park",       45, 0x140563310ULL, 0x140579f80ULL, 0x6a854u },
    { "park_flop",           "park",       20, 0x1405632d0ULL, 0x140579f30ULL, 0x6a858u },
    { "jumpshot_landing",    "park",       28, 0ULL,           0ULL,           0x6a85cu },
    { "park_idle_1",         "park",       81, 0x140515120ULL, 0x140515170ULL, 0x6a8f0u },
    { "park_idle_2",         "park",       81, 0x140515570ULL, 0x1405155c0ULL, 0x6a8f4u },
    { "park_idle_3",         "park",       81, 0x140515d10ULL, 0x140515d50ULL, 0x6a8f8u },
    { "park_idle_4",         "park",       81, 0x1405154d0ULL, 0x140515520ULL, 0x6a8fcu },
    /* celebration (4) */
    { "postgame_celeb_1",    "celebration", 362, 0x140563090ULL, 0x140579cc0ULL, 0x6a8e0u },
    { "postgame_celeb_2",    "celebration", 362, 0x1405630e0ULL, 0x140579d10ULL, 0x6a8e4u },
    { "postgame_celeb_3",    "celebration", 362, 0x140563130ULL, 0x140579d60ULL, 0x6a8e8u },
    { "postgame_celeb_4",    "celebration", 362, 0x140563180ULL, 0x140579db0ULL, 0x6a8ecu },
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

static bool is_dunk_package_slot(const AnimSlotDef *def) {
    return def != NULL &&
           (strncmp(def->name, "dunk_", 5) == 0 || strncmp(def->name, "park_dunk_", 10) == 0);
}

static int normalize_anim_write_value(const AnimSlotDef *def, int value) {
    /* NBA 2K17 SetAnimSlot (0x140bc2e7e) maps both 0 and 92 (0x5c) to 92 ("None"). */
    if (is_dunk_package_slot(def) && value == 0) {
        return 92;
    }
    return value;
}

typedef struct {
    const char *name;
    uint32_t offset;
    uint32_t bit;
} BlacktopBitmaskDef;

static const BlacktopBitmaskDef g_blacktop_bitmask_slots[9] = {
    { "contact_dunk_1",      0x3cu, 0u },
    { "contact_dunk_2",      0x3cu, 1u },
    { "contact_dunk_3",      0x3cu, 2u },
    { "contact_dunk_bigman", 0x3cu, 3u },
    { "alley_oop_pro",       0x40u, 1u },
    { "alley_oop_elite",     0x40u, 2u },
    { "park_alley_oop_1",    0x40u, 3u },
    { "park_alley_oop_2",    0x40u, 4u },
    { "park_alley_oop_3",    0x40u, 5u },
};

static bool resolve_blacktop_bitmask_slot(const char *name, uint32_t *out_offset, uint32_t *out_bit) {
    if (name == NULL || name[0] == '\0') {
        return false;
    }
    size_t count = sizeof(g_blacktop_bitmask_slots) / sizeof(g_blacktop_bitmask_slots[0]);
    for (size_t i = 0; i < count; i++) {
        if (strcmp(g_blacktop_bitmask_slots[i].name, name) == 0) {
            if (out_offset != NULL) *out_offset = g_blacktop_bitmask_slots[i].offset;
            if (out_bit != NULL) *out_bit = g_blacktop_bitmask_slots[i].bit;
            return true;
        }
    }
    return false;
}

static uint8_t *get_blacktop_ptr(const void *player) {
    if (player == NULL || !game_api_is_readable((const uint8_t *)player + 0xc8, sizeof(void *))) {
        return NULL;
    }
    uint8_t *bt = *(uint8_t *const *)((const uint8_t *)player + 0xc8);
    if (bt == NULL || !game_api_is_readable(bt + 0x3c, 8)) {
        return NULL;
    }
    return bt;
}

static int read_anim_slot_player(const void *player, const AnimSlotDef *def) {
    if (player == NULL) {
        return 0;
    }
    uint32_t bt_off = 0u;
    uint32_t bt_bit = 0u;
    if (resolve_blacktop_bitmask_slot(def->name, &bt_off, &bt_bit)) {
        const uint8_t *bt = get_blacktop_ptr(player);
        if (bt == NULL) {
            return 0;
        }
        uint32_t mask = *(const uint32_t *)(bt + bt_off);
        return ((mask >> bt_bit) & 1u) ? 1 : 0;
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
    if (strcmp(def->name, "jumpshot_landing") == 0 &&
        game_api_is_readable((const uint8_t *)player + 0x2bc, sizeof(uint32_t))) {
        uint32_t v = *(const uint32_t *)((const uint8_t *)player + 0x2bc);
        return (int)(v & 0x3fu);
    }
    return 0;
}

static void write_anim_slot_player(void *player, const AnimSlotDef *def, int value) {
    if (player == NULL) {
        return;
    }
    int hw_val = normalize_anim_write_value(def, value);
    uint32_t bt_off = 0u;
    uint32_t bt_bit = 0u;
    if (resolve_blacktop_bitmask_slot(def->name, &bt_off, &bt_bit)) {
        uint8_t *bt = get_blacktop_ptr(player);
        if (bt != NULL) {
            uint32_t *ptr = (uint32_t *)(bt + bt_off);
            if (hw_val != 0) {
                *ptr |= (1u << bt_bit);
            } else {
                *ptr &= ~(1u << bt_bit);
            }
        }
        return;
    }
    if (def->setter_va != 0) {
        AnimSetterFn setter = (AnimSetterFn)game_va(def->setter_va);
        setter(player, hw_val);
        if (is_dunk_package_slot(def) && hw_val >= 88 && hw_val <= 91) {
            uint8_t *bt = get_blacktop_ptr(player);
            if (bt != NULL) {
                *(uint32_t *)(bt + 0x3cu) |= (1u << (uint32_t)(hw_val - 88));
            }
        }
        return;
    }
    if (strcmp(def->name, "rhythm_dribble") == 0 &&
        game_api_is_readable((const uint8_t *)player + 0x2fc, sizeof(uint32_t))) {
        uint32_t *ptr = (uint32_t *)((uint8_t *)player + 0x2fc);
        *ptr = (*ptr & ~0x1f800000u) | (((uint32_t)hw_val & 0x3fu) << 23);
        return;
    }
    if (strcmp(def->name, "jumpshot_landing") == 0 &&
        game_api_is_readable((const uint8_t *)player + 0x2bc, sizeof(uint32_t))) {
        uint32_t *ptr = (uint32_t *)((uint8_t *)player + 0x2bc);
        *ptr = (*ptr & ~0x3fu) | ((uint32_t)hw_val & 0x3fu);
    }
}

void anim_handle_get(const char *category, const char *slot, char *out_json, size_t out_sz) {
    if (out_json == NULL || out_sz == 0) {
        return;
    }

    void *ud_player = game_api_get_myplayer_userdata();
    game_api_ensure_userdata_ext_ptrs(ud_player);
    void *myplayer = game_api_get_myplayer();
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
        const void *src = read_p;
        if (resolve_blacktop_bitmask_slot(def->name, NULL, NULL) &&
            get_blacktop_ptr(src) == NULL && ud_player != NULL) {
            src = ud_player;
        }
        int val = read_anim_slot_player(src, def);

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

static void ensure_career_anims_seeded(void *career, void *src_player) {
    if (career == NULL || src_player == NULL ||
        !game_api_is_readable((const uint8_t *)career + 0x6a7ef, 1)) {
        return;
    }
    if (*((const uint8_t *)career + 0x6a7ef) != 0) {
        return;
    }
    game_api_ensure_userdata_ext_ptrs(game_api_get_myplayer_userdata());
    size_t count = sizeof(g_anim_slots) / sizeof(g_anim_slots[0]);
    for (size_t i = 0; i < count; i++) {
        const AnimSlotDef *def = &g_anim_slots[i];
        if (def->career_offset == 0 ||
            !game_api_is_readable((const uint8_t *)career + def->career_offset, sizeof(uint32_t))) {
            continue;
        }
        int cur = read_anim_slot_player(src_player, def);
        if (cur < 0) cur = 0;
        if (cur > def->max_val) cur = def->max_val;
        *(uint32_t *)((uint8_t *)career + def->career_offset) = (uint32_t)cur;
    }
    *((uint8_t *)career + 0x6a7ef) = 1;
}

static void write_anim_slot_all(void *myplayer, void *ud_player, void *career,
                                const AnimSlotDef *def, int value) {
    int hw_val = normalize_anim_write_value(def, value);
    game_api_ensure_userdata_ext_ptrs(ud_player != NULL ? ud_player : game_api_get_myplayer_userdata());
    if (career != NULL && game_api_is_readable((const uint8_t *)career + 0x6a7ef, 1) &&
        *((const uint8_t *)career + 0x6a7ef) == 0) {
        ensure_career_anims_seeded(career, ud_player != NULL ? ud_player : myplayer);
    }
    write_anim_slot_player(myplayer, def, hw_val);
    if (ud_player != NULL && ud_player != myplayer) {
        write_anim_slot_player(ud_player, def, hw_val);
    }
    void *extra_targets[3] = {
        game_api_get_mode_active_player(),
        game_api_get_ui_edit_player(),
        game_api_get_court_template_player(),
    };
    for (int t = 0; t < 3; t++) {
        void *ep = extra_targets[t];
        if (!ep || ep == myplayer || ep == ud_player) {
            continue;
        }
        bool dup = false;
        for (int j = 0; j < t; j++) {
            if (extra_targets[j] == ep) {
                dup = true;
                break;
            }
        }
        if (!dup) {
            write_anim_slot_player(ep, def, hw_val);
        }
    }
    if (strcmp(def->name, "shot_release") == 0) {
        clear_custom_jumper_flag(myplayer);
        if (ud_player != NULL && ud_player != myplayer) {
            clear_custom_jumper_flag(ud_player);
        }
        for (int t = 0; t < 3; t++) {
            void *ep = extra_targets[t];
            if (ep && ep != myplayer && ep != ud_player) {
                clear_custom_jumper_flag(ep);
            }
        }
    }
    if (career != NULL && game_api_is_readable((const uint8_t *)career + 0x6a7ef, 1)) {
        *((uint8_t *)career + 0x6a7ef) = 1;
    }
    if (career != NULL && def->career_offset != 0 &&
        game_api_is_readable((const uint8_t *)career + def->career_offset, sizeof(uint32_t))) {
        *(uint32_t *)((uint8_t *)career + def->career_offset) = (uint32_t)hw_val;
    }
}

void anim_sync_userdata_to_player(void *dst_player) {
    if (dst_player == NULL) {
        return;
    }
    void *ud_player = game_api_get_myplayer_userdata();
    game_api_ensure_userdata_ext_ptrs(ud_player);
    void *career = game_api_get_career_data();
    bool career_seeded = (career != NULL &&
                          game_api_is_readable((const uint8_t *)career + 0x6a7ef, 1) &&
                          *((const uint8_t *)career + 0x6a7ef) != 0);
    if (!career_seeded && (ud_player == NULL || dst_player == ud_player)) {
        return;
    }

    size_t count = sizeof(g_anim_slots) / sizeof(g_anim_slots[0]);
    for (size_t i = 0; i < count; i++) {
        const AnimSlotDef *def = &g_anim_slots[i];
        int val = -1;
        if (career_seeded && def->career_offset != 0 &&
            game_api_is_readable((const uint8_t *)career + def->career_offset, sizeof(uint32_t))) {
            val = (int)(*(const uint32_t *)((const uint8_t *)career + def->career_offset));
            val = normalize_anim_write_value(def, val);
        } else if (ud_player != NULL && dst_player != ud_player) {
            val = read_anim_slot_player(ud_player, def);
        } else {
            continue;
        }
        if (val < 0 || val > def->max_val) {
            continue;
        }
        write_anim_slot_player(dst_player, def, val);
        if (career_seeded && ud_player != NULL && ud_player != dst_player) {
            write_anim_slot_player(ud_player, def, val);
        }
    }
}

void anim_refresh_on_main_thread(void) {
    if (!game_api_is_main_thread()) {
        return;
    }
    game_api_ensure_userdata_ext_ptrs(game_api_get_myplayer_userdata());
    void *targets[4] = {
        game_api_get_myplayer(),
        game_api_get_mode_active_player(),
        game_api_get_ui_edit_player(),
        game_api_get_court_template_player(),
    };
    for (int i = 0; i < 4; i++) {
        void *t = targets[i];
        if (t == NULL) {
            continue;
        }
        bool dup = false;
        for (int j = 0; j < i; j++) {
            if (targets[j] == t) {
                dup = true;
                break;
            }
        }
        if (!dup) {
            anim_sync_userdata_to_player(t);
        }
    }
    typedef void (*FlushRenderUpdatesFn)(void);
    FlushRenderUpdatesFn flush_updates =
        (FlushRenderUpdatesFn)(void *)game_va(VA_FLUSH_RENDER_UPDATES);
    flush_updates();
}

void anim_handle_set(const char *slot, int value, char *out_json, size_t out_sz) {
    if (out_json == NULL || out_sz == 0) {
        return;
    }

    void *ud_player = game_api_get_myplayer_userdata();
    game_api_ensure_userdata_ext_ptrs(ud_player);
    void *myplayer = game_api_get_myplayer();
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

    int written_val = normalize_anim_write_value(def, value);
    void *career = game_api_get_career_data();
    write_anim_slot_all(myplayer, ud_player, career, def, written_val);
    mod_ipc_request_main_actions(MAIN_ACTION_REFRESH_ANIMS);

    snprintf(out_json, out_sz,
             "{\"ok\":true,\"slot\":\"%s\",\"value\":%d}\n",
             def->name, written_val);
}

void anim_handle_copy(int from_index, const char *category, char *out_json, size_t out_sz) {
    if (out_json == NULL || out_sz == 0) {
        return;
    }

    void *ud_player = game_api_get_myplayer_userdata();
    game_api_ensure_userdata_ext_ptrs(ud_player);
    void *myplayer = game_api_get_myplayer();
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
    bool src_has_blacktop = (get_blacktop_ptr(src_player) != NULL);
    size_t count = sizeof(g_anim_slots) / sizeof(g_anim_slots[0]);
    int copied = 0;
    for (size_t i = 0; i < count; i++) {
        const AnimSlotDef *def = &g_anim_slots[i];
        if (!slot_matches_filter(def, category, NULL)) {
            continue;
        }
        if (resolve_blacktop_bitmask_slot(def->name, NULL, NULL) && !src_has_blacktop) {
            continue;
        }
        int val = read_anim_slot_player(src_player, def);
        if (val >= 0 && val <= def->max_val) {
            write_anim_slot_all(myplayer, ud_player, career, def, val);
            copied++;
        }
    }
    if (copied > 0) {
        mod_ipc_request_main_actions(MAIN_ACTION_REFRESH_ANIMS);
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

static uint64_t get_anim_loc_table_va(const char *slot_name) {
    if (strcmp(slot_name, "shot_timing") == 0)      return 0x141756558ULL;
    if (strcmp(slot_name, "rhythm_dribble") == 0)   return 0x14175a330ULL;
    if (strcmp(slot_name, "iso_sizeup") == 0)       return 0x14175a2f8ULL;
    if (strcmp(slot_name, "iso_sizeup_hes") == 0)   return 0x14175a3d0ULL;
    if (strcmp(slot_name, "iso_sizeup_bhb") == 0)   return 0x1417587b8ULL;
    if (strcmp(slot_name, "iso_sizeup_cross") == 0) return 0x14175a420ULL;
    if (strcmp(slot_name, "iso_sizeup_tween") == 0) return 0x14175a490ULL;
    if (strcmp(slot_name, "iso_crossover") == 0)    return 0x14175a210ULL;
    if (strcmp(slot_name, "iso_behindback") == 0)   return 0x14175a250ULL;
    if (strcmp(slot_name, "iso_spin") == 0)         return 0x14175a280ULL;
    if (strcmp(slot_name, "iso_hesitation") == 0)   return 0x14175a2c8ULL;
    if (strcmp(slot_name, "layup") == 0)            return 0x1417591f0ULL;
    if (strncmp(slot_name, "dunk_", 5) == 0 || strncmp(slot_name, "park_dunk_", 10) == 0) {
        return 0x141759250ULL;
    }
    if (strcmp(slot_name, "pregame_intro_1") == 0 || strcmp(slot_name, "pregame_intro_2") == 0) {
        return 0x14175a500ULL;
    }
    if (strcmp(slot_name, "jumpball_stand") == 0)   return 0x14175a190ULL;
    if (strncmp(slot_name, "flashy_pass_", 12) == 0) return 0x14175a048ULL;
    if (strncmp(slot_name, "postgame_celeb_", 15) == 0) return 0x1417593d0ULL;
    if (strncmp(slot_name, "park_idle_", 10) == 0)  return 0x141759f00ULL;
    if (strcmp(slot_name, "park_walk") == 0)        return 0x141759ca0ULL;
    if (strcmp(slot_name, "park_jog") == 0)         return 0x141759e40ULL;
    if (strcmp(slot_name, "park_flop") == 0)        return 0x141759980ULL;
    if (strcmp(slot_name, "jumpshot_landing") == 0) return 0x141758970ULL;
    return 0ULL;
}

static uint32_t get_anim_option_hash(const char *slot_name, int value,
                                     const void *bank, bool is_ft,
                                     GetAnimEntryFn get_anim_entry,
                                     GetFreeThrowHashFn get_ft_hash) {
    if (bank != NULL) {
        const void *entry = get_anim_entry(bank, value);
        if (entry != NULL && game_api_is_readable(entry, 8)) {
            return *(const uint32_t *)((const uint8_t *)entry + 4);
        }
        return 0u;
    }
    if (is_ft) {
        return get_ft_hash(value);
    }
    uint64_t tbl_va = get_anim_loc_table_va(slot_name);
    if (tbl_va != 0ULL) {
        const uint32_t *tbl = (const uint32_t *)game_va(tbl_va);
        if (game_api_is_readable(&tbl[value], sizeof(uint32_t))) {
            return tbl[value];
        }
        return 0u;
    }
    if (strcmp(slot_name, "best_hand") == 0) {
        return (value == 0) ? 0x28035539u : (value == 1 ? 0x614D882Du : 0u);
    }
    if (strcmp(slot_name, "best_dunk_hand") == 0 ||
        resolve_blacktop_bitmask_slot(slot_name, NULL, NULL)) {
        return (value == 0) ? 0x5AD2306Au : (value == 1 ? 0x47658AC1u : 0u);
    }
    return 0u;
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
        const void *bank = (bank_id >= 0) ? get_anim_bank(bank_id) : NULL;
        if (bank != NULL && !game_api_is_readable(bank, 0x38)) {
            bank = NULL;
        }
        if (bank_id < 0 || bank != NULL) {
            bool wrote_header = false;
            bool first_opt = true;
            for (int v = 0; ok && v <= def->max_val; v++) {
                uint32_t hash = get_anim_option_hash(def->name, v, bank, is_ft,
                                                     get_anim_entry, get_ft_hash);
                const uint16_t *wstr = (hash != 0u) ? get_loc_wstring(loc_table, hash) : NULL;
                char esc_label[512];
                bool has_label = (wstr != NULL &&
                                  wstr_to_json_escaped_utf8(wstr, esc_label, sizeof(esc_label)));
                if (!has_label && is_dunk_package_slot(def) && v == 92) {
                    snprintf(esc_label, sizeof(esc_label), "None");
                    has_label = true;
                }
                if (has_label) {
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
