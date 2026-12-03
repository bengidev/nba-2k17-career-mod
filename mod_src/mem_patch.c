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
