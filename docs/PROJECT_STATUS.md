# Eustrath — project status and cross-chat handoff

**Status snapshot:** 2026-12-05  
**Overall port completion:** **35.4% (weighted estimate; 35% rounded)**  
**Current development target:** headless game-core reconstruction, before the Windows/Linux desktop prototype  
**Canonical roadmap:** [ROADMAP.md](ROADMAP.md)  
**Runtime evidence and limitations:** [HEADLESS_RUNTIME.md](HEADLESS_RUNTIME.md)

## Overall progress calculation

The overall percentage measures progress toward a portable, playable game on the planned targets (Windows/Linux first, Android afterward). It is not the percentage of source-analysis tasks or unit tests completed.

| Stage | Scope | Project weight | Stage completion | Weighted contribution |
|---|---|---:|---:|---:|
| 0 | Preserve and characterize original evidence | 5% | 86% | 4.3 points |
| 1 | Formalize data formats and portable schemas | 10% | 75% | 7.5 points |
| 2 | Reconstruct the headless game core | 40% | 59% | 23.6 points |
| 3 | Windows/Linux desktop prototype | 30% | 0% | 0 points |
| 4 | Android platform port | 15% | 0% | 0 points |
| **Total** | | **100%** | | **35.4 → 35%** |

Formula: sum(`stage weight × stage completion`). Round the final result to the nearest whole percentage point. Keep the stage weights fixed unless the project scope itself is deliberately revised; record any such change here and explain it.

### Why Stage 2 is 59%, not the raw checklist ratio

The roadmap currently has 44 of 50 Stage 2 checkboxes complete (88%). That is useful task tracking, but it overstates completion of the game core because checklist entries are not equal in size and do not prove that the systems work together as a playable mission.

The Stage 2 estimate uses these functional work areas:

| Headless-core work area | Stage 2 weight | Completion | Basis |
|---|---:|---:|---|
| Portable runtime state and native data tables | 10% | 100% | Core records and extracted UnitInfo, PilotInfo, item, upgrade-limit, weapon, and terrain data are present. |
| Scenario parsing, conditionals, event collection and dispatch | 15% | 90% | Verified grammar, predicates, collectors, queue, flush, and actions are implemented; some noun/predicate/value forms remain unsupported. |
| Unit, pilot, item, stat, and scenario state transitions | 20% | 95% | Many verified state transitions and derived getters are tested; remaining attributes and stage-specific state are not complete. |
| Map, terrain, mobility, and logical movement | 15% | 80% | Native field costs, occupancy, queue order, path decoding, `#move`, and `#place` are modeled; additional collision/terrain and full integration remain. |
| Combat, AI, real time, full turn loop, win/lose evaluation | 25% | 18% | The score now recognizes both the ordinary Tianerx Optimus calculation value and its AttackResult consumer: it copies the seven native calculation words, selects normal/critical damage, computes projected HP through `adjustedHP:`, and sets hit/critical/destroyed flags. This remains a deterministic standalone result builder. The actual hit-chance roll and its gating caller, live HP mutation, kill-event dispatch, complete counter/area sequence, Arch Thunder's target-dependent branch, other weapon tables, AI, clock production, remaining turn branches, and victory/defeat evaluation are still missing. The 18% is partial credit for verified calculation and result-construction leaves; it does not count `#attack` integration. |
| Complete early-mission integration and deterministic replay | 15% | 0% | The Stage01 opening setup is verified, but a complete mission has not yet been executed headlessly from start to win/lose with deterministic regression coverage. |

These are explicit engineering estimates, not measured percentages emitted by the software. Raise them only when behavior is implemented and supported by original-binary evidence, focused tests, and integrated scenario validation. Do not count a parser or helper as a finished subsystem when its native caller, required branches, or end-to-end integration are still missing.

### Progress change record

- **2026-12-05 — 35.4% overall (35% rounded), Stage 2: 59%.** The `attackResultAgainstUnit:withWeapon:calculation:` consumer at `0x2791c` now copies the calculation tail into AttackResult, makes the normal/critical choice, projects HP through `adjustedHP:`, and sets hit/critical/destroyed flags. This raises the combat work-area score from 16% to 18%. It still does not roll/check hit chance, mutate live HP, perform the full counterattack, dispatch kill events, or implement scenario `#attack`. The weighted score is 4.3 + 7.5 + 23.6 = 35.4%.
- **2026-12-05 — 35.2% overall (35% rounded), Stage 2: 58.5%.** The ordinary Optimus `calculationWithWeapon:againstUnit:counterWeapon:` routine at `0x28cf8` is now reconstructed as an immutable seven-field result for weapon entries 0–4. It includes damage and critical channels, armor/effectiveBarrier/terrain mitigation, hit chance, and the native -2/-3 calculation modifiers. The combat work-area score rises from 12% to 16%; hit rolling, AttackResult application, HP mutation, kill-event handling, Arch Thunder, other tables, full counter/area attacks, AI, and the turn loop remain missing. The weighted score is 4.3 + 7.5 + 23.4 = 35.2%.
- **2026-12-05 — 34.8% overall (35% rounded), Stage 2: 57.5%.** The first partial re-score recognized six separately verified native combat leaves (34.6% overall; Stage 2 57%). This update raises the combat work-area score from 10% to 12% because the ordinary five-entry Tianerx Optimus `Unit.weaponInfo:againstUnit:` path is now reconstructed and tested, including current Pilot/PP/ammo-dependent changes in the copied record. Arch Thunder's target-dependent path and the full attack pipeline remain unimplemented. The weighted project score is 4.3 + 7.5 + 23.0 = 34.8%.
- Future updates must report both the exact weighted score (one decimal place) and the rounded whole percentage. Re-score relevant work areas when verified behavior changes, even when the rounded whole percentage does not move. Do not increase progress merely because a commit, test, or checklist item was added.


## Current verified snapshot

- Repository: [metastigma-translations/Eustrath](https://github.com/metastigma-translations/Eustrath)
- Active PR: [#2 — Reconstruct native events and movement mechanics](https://github.com/metastigma-translations/Eustrath/pull/2)
- Branch: `research/special-event-collectors`
- Latest code milestone: `c1c2fbfc4f21a267e142a434b24cab6c06c044d8` (a later status-only documentation commit may advance the branch head)
- PR #2 is **open, Draft, and not merged**. PR #1 is merged.
- Both CI events passed on the latest code milestone: push run [#47543265838](https://github.com/metastigma-translations/Eustrath/actions/runs/47543265838) and pull_request run [#47543272261](https://github.com/metastigma-translations/Eustrath/actions/runs/47543272261).
- Each run executed **287 tests** successfully and passed `python -m compileall -q tools tests`. Four new AttackResult-consumer tests cover normal and critical channel selection, preserved calculation words, projected HP/destruction flags, immutable live HP/ammo, and fail-closed inputs.
- The current tested Stage01 slice processes its opening 37 commands, resolves 8 Unit instances and their mounted Pilots, creates 8 live/map Units, and registers 6 event descriptors. This is an opening-state pass, not a playable mission. Standalone helpers now mirror the confirmed Tianerx Optimus `Unit.usedWeapon:` resource subroutine, the positive-only `AttackResult` override at `0x278d0`, `Unit.adjustedHP:` minHP/maxHP clamping, the critical-ratio / zero-based roll path, and `Unit.elementalAdjust:ofWeapon:` at `0xdf64`, `Pilot.effectivePP:againstPilot:` at `0xcc04`, and the five ordinary-weapon branch of `Unit.weaponInfo:againstUnit:` at `0x10ee4`, and the ordinary Tianerx Optimus calculation path at `0x28cf8` and its `attackResultAgainstUnit:withWeapon:calculation:` consumer at `0x2791c`. The consumer selects normal/critical damage, creates the result record, and projects HP through `adjustedHP:`, but remains disconnected from scenario `#attack`. The hit-chance roll, live HP mutation, kill-event dispatch, full counter/area attack sequence, Arch Thunder's target-dependent path, remaining weapon tables, and complete turn integration are still outstanding.

The repository/PR/CI fields above are a snapshot. At the start of every resumed session, check the live branch head, PR state, and latest CI again; never assume these recorded values are still current.

## Largest remaining blockers

1. Complete the ordinary Optimus attack pipeline around the recovered calculation and AttackResult consumer: reconstruct the hit-chance roll and caller/gating, then the later application of projected result HP to live Unit state, destruction/kill-event sequencing, resource use and the complete counterattack/area branches. Then recover Arch Thunder's target-dependent path, remaining WeaponInfo tables/costs, and integrate the verified behavior with scenario `#attack`.
2. Complete the turn loop, including time progression, action selection, remaining finish-turn branches, and event callbacks.
3. Reconstruct AI, remaining map collision/terrain rules, and stage-specific setup/actions.
4. Execute at least one complete early mission headlessly, with deterministic replay and regression tests.
5. Build the Windows/Linux renderer, input/audio adapters, menus, save/load, and package a playable desktop mission.
6. Add the Android lifecycle, touch/UI, storage, audio, and device validation layers on the shared core.

These are project blockers, not a claim that every individual feature is equally large or must be implemented in this exact order. Continue to verify each native behavior before coding it.

## Permanent rule for every new or resumed chat

This section is intentionally written as a durable handoff instruction for future ChatGPT sessions and contributors.

1. **Read this file first**, then `docs/ROADMAP.md` and the relevant sections of `docs/HEADLESS_RUNTIME.md`. Inspect the current GitHub branch, PR, latest commit, and CI before changing code.
2. **Always report overall port completion at the start of the work update.** Include the date, one overall percentage, the five stage percentages, the active PR/branch state, and the biggest remaining blocker. Keep the report concise, but do not omit the breakdown.
3. **Use the fixed weights above.** Calculate the overall score from stage completion, not the number of checkboxes, commits, files, tests, or PRs. Keep checklist completion as a separate metric.
4. **Score functional completion, not code volume.** A subsystem is not complete merely because a parser/helper exists. Require verified behavior, focused tests, and scenario-level integration. Major missing functionality must keep the relevant stage estimate down.
5. **Respect stage exit conditions.** Stage 2 is not complete until at least one complete early mission runs headlessly with deterministic state transitions and regression coverage. Stage 3 is not complete until a playable desktop mission runs on Windows and Linux. Stage 4 is not complete until the desktop-tested mission runs on Android with lifecycle, storage, input, and performance validation.
6. **Update this file and the roadmap after meaningful progress.** Recalculate all stage scores when a meaningful milestone closes or a newly discovered gap changes scope. Record what changed and why any percentage moved; do not silently inflate or reset the baseline.
7. **Preserve continuity.** Continue the existing PR/branch unless explicitly told otherwise; do not create duplicate PRs, do not merge without explicit instruction, and keep the PR description and project documentation aligned with the actual branch head and tests.
8. **Be precise about limitations.** Separate binary-confirmed behavior, implemented behavior, test coverage, and unimplemented behavior. Never describe the game as playable until the applicable exit condition is actually met.

**Next session opening line should contain:** `Overall port: 35.4% ≈ 35% — Stage 0: 86%, Stage 1: 75%, Stage 2: 59%, Stage 3: 0%, Stage 4: 0% (weighted; 2026-12-05).`
