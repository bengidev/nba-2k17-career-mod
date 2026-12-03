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

#endif /* MEM_PATCH_H */
