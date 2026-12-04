#ifndef MEM_PATCH_H
#define MEM_PATCH_H

#include <stddef.h>
#include <stdint.h>

/*
 * Safely apply a runtime byte patch at virtual address `va`.
 * Verifies the target bytes match `orig` (or are already `patched`) before writing.
 * Returns 0 on success (including idempotent already-patched), -1 on failure/mismatch.
 */
int mem_patch_apply(uintptr_t va, const uint8_t *orig, const uint8_t *patched, size_t len, const char *name);

/*
 * Safely revert a runtime byte patch at virtual address `va`.
 * Verifies the target bytes match `patched` (or are already `orig`) before writing.
 * Returns 0 on success (including idempotent already-reverted), -1 on failure/mismatch.
 */
int mem_patch_revert(uintptr_t va, const uint8_t *orig, const uint8_t *patched, size_t len, const char *name);

/*
 * Atomically swap an 8-byte IAT function pointer slot at `iat_slot_va` to `hook_fn`,
 * saving the previous pointer into `*orig_out` (if non-NULL and `*orig_out == NULL`).
 * Returns 0 on success (idempotent if already pointing to `hook_fn`), -1 on failure.
 */
int mem_patch_iat(uintptr_t iat_slot_va, void *hook_fn, void **orig_out, const char *name);

/*
 * Install a 5-byte `call rel32` detour at `call_site_va` (verifying `orig_5`) that
 * invokes `target_fn` through a 14-byte x64 absolute relay allocated within +-2 GB.
 * Returns 0 on success, -1 on failure.
 */
int mem_patch_call_detour(uintptr_t call_site_va, const uint8_t *orig_5, void *target_fn, const char *name);

/*
 * Install a function-entry `jmp rel32` detour at `func_va` (verifying `orig_prologue` of
 * `prologue_len` bytes, 5..16 bytes with no RIP-relative operands), writing the callable
 * original-function trampoline into `*trampoline_out`.
 * Returns 0 on success, -1 on failure.
 */
int mem_patch_func_detour(uintptr_t func_va,
                          const uint8_t *orig_prologue,
                          size_t prologue_len,
                          void *hook_fn,
                          void **trampoline_out,
                          const char *name);

#endif /* MEM_PATCH_H */
