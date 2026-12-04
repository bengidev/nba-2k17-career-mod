#include "mod_ipc.h"
#include "game_api.h"
#include "mod_accessories_shoes.h"
#include "mod_animations.h"
#include "mod_tattoos.h"

#include <ctype.h>
#include <errno.h>
#include <math.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <windows.h>

#define IPC_PATH_MAX 512

static char g_ipc_dir[MAX_PATH] = {0};
static char g_log_path[IPC_PATH_MAX] = {0};
static char g_config_path[IPC_PATH_MAX] = {0};
static char g_command_path[IPC_PATH_MAX] = {0};
static char g_response_path[IPC_PATH_MAX] = {0};
static char g_response_tmp_path[IPC_PATH_MAX] = {0};
static char g_status_path[IPC_PATH_MAX] = {0};
static char g_status_tmp_path[IPC_PATH_MAX] = {0};

static CRITICAL_SECTION g_log_lock;
static LONG g_log_lock_init = 0;

static void ensure_log_lock(void) {
    if (InterlockedCompareExchange(&g_log_lock_init, 1, 0) == 0) {
        InitializeCriticalSection(&g_log_lock);
        InterlockedExchange(&g_log_lock_init, 2);
    } else {
        while (InterlockedCompareExchange(&g_log_lock_init, 2, 2) != 2) {
            Sleep(0);
        }
    }
}

static bool write_file_atomic(const char *tmp_path, const char *final_path, const char *content) {
    FILE *f = fopen(tmp_path, "wb");
    if (!f) {
        return false;
    }
    size_t len = strlen(content);
    size_t written = fwrite(content, 1, len, f);
    if (fclose(f) != 0 || written != len) {
        DeleteFileA(tmp_path);
        return false;
    }
    if (!MoveFileExA(tmp_path, final_path, MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)) {
        DeleteFileA(tmp_path);
        return false;
    }
    return true;
}

static char *read_entire_file(const char *path, size_t *out_len) {
    FILE *f = fopen(path, "rb");
    if (!f) {
        return NULL;
    }
    if (fseek(f, 0, SEEK_END) != 0) {
        fclose(f);
        return NULL;
    }
    long sz = ftell(f);
    if (sz < 0 || sz > 1024 * 1024) {
        fclose(f);
        return NULL;
    }
    rewind(f);
    char *buf = (char *)malloc((size_t)sz + 1);
    if (!buf) {
        fclose(f);
        return NULL;
    }
    size_t n = fread(buf, 1, (size_t)sz, f);
    fclose(f);
    buf[n] = '\0';
    if (out_len) {
        *out_len = n;
    }
    return buf;
}

static const char *find_json_key_value(const char *json, const char *key) {
    size_t key_len = strlen(key);
    int depth = 0;
    const char *p = json;

    while (*p) {
        char c = *p;
        if (c == '{' || c == '[') {
            depth++;
            p++;
        } else if (c == '}' || c == ']') {
            depth--;
            p++;
        } else if (c == '"') {
            const char *str_start = p + 1;
            p++;
            while (*p && *p != '"') {
                if (*p == '\\' && p[1] != '\0') {
                    p += 2;
                } else {
                    p++;
                }
            }
            const char *str_end = p;
            if (*p == '"') {
                p++;
            }
            if ((depth == 1 || depth == 2) && (size_t)(str_end - str_start) == key_len &&
                strncmp(str_start, key, key_len) == 0) {
                const char *q = p;
                while (*q && isspace((unsigned char)*q)) {
                    q++;
                }
                if (*q == ':') {
                    q++;
                    while (*q && isspace((unsigned char)*q)) {
                        q++;
                    }
                    return q;
                }
            }
        } else {
            p++;
        }
    }
    return NULL;
}

static void json_escape_string(const char *src, char *dst, size_t dst_sz) {
    if (dst_sz == 0) {
        return;
    }
    size_t j = 0;
    for (size_t i = 0; src[i] != '\0' && j + 1 < dst_sz; i++) {
        unsigned char ch = (unsigned char)src[i];
        if (ch == '"' || ch == '\\') {
            if (j + 2 >= dst_sz) {
                break;
            }
            dst[j++] = '\\';
            dst[j++] = (char)ch;
        } else if (ch == '\n') {
            if (j + 2 >= dst_sz) {
                break;
            }
            dst[j++] = '\\';
            dst[j++] = 'n';
        } else if (ch == '\r') {
            if (j + 2 >= dst_sz) {
                break;
            }
            dst[j++] = '\\';
            dst[j++] = 'r';
        } else if (ch == '\t') {
            if (j + 2 >= dst_sz) {
                break;
            }
            dst[j++] = '\\';
            dst[j++] = 't';
        } else if (ch >= 0x20) {
            dst[j++] = (char)ch;
        }
    }
    dst[j] = '\0';
}

static bool is_json_delim(char c) {
    return c == '\0' || c == ',' || c == '}' || c == ']' || isspace((unsigned char)c);
}

static bool json_get_bool(const char *json, const char *key, bool *out) {
    const char *v = find_json_key_value(json, key);
    if (!v) {
        return false;
    }
    if (strncmp(v, "true", 4) == 0 && is_json_delim(v[4])) {
        if (out) *out = true;
        return true;
    }
    if (strncmp(v, "false", 5) == 0 && is_json_delim(v[5])) {
        if (out) *out = false;
        return true;
    }
    if (v[0] == '1' && is_json_delim(v[1])) {
        if (out) *out = true;
        return true;
    }
    if (v[0] == '0' && is_json_delim(v[1])) {
        if (out) *out = false;
        return true;
    }
    return false;
}

static bool json_get_string(const char *json, const char *key, char *out, size_t out_sz) {
    const char *v = find_json_key_value(json, key);
    if (!v || *v != '"') {
        return false;
    }
    v++;
    size_t i = 0;
    while (*v && *v != '"' && i + 1 < out_sz) {
        if (*v == '\\' && v[1] != '\0') {
            v++;
        }
        out[i++] = *v++;
    }
    out[i] = '\0';
    return (*v == '"');
}

static bool json_get_int(const char *json, const char *key, int *out_val) {
    const char *v = find_json_key_value(json, key);
    if (!v || (*v != '-' && !isdigit((unsigned char)*v))) {
        return false;
    }
    char *endptr = NULL;
    long val = strtol(v, &endptr, 10);
    if (endptr == v || !is_json_delim(*endptr)) {
        return false;
    }
    *out_val = (int)val;
    return true;
}

static bool json_get_uint32(const char *json, const char *key, uint32_t *out) {
    const char *v = find_json_key_value(json, key);
    if (!v || !isdigit((unsigned char)*v)) {
        return false;
    }
    errno = 0;
    char *endptr = NULL;
    unsigned long long val = strtoull(v, &endptr, 10);
    if (errno == ERANGE || endptr == v || val > 0xffffffffULL || !is_json_delim(*endptr)) {
        return false;
    }
    if (out) {
        *out = (uint32_t)val;
    }
    return true;
}

static bool json_get_float(const char *json, const char *key, float *out_val) {
    const char *v = find_json_key_value(json, key);
    if (!v || (*v != '-' && *v != '+' && *v != '.' && !isdigit((unsigned char)*v))) {
        return false;
    }
    errno = 0;
    char *endptr = NULL;
    float val = strtof(v, &endptr);
    if (endptr == v || !is_json_delim(*endptr) || !isfinite(val)) {
        return false;
    }
    if (errno == ERANGE && (val == HUGE_VALF || val == -HUGE_VALF)) {
        return false;
    }
    if (out_val) {
        *out_val = val;
    }
    return true;
}

void mod_ipc_init(const char *game_dir) {
    ensure_log_lock();
    snprintf(g_ipc_dir, sizeof(g_ipc_dir), "%s\\mod_ipc", game_dir);
    CreateDirectoryA(g_ipc_dir, NULL);

    snprintf(g_log_path, sizeof(g_log_path), "%s\\mod_debug.log", g_ipc_dir);
    snprintf(g_config_path, sizeof(g_config_path), "%s\\config.json", g_ipc_dir);
    snprintf(g_command_path, sizeof(g_command_path), "%s\\command.json", g_ipc_dir);
    snprintf(g_response_path, sizeof(g_response_path), "%s\\response.json", g_ipc_dir);
    snprintf(g_response_tmp_path, sizeof(g_response_tmp_path), "%s\\response.json.tmp", g_ipc_dir);
    snprintf(g_status_path, sizeof(g_status_path), "%s\\status.json", g_ipc_dir);
    snprintf(g_status_tmp_path, sizeof(g_status_tmp_path), "%s\\status.json.tmp", g_ipc_dir);
}

void mod_ipc_log(const char *fmt, ...) {
    if (g_log_path[0] == '\0') {
        return;
    }
    ensure_log_lock();
    EnterCriticalSection(&g_log_lock);

    SYSTEMTIME st;
    GetLocalTime(&st);

    FILE *f = fopen(g_log_path, "ab");
    if (f) {
        fprintf(f, "[%04u-%02u-%02u %02u:%02u:%02u.%03u] ",
                st.wYear, st.wMonth, st.wDay,
                st.wHour, st.wMinute, st.wSecond, st.wMilliseconds);
        va_list ap;
        va_start(ap, fmt);
        vfprintf(f, fmt, ap);
        va_end(ap);
        fprintf(f, "\r\n");
        fclose(f);
    }

    LeaveCriticalSection(&g_log_lock);
}

void mod_ipc_load_or_create_config(ModConfig *out_cfg) {
    out_cfg->bypass_accessory_restrictions = true;
    out_cfg->bypass_shoe_restrictions = true;
    out_cfg->unlock_tattoos_menu = true;
    out_cfg->unlock_career_menus = true;
    out_cfg->unlock_animations = true;
    out_cfg->enable_park_anims_in_nba = false;

    char *data = read_entire_file(g_config_path, NULL);
    if (!data) {
        const char *default_json =
            "{\n"
            "  \"bypass_accessory_restrictions\": true,\n"
            "  \"bypass_shoe_restrictions\": true,\n"
            "  \"unlock_tattoos_menu\": true,\n"
            "  \"unlock_career_menus\": true,\n"
            "  \"unlock_animations\": true,\n"
            "  \"enable_park_anims_in_nba\": false\n"
            "}\n";
        char tmp_cfg[IPC_PATH_MAX + 16];
        int pn = snprintf(tmp_cfg, sizeof(tmp_cfg), "%s.tmp", g_config_path);
        if (pn < 0 || (size_t)pn >= sizeof(tmp_cfg) ||
            !write_file_atomic(tmp_cfg, g_config_path, default_json)) {
            mod_ipc_log("[mod_ipc] Failed to create default config.json");
        } else {
            mod_ipc_log("[mod_ipc] Created default config.json");
        }
        return;
    }

    (void)json_get_bool(data, "bypass_accessory_restrictions",
                        &out_cfg->bypass_accessory_restrictions);
    (void)json_get_bool(data, "bypass_shoe_restrictions",
                        &out_cfg->bypass_shoe_restrictions);
    (void)json_get_bool(data, "unlock_tattoos",
                        &out_cfg->unlock_tattoos_menu);
    (void)json_get_bool(data, "unlock_tattoos_menu",
                        &out_cfg->unlock_tattoos_menu);
    (void)json_get_bool(data, "unlock_career_menus",
                        &out_cfg->unlock_career_menus);
    (void)json_get_bool(data, "unlock_animations",
                        &out_cfg->unlock_animations);
    (void)json_get_bool(data, "enable_park_anims_in_nba",
                        &out_cfg->enable_park_anims_in_nba);
    free(data);
}

void mod_ipc_write_status(bool active, const ModConfig *cfg) {
    bool myplayer_loaded = active && (game_api_get_myplayer() != NULL);
    int player_count = active ? game_api_get_player_count() : 0;
    const char *state = myplayer_loaded ? "career_loaded" : "main_menu";
    char buf[1024];
    snprintf(buf, sizeof(buf),
             "{\n"
             "  \"active\": %s,\n"
             "  \"pid\": %lu,\n"
             "  \"state\": \"%s\",\n"
             "  \"myplayer_loaded\": %s,\n"
             "  \"player_count\": %d,\n"
             "  \"bypass_accessory_restrictions\": %s,\n"
             "  \"bypass_shoe_restrictions\": %s,\n"
             "  \"unlock_tattoos_menu\": %s,\n"
             "  \"unlock_career_menus\": %s,\n"
             "  \"unlock_animations\": %s,\n"
             "  \"enable_park_anims_in_nba\": %s\n"
             "}\n",
             active ? "true" : "false",
             (unsigned long)GetCurrentProcessId(),
             state,
             myplayer_loaded ? "true" : "false",
             player_count,
             cfg->bypass_accessory_restrictions ? "true" : "false",
             cfg->bypass_shoe_restrictions ? "true" : "false",
             cfg->unlock_tattoos_menu ? "true" : "false",
             cfg->unlock_career_menus ? "true" : "false",
             cfg->unlock_animations ? "true" : "false",
             cfg->enable_park_anims_in_nba ? "true" : "false");
    if (!write_file_atomic(g_status_tmp_path, g_status_path, buf)) {
        mod_ipc_log("[mod_ipc] Failed to write status.json");
    }
}

static void wrap_sub_response(char *resp, size_t resp_sz,
                              const char *esc_req_id, const char *esc_cmd,
                              const char *sub_resp) {
    if (sub_resp[0] == '{') {
        snprintf(resp, resp_sz, "{\"req_id\":\"%s\",\"cmd\":\"%s\",%s",
                 esc_req_id, esc_cmd, sub_resp + 1);
    } else {
        snprintf(resp, resp_sz,
                 "{\"req_id\":\"%s\",\"cmd\":\"%s\",\"ok\":false,\"error\":\"internal_error\"}\n",
                 esc_req_id, esc_cmd);
    }
}

static bool write_config_file(const ModConfig *cfg) {
    char cfg_json[1024];
    snprintf(cfg_json, sizeof(cfg_json),
             "{\n"
             "  \"bypass_accessory_restrictions\": %s,\n"
             "  \"bypass_shoe_restrictions\": %s,\n"
             "  \"unlock_tattoos_menu\": %s,\n"
             "  \"unlock_career_menus\": %s,\n"
             "  \"unlock_animations\": %s,\n"
             "  \"enable_park_anims_in_nba\": %s\n"
             "}\n",
             cfg->bypass_accessory_restrictions ? "true" : "false",
             cfg->bypass_shoe_restrictions ? "true" : "false",
             cfg->unlock_tattoos_menu ? "true" : "false",
             cfg->unlock_career_menus ? "true" : "false",
             cfg->unlock_animations ? "true" : "false",
             cfg->enable_park_anims_in_nba ? "true" : "false");
    char tmp_cfg[IPC_PATH_MAX + 16];
    int pn = snprintf(tmp_cfg, sizeof(tmp_cfg), "%s.tmp", g_config_path);
    if (pn < 0 || (size_t)pn >= sizeof(tmp_cfg)) {
        return false;
    }
    return write_file_atomic(tmp_cfg, g_config_path, cfg_json);
}

static volatile LONG g_pending_main_actions = 0;

void mod_ipc_request_main_actions(LONG mask) {
    if (mask != 0) {
        InterlockedOr(&g_pending_main_actions, mask);
    }
}

void mod_ipc_run_pending_main_actions(void) {
    if (!game_api_is_main_thread()) {
        return;
    }
    LONG mask = InterlockedExchange(&g_pending_main_actions, 0);
    if (mask & MAIN_ACTION_REFRESH_GEAR) {
        acc_shoes_refresh_on_main_thread();
    }
    if (mask & MAIN_ACTION_REFRESH_TATTOOS) {
        tattoo_refresh_on_main_thread();
    }
    if (mask & MAIN_ACTION_REFRESH_ANIMS) {
        anim_refresh_on_main_thread();
    }
}

typedef enum {
    UNLOCK_TARGET_ACC = 0,
    UNLOCK_TARGET_SHOE,
    UNLOCK_TARGET_TATTOOS,
    UNLOCK_TARGET_CAREER_MENUS,
    UNLOCK_TARGET_ANIMATIONS,
    UNLOCK_TARGET_PARK_ANIMS_IN_NBA,
} UnlockTarget;

static void handle_unlock_toggle(char *resp, size_t resp_sz,
                                 const char *esc_req_id, const char *esc_cmd,
                                 bool has_enable, bool enable,
                                 bool (*set_fn)(bool), UnlockTarget target) {
    if (!has_enable) {
        snprintf(resp, resp_sz,
                 "{\"ok\":false,\"req_id\":\"%s\",\"error\":\"invalid_value\",\"cmd\":\"%s\"}\n",
                 esc_req_id, esc_cmd);
        return;
    }
    if (!set_fn(enable)) {
        snprintf(resp, resp_sz,
                 "{\"ok\":false,\"req_id\":\"%s\",\"error\":\"patch_failed\",\"cmd\":\"%s\"}\n",
                 esc_req_id, esc_cmd);
        return;
    }
    ModConfig cfg;
    mod_ipc_load_or_create_config(&cfg);
    switch (target) {
    case UNLOCK_TARGET_ACC:
        cfg.bypass_accessory_restrictions = enable;
        break;
    case UNLOCK_TARGET_SHOE:
        cfg.bypass_shoe_restrictions = enable;
        break;
    case UNLOCK_TARGET_TATTOOS:
        cfg.unlock_tattoos_menu = enable;
        break;
    case UNLOCK_TARGET_CAREER_MENUS:
        cfg.unlock_career_menus = enable;
        break;
    case UNLOCK_TARGET_ANIMATIONS:
        cfg.unlock_animations = enable;
        break;
    case UNLOCK_TARGET_PARK_ANIMS_IN_NBA:
        cfg.enable_park_anims_in_nba = enable;
        break;
    }
    if (!write_config_file(&cfg)) {
        snprintf(resp, resp_sz,
                 "{\"ok\":false,\"req_id\":\"%s\",\"error\":\"config_write_failed\",\"cmd\":\"%s\"}\n",
                 esc_req_id, esc_cmd);
    } else {
        snprintf(resp, resp_sz,
                 "{\"req_id\":\"%s\",\"cmd\":\"%s\",\"ok\":true,\"enabled\":%s}\n",
                 esc_req_id, esc_cmd, enable ? "true" : "false");
    }
}

void mod_ipc_poll_once(void) {
    char *cmd_json = read_entire_file(g_command_path, NULL);
    if (!cmd_json) {
        return;
    }

    char cmd[64] = {0};
    char req_id[64] = {0};
    char category[64] = {0};
    char slot[64] = {0};
    char side[16] = {0};
    int value = -1;
    int from_index = -1;
    int shoe_id = 0;
    uint32_t custom_id = 0;
    bool enable = false;
    bool has_cmd = json_get_string(cmd_json, "cmd", cmd, sizeof(cmd));
    bool has_req_id = json_get_string(cmd_json, "req_id", req_id, sizeof(req_id));
    json_get_string(cmd_json, "category", category, sizeof(category));
    json_get_string(cmd_json, "slot", slot, sizeof(slot));
    bool has_side = json_get_string(cmd_json, "side", side, sizeof(side));
    bool has_value = json_get_int(cmd_json, "value", &value);
    json_get_int(cmd_json, "from_index", &from_index);
    bool has_shoe_id = json_get_int(cmd_json, "shoe_id", &shoe_id);
    bool has_custom_id_key = (find_json_key_value(cmd_json, "custom_id") != NULL);
    bool has_custom_id = json_get_uint32(cmd_json, "custom_id", &custom_id);
    bool has_enable = json_get_bool(cmd_json, "enable", &enable);
    int zone = -1;
    bool has_zone_key = (find_json_key_value(cmd_json, "zone") != NULL);
    bool has_zone = json_get_int(cmd_json, "zone", &zone);
    int tattoo_id = -1;
    bool has_tid_key = (find_json_key_value(cmd_json, "tattoo_id") != NULL);
    bool has_tid = json_get_int(cmd_json, "tattoo_id", &tattoo_id);
    if (!has_tid_key) {
        has_tid_key = (find_json_key_value(cmd_json, "style_id") != NULL);
        has_tid = json_get_int(cmd_json, "style_id", &tattoo_id);
    }
    int slot_idx = -1;
    bool has_slot_key = (find_json_key_value(cmd_json, "slot") != NULL);
    bool has_slot_idx = json_get_int(cmd_json, "slot", &slot_idx);
    float tx = 0.0f;
    bool has_x_key = (find_json_key_value(cmd_json, "x") != NULL);
    bool has_x = json_get_float(cmd_json, "x", &tx);
    float ty = 0.0f;
    bool has_y_key = (find_json_key_value(cmd_json, "y") != NULL);
    bool has_y = json_get_float(cmd_json, "y", &ty);
    float tscale = 0.25f;
    bool has_scale_key = (find_json_key_value(cmd_json, "scale") != NULL);
    bool has_scale = json_get_float(cmd_json, "scale", &tscale);
    float trot = 0.0f;
    bool has_rot_key = (find_json_key_value(cmd_json, "rotation") != NULL);
    bool has_rot = json_get_float(cmd_json, "rotation", &trot);
    free(cmd_json);

    /* Consume command.json before writing response */
    DeleteFileA(g_command_path);

    char esc_req_id[128] = {0};
    char esc_cmd[128] = {0};
    if (has_req_id) {
        json_escape_string(req_id, esc_req_id, sizeof(esc_req_id));
    }
    if (has_cmd) {
        json_escape_string(cmd, esc_cmd, sizeof(esc_cmd));
    }

    char resp[32768];
    if (has_cmd && (strcmp(cmd, "ping") == 0 || strcmp(cmd, "status") == 0)) {
        snprintf(resp, sizeof(resp),
                 "{\"ok\":true,\"req_id\":\"%s\",\"cmd\":\"%s\"}\n",
                 esc_req_id, esc_cmd);
    } else if (has_cmd && strcmp(cmd, "roster") == 0) {
        char roster_path[IPC_PATH_MAX] = {0};
        snprintf(roster_path, sizeof(roster_path), "%s\\roster_dump.json", g_ipc_dir);
        int count = 0;
        if (game_api_dump_roster(roster_path, &count)) {
            snprintf(resp, sizeof(resp),
                     "{\"ok\":true,\"req_id\":\"%s\",\"cmd\":\"%s\",\"count\":%d}\n",
                     esc_req_id, esc_cmd, count);
        } else {
            snprintf(resp, sizeof(resp),
                     "{\"ok\":false,\"req_id\":\"%s\",\"error\":\"myplayer_not_loaded\",\"cmd\":\"%s\"}\n",
                     esc_req_id, esc_cmd);
        }
    } else if (has_cmd && strcmp(cmd, "anim_get") == 0) {
        char sub_resp[15360];
        anim_handle_get(category, slot, sub_resp, sizeof(sub_resp));
        wrap_sub_response(resp, sizeof(resp), esc_req_id, esc_cmd, sub_resp);
    } else if (has_cmd && strcmp(cmd, "anim_set") == 0) {
        if (!has_value) {
            snprintf(resp, sizeof(resp),
                     "{\"req_id\":\"%s\",\"cmd\":\"%s\",\"ok\":false,\"error\":\"invalid_value\"}\n",
                     esc_req_id, esc_cmd);
        } else {
            char sub_resp[15360];
            anim_handle_set(slot, value, sub_resp, sizeof(sub_resp));
            wrap_sub_response(resp, sizeof(resp), esc_req_id, esc_cmd, sub_resp);
        }
    } else if (has_cmd && strcmp(cmd, "anim_copy") == 0) {
        char sub_resp[15360];
        anim_handle_copy(from_index, category, sub_resp, sizeof(sub_resp));
        wrap_sub_response(resp, sizeof(resp), esc_req_id, esc_cmd, sub_resp);
    } else if (has_cmd && strcmp(cmd, "acc_get") == 0) {
        char sub_resp[15360];
        acc_handle_get(slot, sub_resp, sizeof(sub_resp));
        wrap_sub_response(resp, sizeof(resp), esc_req_id, esc_cmd, sub_resp);
    } else if (has_cmd && strcmp(cmd, "acc_set") == 0) {
        if (slot[0] == '\0' || !has_value) {
            snprintf(resp, sizeof(resp),
                     "{\"ok\":false,\"req_id\":\"%s\",\"error\":\"missing_arguments\",\"cmd\":\"%s\"}\n",
                     esc_req_id, esc_cmd);
        } else {
            char sub_resp[15360];
            acc_handle_set(slot, value, sub_resp, sizeof(sub_resp));
            wrap_sub_response(resp, sizeof(resp), esc_req_id, esc_cmd, sub_resp);
        }
    } else if (has_cmd && strcmp(cmd, "acc_copy") == 0) {
        char sub_resp[15360];
        acc_handle_copy(from_index, sub_resp, sizeof(sub_resp));
        wrap_sub_response(resp, sizeof(resp), esc_req_id, esc_cmd, sub_resp);
    } else if (has_cmd && strcmp(cmd, "acc_unlock") == 0) {
        handle_unlock_toggle(resp, sizeof(resp), esc_req_id, esc_cmd,
                             has_enable, enable, acc_set_unlock, UNLOCK_TARGET_ACC);
    } else if (has_cmd && strcmp(cmd, "shoe_get") == 0) {
        char sub_resp[15360];
        shoe_handle_get(sub_resp, sizeof(sub_resp));
        wrap_sub_response(resp, sizeof(resp), esc_req_id, esc_cmd, sub_resp);
    } else if (has_cmd && strcmp(cmd, "shoe_set") == 0) {
        if (!has_side || !has_shoe_id) {
            snprintf(resp, sizeof(resp),
                     "{\"ok\":false,\"req_id\":\"%s\",\"error\":\"missing_arguments\",\"cmd\":\"%s\"}\n",
                     esc_req_id, esc_cmd);
        } else if (has_custom_id_key && !has_custom_id) {
            snprintf(resp, sizeof(resp),
                     "{\"ok\":false,\"req_id\":\"%s\",\"error\":\"invalid_value\",\"cmd\":\"%s\"}\n",
                     esc_req_id, esc_cmd);
        } else {
            char sub_resp[15360];
            shoe_handle_set(side, shoe_id, custom_id, has_custom_id, sub_resp, sizeof(sub_resp));
            wrap_sub_response(resp, sizeof(resp), esc_req_id, esc_cmd, sub_resp);
        }
    } else if (has_cmd && strcmp(cmd, "shoe_copy") == 0) {
        char sub_resp[15360];
        shoe_handle_copy(from_index, sub_resp, sizeof(sub_resp));
        wrap_sub_response(resp, sizeof(resp), esc_req_id, esc_cmd, sub_resp);
    } else if (has_cmd && strcmp(cmd, "shoe_unlock") == 0) {
        handle_unlock_toggle(resp, sizeof(resp), esc_req_id, esc_cmd,
                             has_enable, enable, shoe_set_unlock, UNLOCK_TARGET_SHOE);
    } else if (has_cmd && strcmp(cmd, "menus_unlock") == 0) {
        handle_unlock_toggle(resp, sizeof(resp), esc_req_id, esc_cmd,
                             has_enable, enable, career_menus_set_unlock, UNLOCK_TARGET_CAREER_MENUS);
    } else if (has_cmd && strcmp(cmd, "anim_unlock") == 0) {
        handle_unlock_toggle(resp, sizeof(resp), esc_req_id, esc_cmd,
                             has_enable, enable, anim_set_unlock, UNLOCK_TARGET_ANIMATIONS);
    } else if (has_cmd && strcmp(cmd, "park_anims_in_nba") == 0) {
        handle_unlock_toggle(resp, sizeof(resp), esc_req_id, esc_cmd,
                             has_enable, enable, anim_set_park_in_nba, UNLOCK_TARGET_PARK_ANIMS_IN_NBA);
    } else if (has_cmd && strcmp(cmd, "shoe_catalog_refresh") == 0) {
        if (game_api_get_myplayer() == NULL) {
            snprintf(resp, sizeof(resp),
                     "{\"ok\":false,\"req_id\":\"%s\",\"error\":\"myplayer_not_loaded\",\"cmd\":\"%s\"}\n",
                     esc_req_id, esc_cmd);
        } else {
            char catalog_path[IPC_PATH_MAX] = {0};
            snprintf(catalog_path, sizeof(catalog_path), "%s\\shoe_catalog_cache.json", g_ipc_dir);
            if (acc_shoes_dump_catalog(catalog_path)) {
                snprintf(resp, sizeof(resp),
                         "{\"ok\":true,\"req_id\":\"%s\",\"cmd\":\"%s\"}\n",
                         esc_req_id, esc_cmd);
            } else {
                snprintf(resp, sizeof(resp),
                         "{\"ok\":false,\"req_id\":\"%s\",\"error\":\"catalog_write_failed\",\"cmd\":\"%s\"}\n",
                         esc_req_id, esc_cmd);
            }
        }
    } else if (has_cmd && strcmp(cmd, "catalog_refresh") == 0) {
        if (game_api_get_myplayer() == NULL) {
            snprintf(resp, sizeof(resp),
                     "{\"ok\":false,\"req_id\":\"%s\",\"error\":\"myplayer_not_loaded\",\"cmd\":\"%s\"}\n",
                     esc_req_id, esc_cmd);
        } else {
            char catalog_path[IPC_PATH_MAX] = {0};
            snprintf(catalog_path, sizeof(catalog_path), "%s\\catalog_cache.json", g_ipc_dir);
            if (anim_dump_catalog(catalog_path)) {
                snprintf(resp, sizeof(resp),
                         "{\"ok\":true,\"req_id\":\"%s\",\"cmd\":\"%s\"}\n",
                         esc_req_id, esc_cmd);
            } else {
                snprintf(resp, sizeof(resp),
                         "{\"ok\":false,\"req_id\":\"%s\",\"error\":\"catalog_write_failed\",\"cmd\":\"%s\"}\n",
                         esc_req_id, esc_cmd);
            }
        }
    } else if (has_cmd && strcmp(cmd, "tattoo_unlock") == 0) {
        handle_unlock_toggle(resp, sizeof(resp), esc_req_id, esc_cmd,
                             has_enable, enable, tattoo_set_unlock, UNLOCK_TARGET_TATTOOS);
    } else if (has_cmd && strcmp(cmd, "tattoo_slots") == 0) {
        char sub_resp[31744];
        tattoo_handle_slots(sub_resp, sizeof(sub_resp));
        wrap_sub_response(resp, sizeof(resp), esc_req_id, esc_cmd, sub_resp);
    } else if (has_cmd && strcmp(cmd, "tattoo_inject") == 0) {
        if (!has_zone_key || !has_tid_key) {
            snprintf(resp, sizeof(resp),
                     "{\"ok\":false,\"req_id\":\"%s\",\"error\":\"missing_arguments\",\"cmd\":\"%s\"}\n",
                     esc_req_id, esc_cmd);
        } else if (!has_zone || !has_tid ||
                   (has_slot_key && !has_slot_idx) ||
                   (has_x_key && !has_x) ||
                   (has_y_key && !has_y) ||
                   (has_scale_key && !has_scale) ||
                   (has_rot_key && !has_rot)) {
            snprintf(resp, sizeof(resp),
                     "{\"ok\":false,\"req_id\":\"%s\",\"error\":\"invalid_value\",\"cmd\":\"%s\"}\n",
                     esc_req_id, esc_cmd);
        } else {
            char sub_resp[31744];
            tattoo_handle_inject(zone, tattoo_id,
                                 has_slot_idx, slot_idx,
                                 has_x, tx,
                                 has_y, ty,
                                 has_scale, tscale,
                                 has_rot, trot,
                                 sub_resp, sizeof(sub_resp));
            wrap_sub_response(resp, sizeof(resp), esc_req_id, esc_cmd, sub_resp);
        }
    } else if (has_cmd && strcmp(cmd, "tattoo_remove") == 0) {
        if (!has_slot_key) {
            snprintf(resp, sizeof(resp),
                     "{\"ok\":false,\"req_id\":\"%s\",\"error\":\"missing_arguments\",\"cmd\":\"%s\"}\n",
                     esc_req_id, esc_cmd);
        } else if (!has_slot_idx) {
            snprintf(resp, sizeof(resp),
                     "{\"ok\":false,\"req_id\":\"%s\",\"error\":\"invalid_value\",\"cmd\":\"%s\"}\n",
                     esc_req_id, esc_cmd);
        } else {
            char sub_resp[31744];
            tattoo_handle_remove(slot_idx, sub_resp, sizeof(sub_resp));
            wrap_sub_response(resp, sizeof(resp), esc_req_id, esc_cmd, sub_resp);
        }
    } else if (has_cmd && strcmp(cmd, "tattoo_clear") == 0) {
        char sub_resp[31744];
        tattoo_handle_clear(sub_resp, sizeof(sub_resp));
        wrap_sub_response(resp, sizeof(resp), esc_req_id, esc_cmd, sub_resp);
    } else if (has_cmd && strcmp(cmd, "tattoo_catalog_refresh") == 0) {
        char catalog_path[IPC_PATH_MAX] = {0};
        snprintf(catalog_path, sizeof(catalog_path), "%s\\tattoo_catalog_cache.json", g_ipc_dir);
        if (tattoo_dump_catalog(catalog_path)) {
            snprintf(resp, sizeof(resp),
                     "{\"ok\":true,\"req_id\":\"%s\",\"cmd\":\"%s\"}\n",
                     esc_req_id, esc_cmd);
        } else {
            snprintf(resp, sizeof(resp),
                     "{\"ok\":false,\"req_id\":\"%s\",\"error\":\"catalog_write_failed\",\"cmd\":\"%s\"}\n",
                     esc_req_id, esc_cmd);
        }
    } else {
        snprintf(resp, sizeof(resp),
                 "{\"ok\":false,\"req_id\":\"%s\",\"error\":\"unknown_command\",\"cmd\":\"%s\"}\n",
                 esc_req_id, esc_cmd);
    }

    if (!write_file_atomic(g_response_tmp_path, g_response_path, resp)) {
        mod_ipc_log("[mod_ipc] Failed to write response.json");
    }
}

void mod_ipc_dump_all_catalogs(void) {
    if (g_ipc_dir[0] == '\0') {
        return;
    }
    char anim_path[IPC_PATH_MAX] = {0};
    char shoe_path[IPC_PATH_MAX] = {0};
    char tattoo_path[IPC_PATH_MAX] = {0};
    snprintf(anim_path, sizeof(anim_path), "%s\\catalog_cache.json", g_ipc_dir);
    snprintf(shoe_path, sizeof(shoe_path), "%s\\shoe_catalog_cache.json", g_ipc_dir);
    snprintf(tattoo_path, sizeof(tattoo_path), "%s\\tattoo_catalog_cache.json", g_ipc_dir);

    bool anim_ok = anim_dump_catalog(anim_path);
    bool shoe_ok = acc_shoes_dump_catalog(shoe_path);
    bool tattoo_ok = tattoo_dump_catalog(tattoo_path);
    mod_ipc_log("[mod_ipc] Auto-dumped catalogs: anim=%d shoe=%d tattoo=%d",
                anim_ok ? 1 : 0, shoe_ok ? 1 : 0, tattoo_ok ? 1 : 0);
}
