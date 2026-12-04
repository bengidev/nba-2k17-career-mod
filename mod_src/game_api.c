#include "game_api.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <windows.h>

#define NBA2K17_PREFERRED_BASE 0x140000000ULL

/* Verified static VAs from NBA2K17.exe (TimeDateStamp 0x58dece37) */
#define VA_CAREER_DATA_PTR      0x149516258ULL
#define VA_MASTER_DB_PTR        0x1495162b8ULL
#define VA_GET_MYCAREER_PLAYER  0x140970950ULL
#define VA_GET_ROSTER_PLAYER    0x1409f38a0ULL
#define VA_GET_USER_DATA        0x1407964d0ULL
#define VA_USER_DATA_BASE       0x146018d40ULL
#define VA_USER_DATA_ACTIVE     0x146177ec8ULL
#define VA_IS_MAIN_THREAD       0x140758af0ULL
#define VA_UI_EDIT_PLAYER_PTR   0x149515ea0ULL
#define VA_MODE_MGR_PTR         0x149516e08ULL
#define VA_COURT_TEMPLATE_PTR   0x149517950ULL
#define VA_STATIC_COURT_P0      0x146a06008ULL
#define VA_STATIC_COURT_P1      0x146a064d0ULL
#define PLAYERDATA_SIZE         0x460u
#define USERDATA_PLAYERDATA_OFF 0x118u

static uint64_t g_image_base = NBA2K17_PREFERRED_BASE;

void game_api_init(void) {
    HMODULE mod = GetModuleHandleA(NULL);
    if (mod != NULL) {
        g_image_base = (uint64_t)(uintptr_t)mod;
    }
}

uintptr_t game_va(uint64_t va) {
    return (uintptr_t)(g_image_base + (va - NBA2K17_PREFERRED_BASE));
}

bool game_api_is_readable(const void *ptr, size_t size) {
    if (ptr == NULL || size == 0) {
        return false;
    }
    MEMORY_BASIC_INFORMATION mbi;
    if (VirtualQuery(ptr, &mbi, sizeof(mbi)) != sizeof(mbi)) {
        return false;
    }
    if (mbi.State != MEM_COMMIT) {
        return false;
    }
    if (mbi.Protect & (PAGE_NOACCESS | PAGE_GUARD)) {
        return false;
    }
    const DWORD readable_mask =
        PAGE_READONLY | PAGE_READWRITE | PAGE_WRITECOPY |
        PAGE_EXECUTE_READ | PAGE_EXECUTE_READWRITE | PAGE_EXECUTE_WRITECOPY;
    if ((mbi.Protect & readable_mask) == 0) {
        return false;
    }
    uintptr_t start = (uintptr_t)ptr;
    uintptr_t end = start + size;
    if (end < start) {
        return false;
    }
    uintptr_t region_end = (uintptr_t)mbi.BaseAddress + mbi.RegionSize;
    return end <= region_end;
}

static const void *get_master_db_safe(void) {
    const void *slot = (const void *)game_va(VA_MASTER_DB_PTR);
    if (!game_api_is_readable(slot, sizeof(void *))) {
        return NULL;
    }
    const void *db = *(const void *const *)slot;
    if (!game_api_is_readable(db, 0x20)) {
        return NULL;
    }
    return db;
}

int game_api_get_player_count(void) {
    const void *db = get_master_db_safe();
    if (db == NULL) {
        return 0;
    }
    int32_t count = *(const int32_t *)((const uint8_t *)db + 0x10);
    const void *arr = *(const void *const *)((const uint8_t *)db + 0x18);
    if (count <= 0 || count > 16384 || arr == NULL) {
        return 0;
    }
    return (int)count;
}

void *game_api_get_player(int idx) {
    int count = game_api_get_player_count();
    if (idx < 0 || idx >= count) {
        return NULL;
    }
    typedef void *(*get_roster_player_fn)(int);
    get_roster_player_fn fn = (get_roster_player_fn)game_va(VA_GET_ROSTER_PLAYER);
    void *player = fn(idx);
    if (!game_api_is_readable(player, PLAYERDATA_SIZE)) {
        return NULL;
    }
    return player;
}

void *game_api_get_myplayer(void) {
    const void *career_slot = (const void *)game_va(VA_CAREER_DATA_PTR);
    if (!game_api_is_readable(career_slot, sizeof(void *))) {
        return NULL;
    }
    const void *career = *(const void *const *)career_slot;
    if (!game_api_is_readable(career, sizeof(uint16_t))) {
        return NULL;
    }
    uint16_t idx = *(const uint16_t *)career;
    if (idx == 0xFFFFu || (int)idx >= game_api_get_player_count()) {
        return NULL;
    }
    typedef void *(*get_mycareer_player_fn)(void);
    get_mycareer_player_fn fn = (get_mycareer_player_fn)game_va(VA_GET_MYCAREER_PLAYER);
    void *player = fn();
    if (!game_api_is_readable(player, PLAYERDATA_SIZE)) {
        return NULL;
    }
    return player;
}

void *game_api_get_career_data(void) {
    const void *career_slot = (const void *)game_va(VA_CAREER_DATA_PTR);
    if (!game_api_is_readable(career_slot, sizeof(void *))) {
        return NULL;
    }
    void *career = *(void *const *)career_slot;
    if (!game_api_is_readable(career, 0x20)) {
        return NULL;
    }
    return career;
}

void *game_api_get_user_data(void) {
    const void *active_ptr = (const void *)game_va(VA_USER_DATA_ACTIVE);
    if (!game_api_is_readable(active_ptr, sizeof(int32_t))) {
        return NULL;
    }
    if (*(const int32_t *)active_ptr == -1) {
        return NULL;
    }
    void *data = (void *)game_va(VA_USER_DATA_BASE);
    return game_api_is_readable(data, sizeof(void *)) ? data : NULL;
}

void *game_api_get_myplayer_userdata(void) {
    void *ud = game_api_get_user_data();
    if (ud == NULL) {
        return NULL;
    }
    void *p = (uint8_t *)ud + USERDATA_PLAYERDATA_OFF;
    return game_api_is_readable(p, PLAYERDATA_SIZE) ? p : NULL;
}

bool game_api_is_main_thread(void) {
    typedef int (*is_main_thread_fn)(void);
    is_main_thread_fn fn = (is_main_thread_fn)game_va(VA_IS_MAIN_THREAD);
    return fn != NULL && fn() != 0;
}

void *game_api_get_ui_edit_player(void) {
    const void *slot = (const void *)game_va(VA_UI_EDIT_PLAYER_PTR);
    if (!game_api_is_readable(slot, sizeof(void *))) {
        return NULL;
    }
    void *p = *(void *const *)slot;
    return game_api_is_readable(p, PLAYERDATA_SIZE) ? p : NULL;
}

void *game_api_get_mode_active_player(void) {
    const void *mgr_slot = (const void *)game_va(VA_MODE_MGR_PTR);
    if (!game_api_is_readable(mgr_slot, sizeof(void *))) {
        return NULL;
    }
    void *mgr = *(void *const *)mgr_slot;
    if (!game_api_is_readable(mgr, sizeof(void *))) {
        return NULL;
    }
    const void *vt = *(const void *const *)mgr;
    if (!game_api_is_readable((const uint8_t *)vt + 0x530, sizeof(void *))) {
        return NULL;
    }
    typedef void *(*get_active_player_fn)(void *self);
    get_active_player_fn fn = *(const get_active_player_fn *)((const uint8_t *)vt + 0x530);
    if (fn == NULL) {
        return NULL;
    }
    void *p = fn(mgr);
    return game_api_is_readable(p, PLAYERDATA_SIZE) ? p : NULL;
}

void *game_api_get_court_template_player(void) {
    const void *slot = (const void *)game_va(VA_COURT_TEMPLATE_PTR);
    if (!game_api_is_readable(slot, sizeof(void *))) {
        return NULL;
    }
    void *p = *(void *const *)slot;
    return game_api_is_readable(p, PLAYERDATA_SIZE) ? p : NULL;
}

void *game_api_get_static_court_player(int slot) {
    uint64_t va = (slot == 0) ? VA_STATIC_COURT_P0 : (slot == 1 ? VA_STATIC_COURT_P1 : 0ULL);
    if (va == 0ULL) {
        return NULL;
    }
    void *p = (void *)game_va(va);
    return game_api_is_readable(p, PLAYERDATA_SIZE) ? p : NULL;
}

void game_api_ensure_userdata_ext_ptrs(void *ud_player) {
    void *expected = game_api_get_myplayer_userdata();
    if (ud_player == NULL || ud_player != expected) {
        return;
    }
    uint8_t *base = (uint8_t *)ud_player;
    if (!game_api_is_readable(base, 0x900)) {
        return;
    }
    void **p80 = (void **)(base + 0x80);
    void **p88 = (void **)(base + 0x88);
    void **p90 = (void **)(base + 0x90);
    void **pc8 = (void **)(base + 0xc8);
    if (*p80 == NULL) {
        *p80 = base + 0x460;
    }
    if (*p88 == NULL) {
        *p88 = base + 0x628;
    }
    if (*p90 == NULL) {
        *p90 = base + 0x864;
    }
    if (*pc8 == NULL) {
        *pc8 = base + 0x6ac;
    }
}

/* PLAYERDATA name offsets verified at 0x140c72769..0x140c72895 in NBA2K17.exe.bak:
 * 0x00: LastName  (UTF-16LE uint16_t[18], 36 bytes = 0x24, NUL-terminated)
 * 0x24: FirstName (UTF-16LE uint16_t[18], 36 bytes = 0x24, NUL-terminated)
 */
#define PLAYERDATA_LAST_NAME_OFF   0x00
#define PLAYERDATA_FIRST_NAME_OFF  0x24
#define PLAYERDATA_NAME_MAX_WCHARS 18
#define PLAYERDATA_NAME_BYTES      36

static void read_player_name(const void *player, size_t offset, char *out, size_t out_cap) {
    if (out == NULL || out_cap == 0) {
        return;
    }
    out[0] = '\0';
    if (player == NULL) {
        return;
    }
    const uint8_t *raw = (const uint8_t *)player + offset;
    if (!game_api_is_readable(raw, PLAYERDATA_NAME_BYTES)) {
        return;
    }
    size_t j = 0;
    if (raw[0] != 0 && raw[1] == 0) {
        /* UTF-16LE */
        const uint16_t *w = (const uint16_t *)raw;
        for (size_t i = 0; i < PLAYERDATA_NAME_MAX_WCHARS && w[i] != 0 && j + 1 < out_cap; ++i) {
            uint16_t ch = w[i];
            out[j++] = (ch >= 0x20 && ch < 0x7f) ? (char)ch : '?';
        }
    } else {
        /* ASCII / UTF-8 */
        for (size_t i = 0; i < PLAYERDATA_NAME_BYTES - 1 && raw[i] != 0 && j + 1 < out_cap; ++i) {
            uint8_t ch = raw[i];
            out[j++] = (ch >= 0x20 && ch < 0x7f) ? (char)ch : '?';
        }
    }
    out[j] = '\0';
}

void game_api_get_player_name(const void *player,
                              char *first_out, size_t first_cap,
                              char *last_out, size_t last_cap) {
    read_player_name(player, PLAYERDATA_FIRST_NAME_OFF, first_out, first_cap);
    read_player_name(player, PLAYERDATA_LAST_NAME_OFF, last_out, last_cap);
}

static void json_escape_str(const char *src, char *dst, size_t dst_cap) {
    if (dst == NULL || dst_cap == 0) {
        return;
    }
    size_t j = 0;
    for (size_t i = 0; src && src[i] != '\0' && j + 2 < dst_cap; ++i) {
        unsigned char c = (unsigned char)src[i];
        if (c == '"' || c == '\\') {
            if (j + 2 >= dst_cap) break;
            dst[j++] = '\\';
            dst[j++] = (char)c;
        } else if (c < 0x20) {
            if (j + 2 >= dst_cap) break;
            dst[j++] = ' ';
        } else {
            dst[j++] = (char)c;
        }
    }
    dst[j] = '\0';
}

bool game_api_dump_roster(const char *path, int *out_count) {
    if (out_count != NULL) {
        *out_count = 0;
    }
    if (path == NULL || path[0] == '\0') {
        return false;
    }
    if (game_api_get_myplayer() == NULL) {
        return false;
    }

    int count = game_api_get_player_count();
    if (count <= 0) {
        return false;
    }
    if (count > 4096) {
        count = 4096;
    }

    char tmp_path[520];
    snprintf(tmp_path, sizeof(tmp_path), "%s.tmp", path);

    FILE *fp = fopen(tmp_path, "wb");
    if (!fp) {
        return false;
    }

    fprintf(fp, "{\n  \"ok\": true,\n  \"count\": %d,\n  \"players\": [\n", count);
    int written = 0;
    for (int i = 0; i < count; ++i) {
        void *p = game_api_get_player(i);
        char first_raw[64] = {0};
        char last_raw[64] = {0};
        char first_esc[128] = {0};
        char last_esc[128] = {0};
        read_player_name(p, PLAYERDATA_FIRST_NAME_OFF, first_raw, sizeof(first_raw));
        read_player_name(p, PLAYERDATA_LAST_NAME_OFF, last_raw, sizeof(last_raw));
        if (first_raw[0] == '\0' && last_raw[0] == '\0') {
            continue;
        }
        json_escape_str(first_raw, first_esc, sizeof(first_esc));
        json_escape_str(last_raw, last_esc, sizeof(last_esc));
        if (written > 0) {
            fprintf(fp, ",\n");
        }
        fprintf(fp,
                "    {\"index\": %d, \"first_name\": \"%s\", \"last_name\": \"%s\", \"ptr\": \"0x%llx\"}",
                i, first_esc, last_esc, (unsigned long long)(uintptr_t)p);
        written++;
    }
    fprintf(fp, "\n  ]\n}\n");
    fclose(fp);

    if (!MoveFileExA(tmp_path, path, MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) {
        DeleteFileA(tmp_path);
        return false;
    }
    if (out_count != NULL) {
        *out_count = count;
    }
    return true;
}
