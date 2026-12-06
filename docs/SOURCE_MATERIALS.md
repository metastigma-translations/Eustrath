# Original source materials — persistent handoff

This file is the canonical inventory of the original Eustrath source material already supplied for this repository. Read it before asking the user for any source archive, executable, or previously supplied evidence.

## Do not request these files again

The original files are retained in the user's ChatGPT Library at its root. They are external research inputs and are deliberately **not committed to this Git repository**:

| Library file | Size | Purpose / verified identity |
|---|---:|---|
| `Eustrath HD.7z` | 750,984 bytes | User-supplied original Eustrath HD archive; SHA-256: `2bbba0a21c77dbfdcedce3ff664bef8dfb7f79967e52dd59b82d4d80ea74c0f4` |
| `Eustrath HD` | 1,152,992 bytes | Standalone extracted original game executable; verified 32-bit little-endian Mach-O ARMv7 |
| `eustrath_recovery_bundle.zip` | 259,242 bytes | Recovery bundle with decoded scenarios and original field-map data |
| `Eustrath_first_pass_audit.md` | 2,518 bytes | First-pass audit of the supplied app/archive |

The Mach-O executable was materialized from the Library and checked locally on 2026-12-06:

- File type: `Mach-O armv7 executable`
- Mach-O magic: `CE FA ED FE` (32-bit little-endian)
- CPU type: `0x0c` (ARM); CPU subtype: `9` (ARMv7)
- File type: executable (`MH_EXECUTE`)
- Size: `1,152,992` bytes
- SHA-256: `495cc253907e93aeb40c58013c7f1dae411d6620139bce5f0ada0f46c2d51148`

A string-table inspection of this exact binary confirms Objective-C names relevant to the current generic event-area investigation, including:

- `-[GameStage genericAreaAttackByUnit:weapon:isEvent:damage:]`
- `-[GameStage eventAttackBy:opponent:withAreaWeapon:damage:]`
- `-[GameStage areaAttackByAI:isEvent:damage:]`
- `-[GameStage aimAreaAttackByAI:target:]`
- `-[GameStage processAreaAttackResult:]`
- `-[Unit massAttackAreaWithAimPoint:]`
- `-[Unit weaponInfo:againstUnit:]`
- `-[Unit(Battle) attackResultWithWeapon:againstUnit:damage:]`

The string table confirms selector presence, not the semantics of each implementation. Those semantics must continue to be established from ARMv7 disassembly and call-site evidence.

## Mandatory continuation procedure

1. Read this file, then `docs/PROJECT_STATUS.md`, `docs/ROADMAP.md`, and the relevant sections of `docs/HEADLESS_RUNTIME.md`.
2. Do **not** ask the user to upload `Eustrath HD.7z` or `Eustrath HD` again. They have already been supplied and are retained in the Library.
3. When the binary is not mounted in the current execution environment, retrieve the existing Library item by its exact name (`Eustrath HD`) using the Files Library workflow and materialize it for analysis. Use `Eustrath HD.7z` only when archive-level files are needed.
4. Verify the materialized executable against the SHA-256 above before relying on old offsets or notes. If it differs, record the new hash and establish whether it is a different build before continuing.
5. Keep original executable/archive bytes out of Git. Record hashes, extraction provenance, recovered offsets, call sequences, and test evidence in Git documentation instead.
6. For generic event-area work, continue from the existing documented call graph and inspect the actual ARMv7 implementation/callers in this binary. Do not substitute Arch Thunder's `areaWeaponId == 0` path or the ordinary event-Battle route.

## Repository-side evidence

- `docs/PORTABILITY_AUDIT.md` — scope and portability findings.
- `docs/HEADLESS_RUNTIME.md` — recovered native call paths and current runtime boundaries.
- `docs/PROJECT_STATUS.md` — current progress and cross-chat handoff.
- `docs/ROADMAP.md` — staged completion criteria.

This inventory is a handoff pointer to the already supplied source files; it does not redistribute the proprietary app executable.
