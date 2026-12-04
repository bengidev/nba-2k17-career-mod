#include "mod_accessories_shoes.h"
#include "game_api.h"
#include "mem_patch.h"
#include "mod_animations.h"
#include "mod_ipc.h"
#include "mod_tattoos.h"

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
#define VA_NAVMENU_OFFLINE_GATE        0x1407a9528ULL
static const uint8_t kNavMenuOfflineGateOrig[5]    = { 0xe8, 0xe3, 0xce, 0x20, 0x00 };
static const uint8_t kNavMenuOfflineGatePatched[5] = { 0xe9, 0x2f, 0x03, 0x00, 0x00 };

#define VA_CREATE_MODE_MASK_138        0x14070567dULL
#define VA_CREATE_MODE_CLEAR_ACC       0x140705ac8ULL
#define VA_CREATE_MODE_CLEAR_ACC_M6    0x140705afbULL
#define VA_CREATE_MODE_CLEAR_ACC_M45   0x140705b2eULL
#define VA_RUNTIME_ACC_SYNC_MYCOURT_JE 0x140b164baULL
#define VA_SPAWN_ACC_SKIP_JE             0x140a49850ULL
#define VA_SYNC_ALL_COURT_ACC_MYCOURT_JE 0x140b163a6ULL
#define VA_HIDE_ACC_NO_UNIFORM_JNE       0x140a9f6e5ULL
/*
 * UpdateSkinDepthBias (0x140ab5c20) applies D24-tuned D3D11_RASTERIZER_DESC.DepthBias
 * (200..750) to arms_shader (0x1c3efbe4) and legs_shader (0x87f6a6ec) whenever
 * [character + 0xaac] != 0 (arm/leg/undershirt accessories equipped). On macOS
 * CrossOver (D32_FLOAT depth buffer), that bias pushes arms/legs behind the jersey
 * and shorts; NOPping jne 0x140ab5c61 (75 09 -> 90 90) keeps DepthBias at 0.0f.
 */
#define VA_SKIN_DEPTH_BIAS_JNE           0x140ab5c56ULL
/*
 * SaveAndUploadUserTexture (0x1407981f0) already saves the baked texture locally
 * (0x14058eb00) and applies it to the live player (0x140a48030) before calling
 * UploadSmallUserGeneratedTexture (0x140798490) at 0x140798301, which shows
 * "Uploading / (B) to Cancel" (0x81843573) offline. Always return 1 (success)
 * here so Edit MyPLAYER / Preferences saves never open the online upload modal.
 */
#define VA_MYPLAYER_SAVE_TEX_UPLOAD_CALL 0x140798301ULL
#define VA_ENTER_MYCOURT_CALL_5818B0   0x140bc625aULL
#define VA_CREATE_MODE_PLAYER          0x1407054b0ULL
#define VA_APPLY_MODE_CLOTHES_SHOES    0x140712080ULL
#define VA_GET_ACCESSORY_COLOR         0x140a29290ULL
#define VA_LOAD_NBA_HEADBAND           0x140a2df00ULL
#define VA_UPDATE_HEADBAND             0x140aae8c0ULL
#define VA_GET_TEAM_UNIFORM_DESC       0x1409f2bc0ULL
#define VA_APPEARANCE_CTX_GET_UNIFORM  0x140a6fc00ULL
#define VA_UPDATE_PLAYER_GEOM          0x1405818b0ULL
#define VA_COPY_ACC_SLOTS              0x1405732e0ULL
#define VA_FLUSH_RENDER_UPDATES        0x140bd2440ULL

static const uint8_t kCreateModeMaskOrig[3]           = { 0x83, 0xe0, 0x0e };
static const uint8_t kCreateModeMaskPatched[3]        = { 0x90, 0x90, 0x90 };
static const uint8_t kCreateModeClearAccOrig[5]       = { 0xe8, 0x73, 0xd6, 0xe6, 0xff };
static const uint8_t kCreateModeClearAccPatched[5]    = { 0x90, 0x90, 0x90, 0x90, 0x90 };
static const uint8_t kCreateModeClearAccM6Orig[5]     = { 0xe8, 0x40, 0xd6, 0xe6, 0xff };
static const uint8_t kCreateModeClearAccM6Patched[5]  = { 0x90, 0x90, 0x90, 0x90, 0x90 };
static const uint8_t kCreateModeClearAccM45Orig[5]    = { 0xe8, 0x0d, 0xd6, 0xe6, 0xff };
static const uint8_t kCreateModeClearAccM45Patched[5] = { 0x90, 0x90, 0x90, 0x90, 0x90 };
static const uint8_t kRuntimeAccSyncMyCourtOrig[6]    = { 0x0f, 0x84, 0x9a, 0x00, 0x00, 0x00 };
static const uint8_t kRuntimeAccSyncMyCourtPatched[6] = { 0x90, 0x90, 0x90, 0x90, 0x90, 0x90 };
static const uint8_t kSpawnAccSkipOrig[2]               = { 0x75, 0x10 };
static const uint8_t kSpawnAccSkipPatched[2]            = { 0x90, 0x90 };
static const uint8_t kSyncAllCourtAccMyCourtOrig[6]     = { 0x0f, 0x84, 0x88, 0x00, 0x00, 0x00 };
static const uint8_t kSyncAllCourtAccMyCourtPatched[6]  = { 0x90, 0x90, 0x90, 0x90, 0x90, 0x90 };
static const uint8_t kHideAccNoUniformOrig[2]         = { 0x75, 0x78 };
static const uint8_t kHideAccNoUniformPatched[2]      = { 0xeb, 0x78 };
static const uint8_t kSkinDepthBiasOrig[2]            = { 0x75, 0x09 };
static const uint8_t kSkinDepthBiasPatched[2]         = { 0x90, 0x90 };
static const uint8_t kMyPlayerSaveTexUploadOrig[5]    = { 0xe8, 0x8a, 0x01, 0x00, 0x00 };
static const uint8_t kMyPlayerSaveTexUploadPatched[5] = { 0xb8, 0x01, 0x00, 0x00, 0x00 };
static const uint8_t kEnterMyCourtCallOrig[5]         = { 0xe8, 0x51, 0xb6, 0x9b, 0xff };
static const uint8_t kCreateModePlayerPrologue[7]     = { 0x48, 0x89, 0x4c, 0x24, 0x08, 0x53, 0x57 };
static const uint8_t kApplyModeClothesPrologue[8]     = { 0x40, 0x53, 0x41, 0x57, 0x48, 0x83, 0xec, 0x38 };
static const uint8_t kGetAccessoryColorPrologue[5]    = { 0x48, 0x89, 0x5c, 0x24, 0x08 };
static const uint8_t kLoadNbaHeadbandPrologue[9]      = { 0x40, 0x53, 0x57, 0x41, 0x56, 0x48, 0x83, 0xec, 0x30 };
static const uint8_t kUpdateHeadbandPrologue[10]      = { 0x48, 0x89, 0x5c, 0x24, 0x20, 0x56, 0x48, 0x83, 0xec, 0x30 };

typedef void *(*CreateModePlayerFn)(void *src_player, int mode, void *arg3);
typedef void (*ApplyModeClothesShoesFn)(void *src_player, void *dst_player, int mode);
typedef uint32_t (*GetAccessoryColorFn)(void *loader, int color_idx);
typedef void (*LoadNBAHeadbandFn)(void *loader);
typedef void (*UpdateHeadbandFn)(void *loader, void *model, void *arg3);
typedef void *(*GetTeamUniformDescFn)(int is_away, const void *team_ptr);
typedef void *(*AppearanceCtxGetPlayerFn)(void *ctx);

static bool g_acc_unlocked = false;
static bool g_shoe_unlocked = false;
static bool g_mycourt_hook_installed = false;
static CreateModePlayerFn g_orig_create_mode_player = NULL;
static ApplyModeClothesShoesFn g_orig_apply_mode_clothes_shoes = NULL;
static GetAccessoryColorFn g_orig_get_accessory_color = NULL;
static LoadNBAHeadbandFn g_orig_load_nba_headband = NULL;
static UpdateHeadbandFn g_orig_update_headband = NULL;
static void *volatile g_last_created_mode_player = NULL;
static void *volatile g_last_mode_dst_player = NULL;

typedef struct {
    uint64_t va;
    const uint8_t *orig;
    const uint8_t *patched;
    size_t len;
    const char *label;
} AccMyCourtPatchSpec;

static bool sync_acc_mycourt_patches(void) {
    static const AccMyCourtPatchSpec kPatches[] = {
        { VA_CREATE_MODE_MASK_138,        kCreateModeMaskOrig,        kCreateModeMaskPatched,        sizeof(kCreateModeMaskOrig),        "CreateModeMask138" },
        { VA_CREATE_MODE_CLEAR_ACC,       kCreateModeClearAccOrig,    kCreateModeClearAccPatched,    sizeof(kCreateModeClearAccOrig),    "CreateModeClearAcc" },
        { VA_CREATE_MODE_CLEAR_ACC_M6,    kCreateModeClearAccM6Orig,  kCreateModeClearAccM6Patched,  sizeof(kCreateModeClearAccM6Orig),  "CreateModeClearAccM6" },
        { VA_CREATE_MODE_CLEAR_ACC_M45,   kCreateModeClearAccM45Orig, kCreateModeClearAccM45Patched, sizeof(kCreateModeClearAccM45Orig), "CreateModeClearAccM45" },
        { VA_RUNTIME_ACC_SYNC_MYCOURT_JE, kRuntimeAccSyncMyCourtOrig, kRuntimeAccSyncMyCourtPatched, sizeof(kRuntimeAccSyncMyCourtOrig), "RuntimeAccSyncMyCourt" },
        { VA_SPAWN_ACC_SKIP_JE,             kSpawnAccSkipOrig,          kSpawnAccSkipPatched,          sizeof(kSpawnAccSkipOrig),          "SpawnAccSkip" },
        { VA_SYNC_ALL_COURT_ACC_MYCOURT_JE, kSyncAllCourtAccMyCourtOrig,kSyncAllCourtAccMyCourtPatched,sizeof(kSyncAllCourtAccMyCourtOrig),"SyncAllCourtAccMyCourt" },
        { VA_HIDE_ACC_NO_UNIFORM_JNE,       kHideAccNoUniformOrig,      kHideAccNoUniformPatched,      sizeof(kHideAccNoUniformOrig),      "HideAccNoUniform" },
        { VA_SKIN_DEPTH_BIAS_JNE,           kSkinDepthBiasOrig,         kSkinDepthBiasPatched,         sizeof(kSkinDepthBiasOrig),         "SkinDepthBias" },
    };
    const size_t count = sizeof(kPatches) / sizeof(kPatches[0]);

    if (g_acc_unlocked) {
        for (size_t i = 0; i < count; i++) {
            if (mem_patch_apply(game_va(kPatches[i].va), kPatches[i].orig,
                                kPatches[i].patched, kPatches[i].len,
                                kPatches[i].label) != 0) {
                return false;
            }
        }
        return true;
    }

    bool ok = true;
    for (size_t i = 0; i < count; i++) {
        if (mem_patch_revert(game_va(kPatches[i].va), kPatches[i].orig,
                             kPatches[i].patched, kPatches[i].len,
                             kPatches[i].label) != 0) {
            ok = false;
        }
    }
    return ok;
}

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
    (void)sync_acc_mycourt_patches();
}

void acc_shoes_apply_offline_save_patch(void) {
    (void)mem_patch_apply(game_va(VA_MYPLAYER_SAVE_TEX_UPLOAD_CALL),
                          kMyPlayerSaveTexUploadOrig,
                          kMyPlayerSaveTexUploadPatched,
                          sizeof(kMyPlayerSaveTexUploadOrig),
                          "MyPlayerSaveTexUpload");
}

bool acc_set_unlock(bool enable) {
    bool prev = g_acc_unlocked;
    g_acc_unlocked = enable;
    if (!sync_validate_clothes_patch() || !sync_acc_mycourt_patches()) {
        g_acc_unlocked = prev;
        (void)sync_validate_clothes_patch();
        (void)sync_acc_mycourt_patches();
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

void acc_shoes_sync_userdata_to_player(void *dst_player);
static void sync_acc_shoes_to_player(void *src_player, void *dst_player,
                                     bool sync_acc, bool sync_shoes);

static bool player_matches_myplayer_name(const void *candidate, const void *ref_mp) {
    if (!candidate || !ref_mp || !game_api_is_readable(candidate, 0x300)) {
        return false;
    }
    if (candidate == ref_mp) {
        return true;
    }
    char c_first[64] = {0};
    char c_last[64] = {0};
    char r_first[64] = {0};
    char r_last[64] = {0};
    game_api_get_player_name(candidate, c_first, sizeof(c_first), c_last, sizeof(c_last));
    game_api_get_player_name(ref_mp, r_first, sizeof(r_first), r_last, sizeof(r_last));
    if (r_first[0] == '\0' && r_last[0] == '\0') {
        return false;
    }
    return strcmp(c_first, r_first) == 0 && strcmp(c_last, r_last) == 0;
}

static size_t collect_aux_myplayer_targets(const void *ref_mp, void *out_targets[6]) {
    out_targets[0] = game_api_get_mode_active_player();
    out_targets[1] = game_api_get_ui_edit_player();
    out_targets[2] = game_api_get_court_template_player();

    void *sc0 = game_api_get_static_court_player(0);
    out_targets[3] = player_matches_myplayer_name(sc0, ref_mp) ? sc0 : NULL;

    void *sc1 = game_api_get_static_court_player(1);
    out_targets[4] = player_matches_myplayer_name(sc1, ref_mp) ? sc1 : NULL;

    void *last_dst = g_last_mode_dst_player;
    out_targets[5] = player_matches_myplayer_name(last_dst, ref_mp) ? last_dst : NULL;
    return 6;
}

static void sync_gear_to_other_targets(void *src_player, void *mp, void *ud_mp,
                                       bool sync_acc, bool sync_shoes) {
    if (!src_player) {
        return;
    }
    void *others[6] = {0};
    size_t n = collect_aux_myplayer_targets(src_player, others);
    for (size_t i = 0; i < n; i++) {
        void *t = others[i];
        if (!t || t == src_player || t == mp || t == ud_mp) {
            continue;
        }
        bool dup = false;
        for (size_t j = 0; j < i; j++) {
            if (others[j] == t) {
                dup = true;
                break;
            }
        }
        if (!dup) {
            sync_acc_shoes_to_player(src_player, t, sync_acc, sync_shoes);
        }
    }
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
        sync_gear_to_other_targets(ud_ok ? ud_mp : mp, mp_ok ? mp : NULL, ud_ok ? ud_mp : NULL,
                                   true, false);
        mod_ipc_request_main_actions(MAIN_ACTION_REFRESH_GEAR);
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
        void *ref_mp = ud_ok ? ud_mp : mp;
        void *others[6] = {0};
        size_t n = collect_aux_myplayer_targets(ref_mp, others);
        for (size_t i = 0; i < n; i++) {
            void *t = others[i];
            if (!t || t == mp || t == ud_mp || !game_api_is_readable(t, 0x300)) {
                continue;
            }
            bool dup = false;
            for (size_t j = 0; j < i; j++) {
                if (others[j] == t) {
                    dup = true;
                    break;
                }
            }
            if (!dup) {
                fn(t, value);
            }
        }
        mod_ipc_request_main_actions(MAIN_ACTION_REFRESH_GEAR);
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
    sync_gear_to_other_targets(ud_ok ? ud_mp : mp, mp_ok ? mp : NULL, ud_ok ? ud_mp : NULL,
                               true, false);
    mod_ipc_request_main_actions(MAIN_ACTION_REFRESH_GEAR);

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

    sync_gear_to_other_targets(ud_ok ? ud_mp : mp, mp_ok ? mp : NULL, ud_ok ? ud_mp : NULL,
                               false, true);
    mod_ipc_request_main_actions(MAIN_ACTION_REFRESH_GEAR);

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
    sync_gear_to_other_targets(ud_ok ? ud_mp : mp, mp_ok ? mp : NULL, ud_ok ? ud_mp : NULL,
                               false, true);
    mod_ipc_request_main_actions(MAIN_ACTION_REFRESH_GEAR);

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

static void sync_acc_shoes_to_player(void *ud_player, void *dst_player,
                                     bool sync_acc, bool sync_shoes) {
    if (!ud_player || !dst_player || ud_player == dst_player) {
        return;
    }
    if (!game_api_is_readable(ud_player, 0x300) ||
        !game_api_is_readable(dst_player, 0x300)) {
        return;
    }

    if (sync_acc) {
        typedef void (*CopyAccSlotsFn)(const void *src_player, void *dst_player);
        CopyAccSlotsFn copy_acc = (CopyAccSlotsFn)(void *)game_va(VA_COPY_ACC_SLOTS);
        copy_acc(ud_player, dst_player);

        /* RuntimeAccSync (0x140b16480) also syncs top bits of +0x1f4 / +0x2f4. */
        uint32_t src_1f4 = *(const uint32_t *)((const uint8_t *)ud_player + 0x1f4);
        uint32_t *dst_1f4 = (uint32_t *)((uint8_t *)dst_player + 0x1f4);
        *dst_1f4 = (*dst_1f4 & 0x7fffffffu) | (src_1f4 & 0x80000000u);

        uint32_t src_2f4 = *(const uint32_t *)((const uint8_t *)ud_player + 0x2f4);
        uint32_t *dst_2f4 = (uint32_t *)((uint8_t *)dst_player + 0x2f4);
        *dst_2f4 = (*dst_2f4 & 0x7fffffffu) | (src_2f4 & 0x80000000u);

        /* Preserve headband, sleeve, sock & gear bitfields in +0x138..+0x148. */
        for (size_t off = 0x138; off <= 0x148; off += sizeof(uint32_t)) {
            *(uint32_t *)((uint8_t *)dst_player + off) =
                *(const uint32_t *)((const uint8_t *)ud_player + off);
        }

        /*
         * When no street outfit (+0xb8) is equipped (offline MyCOURT/MyCAREER),
         * clear bits 28..30 (0x70000000) of +0x2e8 so .appearance (0x140733013)
         * and CourtPlayerLoader (0x140b16a48) select outfit_mode 0 (NBA Uniform +
         * NBA Accessories + Team Colors) instead of empty offline street clothes.
         */
        const void *street_outfit = *(const void *const *)((const uint8_t *)dst_player + 0xb8);
        if (street_outfit == NULL) {
            *(uint32_t *)((uint8_t *)dst_player + 0x2e8) &= 0x8fffffffu;
        }
    }

    if (sync_shoes) {
        *(uint32_t *)((uint8_t *)dst_player + 0x124) =
            *(const uint32_t *)((const uint8_t *)ud_player + 0x124);
        *(uint32_t *)((uint8_t *)dst_player + 0x128) =
            *(const uint32_t *)((const uint8_t *)ud_player + 0x128);
        *(uint32_t *)((uint8_t *)dst_player + 0x12c) =
            *(const uint32_t *)((const uint8_t *)ud_player + 0x12c);
    }
}

void acc_shoes_sync_userdata_to_player(void *dst_player) {
    if (!dst_player) {
        return;
    }
    void *ud_player = game_api_get_myplayer_userdata();
    game_api_ensure_userdata_ext_ptrs(ud_player);
    if (!ud_player || ud_player == dst_player) {
        return;
    }
    sync_acc_shoes_to_player(ud_player, dst_player, true, true);
}

void acc_shoes_refresh_on_main_thread(void) {
    if (!game_api_is_main_thread()) {
        return;
    }
    void *ud_player = game_api_get_myplayer_userdata();
    game_api_ensure_userdata_ext_ptrs(ud_player);
    if (!ud_player) {
        return;
    }
    void *mp_roster = game_api_get_myplayer();
    if (mp_roster && mp_roster != ud_player) {
        sync_acc_shoes_to_player(ud_player, mp_roster, true, true);
    }
    sync_gear_to_other_targets(ud_player, mp_roster, ud_player, true, true);

    typedef void (*FlushRenderUpdatesFn)(void);
    FlushRenderUpdatesFn flush_updates =
        (FlushRenderUpdatesFn)(void *)game_va(VA_FLUSH_RENDER_UPDATES);
    flush_updates();
}

static bool is_myplayer_source(const void *src_player, const void *ud_player, const void *mp_roster) {
    if (!src_player) {
        return false;
    }
    if (src_player == ud_player || src_player == mp_roster ||
        src_player == g_last_created_mode_player) {
        return true;
    }
    const void *ref = ud_player ? ud_player : mp_roster;
    return player_matches_myplayer_name(src_player, ref);
}

static void *hook_create_mode_player(void *src_player, int mode, void *arg3) {
    tattoo_ensure_live_render_targets();

    void *dst = g_orig_create_mode_player ? g_orig_create_mode_player(src_player, mode, arg3) : NULL;
    if (!dst) {
        return NULL;
    }

    void *ud_player = game_api_get_myplayer_userdata();
    void *mp_roster = game_api_get_myplayer();
    game_api_ensure_userdata_ext_ptrs(ud_player);

    if (is_myplayer_source(src_player, ud_player, mp_roster)) {
        g_last_created_mode_player = dst;
        void *canonical = ud_player ? ud_player : src_player;
        if (g_acc_unlocked || g_shoe_unlocked) {
            sync_acc_shoes_to_player(canonical, dst, g_acc_unlocked, g_shoe_unlocked);
        }
        anim_sync_userdata_to_player(dst);
    }
    return dst;
}

static void hook_apply_mode_clothes_shoes(void *src_player, void *dst_player, int mode) {
    tattoo_ensure_live_render_targets();

    if (g_orig_apply_mode_clothes_shoes) {
        g_orig_apply_mode_clothes_shoes(src_player, dst_player, mode);
    }
    if (!dst_player) {
        return;
    }

    void *ud_player = game_api_get_myplayer_userdata();
    void *mp_roster = game_api_get_myplayer();
    game_api_ensure_userdata_ext_ptrs(ud_player);

    if (is_myplayer_source(src_player, ud_player, mp_roster)) {
        g_last_mode_dst_player = dst_player;
        void *canonical = ud_player ? ud_player : src_player;
        if (g_acc_unlocked || g_shoe_unlocked) {
            sync_acc_shoes_to_player(canonical, dst_player, g_acc_unlocked, g_shoe_unlocked);
            void *sc0 = game_api_get_static_court_player(0);
            if (sc0 && sc0 != dst_player && player_matches_myplayer_name(sc0, canonical)) {
                sync_acc_shoes_to_player(canonical, sc0, g_acc_unlocked, g_shoe_unlocked);
            }
            void *sc1 = game_api_get_static_court_player(1);
            if (sc1 && sc1 != dst_player && player_matches_myplayer_name(sc1, canonical)) {
                sync_acc_shoes_to_player(canonical, sc1, g_acc_unlocked, g_shoe_unlocked);
            }
        }
        anim_sync_userdata_to_player(dst_player);

        static LONG s_sync_log_count = 0;
        LONG n = InterlockedIncrement(&s_sync_log_count);
        if (n <= 12 && game_api_is_readable(dst_player, 0x300)) {
            const uint8_t *dp = (const uint8_t *)dst_player;
            mod_ipc_log("[acc_shoes] ApplyModeClothesAndShoes synced mode=%d dst=0x%llx +138=0x%08x +13c=0x%08x +124=0x%08x +2e8=0x%08x",
                        mode,
                        (unsigned long long)(uintptr_t)dst_player,
                        *(const uint32_t *)(dp + 0x138),
                        *(const uint32_t *)(dp + 0x13c),
                        *(const uint32_t *)(dp + 0x124),
                        *(const uint32_t *)(dp + 0x2e8));
        }
    }
}

static void __cdecl hook_enter_mycourt_appearance(void *player, int flag) {
    tattoo_ensure_live_render_targets();
    void *ud_player = game_api_get_myplayer_userdata();
    game_api_ensure_userdata_ext_ptrs(ud_player);
    if (ud_player) {
        if (g_acc_unlocked || g_shoe_unlocked) {
            sync_acc_shoes_to_player(ud_player, player, g_acc_unlocked, g_shoe_unlocked);
            sync_gear_to_other_targets(ud_player, game_api_get_myplayer(), ud_player,
                                       g_acc_unlocked, g_shoe_unlocked);
        }
    }
    anim_sync_userdata_to_player(player);
    tattoo_sync_on_mycourt_entry();

    typedef void (*UpdatePlayerGeomFn)(void *player, int flag);
    UpdatePlayerGeomFn orig_fn = (UpdatePlayerGeomFn)(void *)game_va(VA_UPDATE_PLAYER_GEOM);
    orig_fn(player, flag);
}

static const void *resolve_team_ptr_from_player(const void *player) {
    if (!player || !game_api_is_readable(player, 0xb0)) {
        return NULL;
    }
    const void *team = *(const void *const *)((const uint8_t *)player + 0x58);
    if (team && game_api_is_readable(team, 0x708)) {
        return team;
    }
    team = *(const void *const *)((const uint8_t *)player + 0xa0);
    if (team && game_api_is_readable(team, 0x708)) {
        return team;
    }
    return NULL;
}

static void *resolve_fallback_team_uniform(const void *player) {
    const void *team = resolve_team_ptr_from_player(player);
    if (!team) {
        void *mp_roster = game_api_get_myplayer();
        if (mp_roster && player_matches_myplayer_name(player, mp_roster)) {
            team = resolve_team_ptr_from_player(mp_roster);
        }
    }
    if (!team) {
        return NULL;
    }
    GetTeamUniformDescFn get_team_uniform =
        (GetTeamUniformDescFn)(void *)game_va(VA_GET_TEAM_UNIFORM_DESC);
    void *ud = get_team_uniform(0, team);
    if (!ud || !game_api_is_readable(ud, 0x90)) {
        return NULL;
    }
    return ud;
}

static bool swap_ctx_uniform_if_null(void *loader, void ***out_ctx_slot) {
    *out_ctx_slot = NULL;
    if (!g_acc_unlocked || !loader ||
        !game_api_is_readable((const uint8_t *)loader + 0xc90, 0x78)) {
        return false;
    }
    uint8_t *ctx = (uint8_t *)loader + 0xc90;
    const uintptr_t *vt = *(const uintptr_t *const *)ctx;
    if (!vt || !game_api_is_readable(vt, 0x100)) {
        return false;
    }
    if (vt[0xa8 / sizeof(uintptr_t)] != game_va(VA_APPEARANCE_CTX_GET_UNIFORM)) {
        return false;
    }
    void **ud_slot = (void **)(ctx + 0x70);
    if (*ud_slot != NULL) {
        return false;
    }
    AppearanceCtxGetPlayerFn get_player =
        (AppearanceCtxGetPlayerFn)(void *)vt[0xf8 / sizeof(uintptr_t)];
    void *player = get_player ? get_player(ctx) : NULL;
    void *fallback_ud = resolve_fallback_team_uniform(player);
    if (!fallback_ud) {
        return false;
    }
    *ud_slot = fallback_ud;
    *out_ctx_slot = ud_slot;

    static LONG s_fallback_logs = 0;
    if (InterlockedIncrement(&s_fallback_logs) <= 6) {
        mod_ipc_log("[acc_shoes] Applied fallback team UniformDesc=0x%llx for accessory/headband color (player=0x%llx)",
                    (unsigned long long)(uintptr_t)fallback_ud,
                    (unsigned long long)(uintptr_t)player);
    }
    return true;
}

static uint32_t hook_get_accessory_color(void *loader, int color_idx) {
    void **ud_slot = NULL;
    bool swapped = swap_ctx_uniform_if_null(loader, &ud_slot);
    uint32_t color = g_orig_get_accessory_color
        ? g_orig_get_accessory_color(loader, color_idx)
        : 0xff000000u;
    if (swapped && ud_slot) {
        *ud_slot = NULL;
    }
    return color;
}

static void hook_load_nba_headband(void *loader) {
    void **ud_slot = NULL;
    bool swapped = swap_ctx_uniform_if_null(loader, &ud_slot);
    if (g_orig_load_nba_headband) {
        g_orig_load_nba_headband(loader);
    }
    if (swapped && ud_slot) {
        *ud_slot = NULL;
    }
}

static void hook_update_headband(void *loader, void *model, void *arg3) {
    void **ud_slot = NULL;
    bool swapped = swap_ctx_uniform_if_null(loader, &ud_slot);
    if (g_orig_update_headband) {
        g_orig_update_headband(loader, model, arg3);
    }
    if (swapped && ud_slot) {
        *ud_slot = NULL;
    }
}

void acc_shoes_install_mycourt_hook(void) {
    if (g_mycourt_hook_installed) {
        return;
    }
    bool ok = true;
    if (mem_patch_func_detour(game_va(VA_CREATE_MODE_PLAYER),
                              kCreateModePlayerPrologue,
                              sizeof(kCreateModePlayerPrologue),
                              (void *)hook_create_mode_player,
                              (void **)&g_orig_create_mode_player,
                              "CreateModePlayer") != 0) {
        ok = false;
    }
    if (mem_patch_func_detour(game_va(VA_APPLY_MODE_CLOTHES_SHOES),
                              kApplyModeClothesPrologue,
                              sizeof(kApplyModeClothesPrologue),
                              (void *)hook_apply_mode_clothes_shoes,
                              (void **)&g_orig_apply_mode_clothes_shoes,
                              "ApplyModeClothesAndShoes") != 0) {
        ok = false;
    }
    if (mem_patch_func_detour(game_va(VA_GET_ACCESSORY_COLOR),
                              kGetAccessoryColorPrologue,
                              sizeof(kGetAccessoryColorPrologue),
                              (void *)hook_get_accessory_color,
                              (void **)&g_orig_get_accessory_color,
                              "GetAccessoryColor") != 0) {
        ok = false;
    }
    if (mem_patch_func_detour(game_va(VA_LOAD_NBA_HEADBAND),
                              kLoadNbaHeadbandPrologue,
                              sizeof(kLoadNbaHeadbandPrologue),
                              (void *)hook_load_nba_headband,
                              (void **)&g_orig_load_nba_headband,
                              "LoadNBAAccessories_Headband") != 0) {
        ok = false;
    }
    if (mem_patch_func_detour(game_va(VA_UPDATE_HEADBAND),
                              kUpdateHeadbandPrologue,
                              sizeof(kUpdateHeadbandPrologue),
                              (void *)hook_update_headband,
                              (void **)&g_orig_update_headband,
                              "UpdateHeadband") != 0) {
        ok = false;
    }
    if (mem_patch_call_detour(game_va(VA_ENTER_MYCOURT_CALL_5818B0),
                              kEnterMyCourtCallOrig,
                              (void *)hook_enter_mycourt_appearance,
                              "EnterMyCourtAppearance") != 0) {
        ok = false;
    }
    if (ok) {
        g_mycourt_hook_installed = true;
    }
}
