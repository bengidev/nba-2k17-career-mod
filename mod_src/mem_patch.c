#include "mem_patch.h"
#include "mod_ipc.h"

#include <string.h>
#include <windows.h>

static int mem_patch_write_verified(
    uintptr_t va,
    const uint8_t *expected,
    const uint8_t *target,
    size_t len,
    const char *name,
    const char *action
) {
    if (va == 0 || expected == NULL || target == NULL || len == 0) {
        mod_ipc_log("[mem_patch] %s (%s): invalid arguments", name ? name : "unknown", action);
        return -1;
    }

    void *addr = (void *)va;
    DWORD old_protect = 0;
    if (!VirtualProtect(addr, len, PAGE_EXECUTE_READWRITE, &old_protect)) {
        mod_ipc_log("[mem_patch] %s (%s): VirtualProtect failed at 0x%llx (err=%lu)",
                    name ? name : "unknown", action, (unsigned long long)va, GetLastError());
        return -1;
    }

    int rc = 0;
    if (memcmp(addr, target, len) == 0) {
        mod_ipc_log("[mem_patch] %s (%s): already in target state at 0x%llx",
                    name ? name : "unknown", action, (unsigned long long)va);
    } else if (memcmp(addr, expected, len) == 0) {
        memcpy(addr, target, len);
        FlushInstructionCache(GetCurrentProcess(), addr, len);
        mod_ipc_log("[mem_patch] %s (%s): succeeded at 0x%llx (%zu bytes)",
                    name ? name : "unknown", action, (unsigned long long)va, len);
    } else {
        mod_ipc_log("[mem_patch] %s (%s): byte mismatch at 0x%llx, refusing to patch",
                    name ? name : "unknown", action, (unsigned long long)va);
        rc = -1;
    }

    DWORD dummy = 0;
    VirtualProtect(addr, len, old_protect, &dummy);
    return rc;
}

int mem_patch_apply(uintptr_t va, const uint8_t *orig, const uint8_t *patched, size_t len, const char *name) {
    return mem_patch_write_verified(va, orig, patched, len, name, "apply");
}

int mem_patch_revert(uintptr_t va, const uint8_t *orig, const uint8_t *patched, size_t len, const char *name) {
    return mem_patch_write_verified(va, patched, orig, len, name, "revert");
}

int mem_patch_iat(uintptr_t iat_slot_va, void *hook_fn, void **orig_out, const char *name) {
    const char *label = name ? name : "unknown_iat";
    if (iat_slot_va == 0 || hook_fn == NULL) {
        mod_ipc_log("[mem_patch] %s (iat): invalid arguments", label);
        return -1;
    }

    void **slot = (void **)iat_slot_va;
    DWORD old_protect = 0;
    if (!VirtualProtect(slot, sizeof(void *), PAGE_READWRITE, &old_protect)) {
        mod_ipc_log("[mem_patch] %s (iat): VirtualProtect failed at 0x%llx (err=%lu)",
                    label, (unsigned long long)iat_slot_va, GetLastError());
        return -1;
    }

    void *cur = *slot;
    if (cur == hook_fn) {
        mod_ipc_log("[mem_patch] %s (iat): already hooked at 0x%llx",
                    label, (unsigned long long)iat_slot_va);
    } else {
        if (orig_out != NULL && *orig_out == NULL) {
            *orig_out = cur;
        }
        *slot = hook_fn;
        mod_ipc_log("[mem_patch] %s (iat): hooked at 0x%llx (orig=0x%llx -> hook=0x%llx)",
                    label,
                    (unsigned long long)iat_slot_va,
                    (unsigned long long)(uintptr_t)cur,
                    (unsigned long long)(uintptr_t)hook_fn);
    }

    DWORD dummy = 0;
    VirtualProtect(slot, sizeof(void *), old_protect, &dummy);
    return 0;
}

static void *alloc_relay_near(uintptr_t site_va, void *target_fn) {
    SYSTEM_INFO si;
    GetSystemInfo(&si);
    uintptr_t gran = si.dwAllocationGranularity ? (uintptr_t)si.dwAllocationGranularity : 0x10000u;

    const uintptr_t max_dist = 0x70000000ULL;
    uintptr_t start = (site_va > max_dist) ? ((site_va - max_dist + gran - 1) & ~(gran - 1)) : gran;
    uintptr_t end = site_va + max_dist;
    uintptr_t addr = (site_va + 0x100000u) & ~(gran - 1);

    for (int pass = 0; pass < 2; pass++) {
        uintptr_t cur = (pass == 0) ? addr : start;
        uintptr_t limit = (pass == 0) ? end : addr;
        while (cur < limit) {
            MEMORY_BASIC_INFORMATION mbi;
            if (VirtualQuery((const void *)cur, &mbi, sizeof(mbi)) != sizeof(mbi)) {
                cur += gran;
                continue;
            }
            if (mbi.State == MEM_FREE) {
                uintptr_t cand = ((uintptr_t)mbi.BaseAddress + gran - 1) & ~(gran - 1);
                if (cand < (uintptr_t)mbi.BaseAddress + mbi.RegionSize) {
                    int64_t diff = (int64_t)cand - (int64_t)(site_va + 5);
                    if (diff >= -0x7FFF0000LL && diff <= 0x7FFF0000LL) {
                        void *mem = VirtualAlloc((void *)cand, 64, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE);
                        if (mem != NULL) {
                            uint8_t *stub = (uint8_t *)mem;
                            /* FF 25 00 00 00 00 [uint64_t target_fn] = jmp qword ptr [rip+0] */
                            stub[0] = 0xFF;
                            stub[1] = 0x25;
                            stub[2] = 0x00;
                            stub[3] = 0x00;
                            stub[4] = 0x00;
                            stub[5] = 0x00;
                            uint64_t abs_addr = (uint64_t)(uintptr_t)target_fn;
                            memcpy(stub + 6, &abs_addr, sizeof(abs_addr));
                            DWORD dummy = 0;
                            VirtualProtect(mem, 64, PAGE_EXECUTE_READ, &dummy);
                            FlushInstructionCache(GetCurrentProcess(), mem, 14);
                            return mem;
                        }
                    }
                }
            }
            uintptr_t next = (uintptr_t)mbi.BaseAddress + mbi.RegionSize;
            if (next <= cur) {
                cur += gran;
            } else {
                cur = (next + gran - 1) & ~(gran - 1);
            }
        }
    }
    return NULL;
}

int mem_patch_call_detour(uintptr_t call_site_va, const uint8_t *orig_5, void *target_fn, const char *name) {
    const char *label = name ? name : "unknown_detour";
    if (call_site_va == 0 || orig_5 == NULL || target_fn == NULL) {
        mod_ipc_log("[mem_patch] %s (detour): invalid arguments", label);
        return -1;
    }

    uint8_t *site = (uint8_t *)call_site_va;
    DWORD old_protect = 0;
    if (!VirtualProtect(site, 5, PAGE_EXECUTE_READWRITE, &old_protect)) {
        mod_ipc_log("[mem_patch] %s (detour): VirtualProtect failed at 0x%llx (err=%lu)",
                    label, (unsigned long long)call_site_va, GetLastError());
        return -1;
    }

    if (site[0] == 0xE8 && memcmp(site, orig_5, 5) != 0) {
        int32_t cur_rel = 0;
        memcpy(&cur_rel, site + 1, sizeof(cur_rel));
        uintptr_t dest = call_site_va + 5 + (int64_t)cur_rel;
        if (*(uint8_t *)dest == 0xFF && *((uint8_t *)dest + 1) == 0x25) {
            uint64_t existing_target = 0;
            memcpy(&existing_target, (const uint8_t *)dest + 6, sizeof(existing_target));
            if ((uintptr_t)existing_target == (uintptr_t)target_fn) {
                DWORD dummy = 0;
                VirtualProtect(site, 5, old_protect, &dummy);
                mod_ipc_log("[mem_patch] %s (detour): already hooked at 0x%llx",
                            label, (unsigned long long)call_site_va);
                return 0;
            }
        }
        DWORD dummy = 0;
        VirtualProtect(site, 5, old_protect, &dummy);
        mod_ipc_log("[mem_patch] %s (detour): byte mismatch at 0x%llx",
                    label, (unsigned long long)call_site_va);
        return -1;
    }

    if (memcmp(site, orig_5, 5) != 0) {
        DWORD dummy = 0;
        VirtualProtect(site, 5, old_protect, &dummy);
        mod_ipc_log("[mem_patch] %s (detour): expected bytes mismatch at 0x%llx",
                    label, (unsigned long long)call_site_va);
        return -1;
    }

    void *relay = alloc_relay_near(call_site_va, target_fn);
    if (relay == NULL) {
        DWORD dummy = 0;
        VirtualProtect(site, 5, old_protect, &dummy);
        mod_ipc_log("[mem_patch] %s (detour): failed to allocate near relay for 0x%llx",
                    label, (unsigned long long)call_site_va);
        return -1;
    }

    int64_t rel64 = (int64_t)(uintptr_t)relay - (int64_t)(call_site_va + 5);
    int32_t rel32 = (int32_t)rel64;
    uint8_t patch[5];
    patch[0] = 0xE8;
    memcpy(patch + 1, &rel32, sizeof(rel32));
    memcpy(site, patch, 5);
    FlushInstructionCache(GetCurrentProcess(), site, 5);

    DWORD dummy = 0;
    VirtualProtect(site, 5, old_protect, &dummy);
    mod_ipc_log("[mem_patch] %s (detour): installed at 0x%llx -> relay=0x%llx -> target=0x%llx",
                label,
                (unsigned long long)call_site_va,
                (unsigned long long)(uintptr_t)relay,
                (unsigned long long)(uintptr_t)target_fn);
    return 0;
}

static void *alloc_exec_near(uintptr_t site_va, size_t alloc_size) {
    SYSTEM_INFO si;
    GetSystemInfo(&si);
    uintptr_t gran = si.dwAllocationGranularity ? (uintptr_t)si.dwAllocationGranularity : 0x10000u;

    const uintptr_t max_dist = 0x70000000ULL;
    uintptr_t start = (site_va > max_dist) ? ((site_va - max_dist + gran - 1) & ~(gran - 1)) : gran;
    uintptr_t end = site_va + max_dist;
    uintptr_t addr = (site_va + 0x100000u) & ~(gran - 1);

    for (int pass = 0; pass < 2; pass++) {
        uintptr_t cur = (pass == 0) ? addr : start;
        uintptr_t limit = (pass == 0) ? end : addr;
        while (cur < limit) {
            MEMORY_BASIC_INFORMATION mbi;
            if (VirtualQuery((const void *)cur, &mbi, sizeof(mbi)) != sizeof(mbi)) {
                cur += gran;
                continue;
            }
            if (mbi.State == MEM_FREE) {
                uintptr_t cand = ((uintptr_t)mbi.BaseAddress + gran - 1) & ~(gran - 1);
                if (cand < (uintptr_t)mbi.BaseAddress + mbi.RegionSize) {
                    int64_t diff = (int64_t)cand - (int64_t)(site_va + 5);
                    if (diff >= -0x7FFF0000LL && diff <= 0x7FFF0000LL) {
                        void *mem = VirtualAlloc((void *)cand, alloc_size,
                                                 MEM_COMMIT | MEM_RESERVE,
                                                 PAGE_EXECUTE_READWRITE);
                        if (mem != NULL) {
                            return mem;
                        }
                    }
                }
            }
            uintptr_t next = (uintptr_t)mbi.BaseAddress + mbi.RegionSize;
            if (next <= cur) {
                cur += gran;
            } else {
                cur = (next + gran - 1) & ~(gran - 1);
            }
        }
    }
    return NULL;
}

int mem_patch_func_detour(uintptr_t func_va,
                          const uint8_t *orig_prologue,
                          size_t prologue_len,
                          void *hook_fn,
                          void **trampoline_out,
                          const char *name) {
    const char *label = name ? name : "unknown_func_detour";
    if (func_va == 0 || orig_prologue == NULL || hook_fn == NULL ||
        trampoline_out == NULL || prologue_len < 5 || prologue_len > 16) {
        mod_ipc_log("[mem_patch] %s (func_detour): invalid arguments", label);
        return -1;
    }

    uint8_t *site = (uint8_t *)func_va;
    DWORD old_protect = 0;
    if (!VirtualProtect(site, prologue_len, PAGE_EXECUTE_READWRITE, &old_protect)) {
        mod_ipc_log("[mem_patch] %s (func_detour): VirtualProtect failed at 0x%llx (err=%lu)",
                    label, (unsigned long long)func_va, GetLastError());
        return -1;
    }

    if (site[0] == 0xE9 && memcmp(site, orig_prologue, prologue_len) != 0) {
        int32_t cur_rel = 0;
        memcpy(&cur_rel, site + 1, sizeof(cur_rel));
        uintptr_t dest = func_va + 5 + (int64_t)cur_rel;
        if (*(const uint8_t *)dest == 0xFF && *((const uint8_t *)dest + 1) == 0x25) {
            uint64_t existing_target = 0;
            memcpy(&existing_target, (const uint8_t *)dest + 6, sizeof(existing_target));
            if ((uintptr_t)existing_target == (uintptr_t)hook_fn) {
                if (*trampoline_out == NULL) {
                    *trampoline_out = (void *)(dest + 16);
                }
                DWORD dummy = 0;
                VirtualProtect(site, prologue_len, old_protect, &dummy);
                mod_ipc_log("[mem_patch] %s (func_detour): already hooked at 0x%llx",
                            label, (unsigned long long)func_va);
                return 0;
            }
        }
        DWORD dummy = 0;
        VirtualProtect(site, prologue_len, old_protect, &dummy);
        mod_ipc_log("[mem_patch] %s (func_detour): byte mismatch at 0x%llx",
                    label, (unsigned long long)func_va);
        return -1;
    }

    if (memcmp(site, orig_prologue, prologue_len) != 0) {
        DWORD dummy = 0;
        VirtualProtect(site, prologue_len, old_protect, &dummy);
        mod_ipc_log("[mem_patch] %s (func_detour): expected prologue mismatch at 0x%llx",
                    label, (unsigned long long)func_va);
        return -1;
    }

    uint8_t *block = (uint8_t *)alloc_exec_near(func_va, 64);
    if (block == NULL) {
        DWORD dummy = 0;
        VirtualProtect(site, prologue_len, old_protect, &dummy);
        mod_ipc_log("[mem_patch] %s (func_detour): failed to allocate near block for 0x%llx",
                    label, (unsigned long long)func_va);
        return -1;
    }

    memset(block, 0xCC, 64);
    /* [0..13]: absolute jump to hook_fn */
    block[0] = 0xFF;
    block[1] = 0x25;
    memset(block + 2, 0, 4);
    uint64_t hook_abs = (uint64_t)(uintptr_t)hook_fn;
    memcpy(block + 6, &hook_abs, sizeof(hook_abs));

    /* [16..16+prologue_len+13]: copied prologue + absolute jump to func_va + prologue_len */
    uint8_t *tramp = block + 16;
    memcpy(tramp, orig_prologue, prologue_len);
    tramp[prologue_len + 0] = 0xFF;
    tramp[prologue_len + 1] = 0x25;
    memset(tramp + prologue_len + 2, 0, 4);
    uint64_t resume_abs = (uint64_t)(func_va + prologue_len);
    memcpy(tramp + prologue_len + 6, &resume_abs, sizeof(resume_abs));

    DWORD dummy_rx = 0;
    VirtualProtect(block, 64, PAGE_EXECUTE_READ, &dummy_rx);
    FlushInstructionCache(GetCurrentProcess(), block, 64);

    *trampoline_out = (void *)tramp;

    int32_t rel32 = (int32_t)((int64_t)(uintptr_t)block - (int64_t)(func_va + 5));
    uint8_t patch[16];
    memset(patch, 0x90, sizeof(patch));
    patch[0] = 0xE9;
    memcpy(patch + 1, &rel32, sizeof(rel32));
    memcpy(site, patch, prologue_len);
    FlushInstructionCache(GetCurrentProcess(), site, prologue_len);

    DWORD dummy = 0;
    VirtualProtect(site, prologue_len, old_protect, &dummy);
    mod_ipc_log("[mem_patch] %s (func_detour): installed at 0x%llx (%zuB) -> tramp=0x%llx -> hook=0x%llx",
                label,
                (unsigned long long)func_va,
                prologue_len,
                (unsigned long long)(uintptr_t)tramp,
                (unsigned long long)(uintptr_t)hook_fn);
    return 0;
}
