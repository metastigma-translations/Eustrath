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


## Complete static WeaponInfo extraction — 2026-12-06

The original Mach-O contains the complete per-unit WeaponInfo database. This supersedes earlier notes that only the Tianerx Optimus table was extracted; dynamic combat formulas are still only implemented for Optimus.

- `-[Unit initWeaponInfo]`: IMP `0xdd05`, Thumb disassembly starts `0xdd04`.
- It reads `UnitInfo.unitId` from UnitInfo byte offset `+0x2c`, indexes a 44-word cumulative offset vector at VA `0x6b344`, and computes `numWeapons = offsets[unitId + 1] - offsets[unitId]`.
- The 151-record global WeaponInfo array begins at VA `0x6d7a0`; each record is `0x40` bytes. Record layout: CFString pointer at `+0x00`, fourteen signed 32-bit words at `+0x04..+0x3b`, two byte flags at `+0x3c` / `+0x3d`, trailing padding.
- `initWeaponInfo:` copies each record's signed word at `+0x24` into `Unit.ammo[index]`; this is the initial ammo-capacity array. `Unit.usedWeapon:` then operates on the chosen record and that ammo array.
- The 44 cumulative offsets yield exactly 43 native IDs `0..42` and 151 records. The extracted payload is embedded in `tools/weapon_info.py`; tests validate all per-ID slice counts, field widths, the complete Optimus compatibility slice, and area IDs.
- Area tail records found in static tables: ID 0 Arch Thunder (unitId 1); ID 1 Breath of Fire (unitId 3); ID 2 Judgement (unitId 6); ID 3 The Last Judgement (unitId 7); ID 4 The Abyss (unitId 12); ID 5 The Abyss (unitId 13); ID 6 The Big Bang (unitId 14); ID 7 Hecatomb (unitId 15). ID 0 remains the separate Arch Thunder route. Geometry factory ID 7 is nil, so Hecatomb is not silently treated as a supported shape.
- `Unit.isMechanicalUnit` at IMP `0xddc1` returns true for `unitId == 15` or `unitId > 28`; this explains the alternate level contribution used by `weaponInfo:againstUnit:`. Dynamic combat calculations are not yet generalized to these tables.

`tests/test_native_weapon_tables.py` validates the extracted static dataset. Do not re-extract from a newly uploaded archive; use the retained binary and hash above if an independent re-check is needed.


The 2026-12-06 per-target generic event-area disassembly checkpoint further verifies these implementation addresses and call order (IMP values retain the Thumb bit; disassembly labels are even-aligned):

- `GameStage.eventAttackBy:opponent:withAreaWeapon:damage:`: IMP `0x1d40d`, disassembly starts `0x1d40c`; calls the attacker's `attackResultWithWeapon:againstUnit:damage:`, then branches on hit.
- Hit branch: `GameStage.dismissFormationOfUnit:` (IMP `0x1b47d`), target `Unit.showHitEffectWithDamage:isCritical:` (IMP `0x10d35`), target `Unit.adjustHP:` (IMP `0xf0c1`) with signed negated damage, and `GameStage.crashUnit:` when AttackResult.destroyed is set.
- Miss branch: target `Unit.showEvadeEffect` (IMP `0x10da9`). Both hit and evade presentation methods contain native wait calls; the headless runtime records requests only.
- `Unit.adjustHP:` calls `adjustedHP:` and stores its return value into currentHP. The generic event-area per-target consumer does not call `Battle.applyAttackResult:by:target:` and does not create a Battle.

These are selector/caller facts from the verified Mach-O, not proof that generic WeaponInfo/AttackResult tables are complete.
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


## Native areaWeaponRange and generic scripted event-area path — 2026-12-06

Additional ARMv7 disassembly findings from the retained executable (SHA-256 recorded above):

- `-[Unit areaWeaponRange]`: IMP `0xe9c5`, Thumb disassembly `0xe9c4`.
- `-[Unit archThunderAttackRange]`: IMP `0xea95`, Thumb disassembly `0xea94`; returns `trunc((Pilot.willPower + 10) / 40)` only when the final WeaponInfo record has areaWeaponId0, otherwise zero.
- `-[Unit archThunderAimRange]`: IMP `0xead9`, Thumb disassembly `0xead8`; returns `trunc(Pilot.willPower / 20)` only for areaWeaponId0, otherwise zero. Both use current Pilot.willPower (not pending Will delta).
- `Unit.areaWeaponRange` switch by final WeaponInfo areaWeaponId: ID0 returns the two Arch Thunder getters' sum; ID1 returns `trunc(willPower/20)`; IDs2/3 return `trunc(willPower/6)`; ID4 returns `trunc(willPower/25)`; ID5 returns 256; ID6 returns `trunc(willPower/10)`; ID7 returns constant 10. Nil Pilot messaging yields zero Will.
- The byte lookup at VA `0x6b8c0` is exactly `01 00 00 00 01 01 00 01`, indexed by areaWeaponId0..7. It enables target-distance power scaling for IDs0,4,5,7. ID0 uses the global aim point and Arch Thunder attack range; IDs4/5/7 use Manhattan distance from attacker.cellPosition to defender.cellPosition and the corresponding areaWeaponRange.
- Generic scripted caller: `GameStage.eventAttackBy:opponent:weapon:damage:` IMP `0x1d556` / Thumb `0x1d555`; generic fan-out begins at `0x1d27d` / Thumb `0x1d27c`; per-target `GameStage.eventAttackBy:opponent:withAreaWeapon:damage:` IMP `0x1d40d` / Thumb `0x1d40c`. Each target gets its own AttackResult. Hit calls dismissFormation, showHitEffect, direct Unit.adjustHP:, and crashUnit: for destroyed results; miss calls showEvadeEffect only. This per-target method does not collect separate attacked/missed pairs.
- The scripted non-nil-opponent event path is composed for areaWeaponId1..6 in `execute_section`. It selects targets using the actual shape predicate in liveUnits order, builds and adjusts each result, applies the direct HP/kill consumer, and invokes `Unit.usedWeapon:` once after the loop. It does not create a Battle. AI nil-target aim search via `gainOfAreaAttack:` and the non-event generic caller are still separate/unimplemented paths.

The range switch, scaling flags, and scripted event-area composition are covered by the current tests. Paired CI on code head `60871470310467ca1475932739e4905f8cdc050e` passed as push #1085 and pull_request #1086 with 533 tests and compileall.


## AI nil-target area aim scan and gainOfAreaAttack — 2026-12-06

ARMv7 method evidence from the same verified Mach-O:

- `-[GameStage aimAreaAttackByAI:target:]`: IMP `0x1e17d`, Thumb disassembly `0x1e17c`.
- `-[GameStage gainOfAreaAttack:]`: IMP `0x1d169`, Thumb disassembly `0x1d168`.
- The AI branch first checks `liveUnits.count > 3`. It then resolves the active Unit's areaWeaponId, creates the area shape initially at the active Unit cellPosition, and for nil target computes candidate gains. Circle/BigBang-like classes are scored at the initial position; Linear/BlazeSpout-like classes scan the perimeter of a map-clamped square extending ten cells from the active Unit.
- Candidate order: X from minX to maxX, test (X,minY) then (X,maxY); Y from minY to maxY, test (minX,Y) then (maxX,Y). The two passes revisit corners. Update current best only for strictly greater score, preserving first candidate on ties. Set/accept the AI shape only when best gain > 1.
- `gainOfAreaAttack:` enumerates liveUnits in order, skips activeUnit, checks AttackArea membership, and counts Unit.isAllyUnit: results. Score is enemyCount - allyCount only when enemyCount > 2; else 0. The native Unit.isAllyUnit: delegates to mounted Pilot faction equality; Objective-C nil messaging means a Unit with no mounted Pilot on either side returns false for ally and is therefore counted as non-ally in this gain score.
- Implemented/tested as standalone helpers `native_area_attack_gain_score(...)` and `select_ai_area_attack_aim_point(...)`. They are not yet connected to the full `aimAreaAttackByAI:target:nil` / `areaAttackByAI:isEvent:damage:` caller or its non-event target loop.
- CI for head `f5f9d453ccd35e9d6774f49a3ed008683154efbf`: push #1100 and pull_request #1101 both success with 538 tests and compileall.


### Exact areaWeaponRange TBB branch decode correction

A direct reread of the TBB and literal pool surrounding `Unit.areaWeaponRange` at Thumb `0xe9c4` corrected the earlier divisor transcription. The eight TBB bytes at `0xe9da..0xe9e1` are `09 16 1f 1f 2d 3b 3e 05`; resulting switch targets and signed ARM reciprocal-multiply sequences are:

- ID0 `0xe9ec`: sum `archThunderAimRange + archThunderAttackRange`.
- ID1 `0xea06`: Pilot Will × `0x66666667`, signed correction, arithmetic shift 3 = `trunc(Will/20)`.
- IDs2/3 `0xea18`: Pilot Will × `0x2aaaaaab`, signed correction, arithmetic shift 1 = `trunc(Will/6)`.
- ID4 `0xea34`: Pilot Will × `0x51eb851f`, signed correction, arithmetic shift 3 = `trunc(Will/25)`.
- ID5 `0xea50`: immediate `0x100` = 256.
- ID6 `0xea56`: Pilot Will × `0x66666667`, signed correction, arithmetic shift 2 = `trunc(Will/10)`.
- ID7 `0xe9e4`: immediate 10.

This supersedes the earlier divisor notes in this file. The corrected switch is now mirrored in `tools/combat_calculation.py` and exercised by area-ID-specific tests, including non-divisible Will values.


## Active-turn generic non-event area path — 2026-12-06

The active-turn outer caller `GameStage.areaAttack` (Thumb `0x17a80`) now has headless composition for its two verified branches:

- Area ID0: dedicated Arch Thunder focusCell / class-global aim-point producer, per-target `areaAttackResultWithWeapon:againstUnit:`, 0x30-byte queue snapshots, one outer `Unit.usedWeapon:`, then `didAttack`, clear attack area and signal turnFinishedCondition.
- Generic IDs1..6: native nil-target `aimAreaAttackByAI:target:nil` scoring / perimeter selection, ordered `genericAreaAttackByUnit:weapon:isEvent:NO:damage:` target fan-out, one per-target area AttackResult through `attackWithAreaWeaponBy:opponent:`, immutable 0x30-byte result queue records, one outer `Unit.usedWeapon:`, then the same stage flags/signals. After the signal, `finish_turn_combat_branch(...)` dispatches the shared `finishAreaAttack` result consumer without constructing BattleState.
- Target enumeration snapshots `GameStage.liveUnits`, skips the active attacker, checks each candidate cell against the chosen shape, preserves array order and applies no faction filter. Faction scoring is confined to the nil-target aim-selection step (`gainOfAreaAttack:`).
- The active-turn integration test exercises generic ID4 BigBang with three selected live targets, verifies the full queue/resource/flag/signal ordering, then runs the shared finish consumer and verifies all three HP applications and result-queue cleanup.

This is not execution of the higher-level `runNonPlayerTurn` callback or AI action-selection policy; the caller remains a deterministic headless entry point with injected dice and field grid. It does not render FieldMapScreen/UI or block for native waits.

Paired CI at HEAD `4877a1d8a90e3efac9548fd75511006fd1194020`: push #1145 and pull_request #1146 both passed with 542 tests and compileall.


## Native runNonPlayerTurn Pilot PP activation prefix — 2026-12-06

ARMv7 selector evidence from the retained original Mach-O:

- `GameStage.runNonPlayerTurn`: IMP `0x1dc21`, Thumb `0x1dc20`.
- `Pilot.activatePP:`: IMP `0xbe05`, Thumb `0xbe04`.
- `Pilot.canUsePP:`: IMP `0xbf01`, Thumb `0xbf00`.
- `Pilot.ppDisabled:`: IMP `0xbf4d`, Thumb `0xbf4c`.
- `Pilot.adjustWillPower:`: IMP `0xcca5`, Thumb `0xcca4`.
- `Unit.restoreByAbility:`: IMP `0xe82d`, Thumb `0xe82c`.
- `Unit.repair:`: IMP `0xe871`, Thumb `0xe870`.
- `Unit.isMaxHP`: IMP `0xf07d`, Thumb `0xf07c`.
- `Unit.adjustHP:`: IMP `0xf0c1`, Thumb `0xf0c0`.

Native PP predicates and activation:
- `Pilot.canUsePP:` short-circuits on Will >49, `ppLevel[index] > 0`, then `ppDisabled:` == NO.
- `Pilot.ppDisabled:` special-cases PP7 as the active Unit's `isMaxHP`; PP11 is always not disabled; other indices use `ppFlag[index]`.
- `Pilot.activatePP:7` calls `Unit.restoreByAbility:` with raw ppLevel[7], which repairs by `maxHP * (ppLevel[7] + 1) / 10`; it does not set PP flag 7. It then deducts `+[Pilot abilityCost:](7)` from current Will through `adjustWillPower:`.
- `Pilot.activatePP:11` skips Unit effect / PP flag mutation but still pays its ability cost.
- Other PP indices request `Unit.setEffect:`, set ppFlag[index] = 1, then deduct ability cost from current Will. This is a direct current-Will update, not pending `willPowerChange`.

Recovered initial control flow from `runNonPlayerTurn`:
1. Loop PP7 while `canUsePP:7`, Will >110 and current HP < ceil(maxHP/2).
2. Enter the offensive PP branch only for `Unit.attackType > 1 && Unit.movePattern != 5`.
3. PP13 requires Will >130 and `canUsePP:13`, then one random low nibble equal to 0.
4. PP8 requires Will >120 and `canUsePP:8`, then one random low nibble less than `ppLevel[8]`. PP13 is evaluated first and its Will deduction affects PP8 eligibility.

The deterministic headless implementation is `tools.ai_turn.prepare_non_player_turn_pp_activations(...)`; `HeadlessScenarioRuntime.prepare_non_player_turn_pp_activations(random_nibbles=...)` exposes it. It is intentionally limited to this PP prelude. The remainder of `runNonPlayerTurn` — repair choice, movement/path/target/weapon selection, attack/defend decisions and battle callback — has not been reconstructed. The API accepts explicitly supplied values for each `arc4random() & 0x0f` result so replay does not invent a random stream.

Paired CI on head `565085a1f58df4d4c956aa2aace6f3a23d48ccf0`: push #1170 and pull_request #1171 both passed 549 tests and compileall.
