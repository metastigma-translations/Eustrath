# Eustrath — project status and cross-chat handoff

**Status snapshot:** 2026-12-05  
**Overall port completion:** **35.8% (weighted estimate; 36% rounded)**  
**Current development target:** headless game-core reconstruction, before the Windows/Linux desktop prototype  
**Canonical roadmap:** [ROADMAP.md](ROADMAP.md)  
**Runtime evidence and limitations:** [HEADLESS_RUNTIME.md](HEADLESS_RUNTIME.md)

## Overall progress calculation

The overall percentage measures progress toward a portable, playable game on the planned targets (Windows/Linux first, Android afterward). It is not the percentage of source-analysis tasks or unit tests completed.

| Stage | Scope | Project weight | Stage completion | Weighted contribution |
|---|---|---:|---:|---:|
| 0 | Preserve and characterize original evidence | 5% | 86% | 4.3 points |
| 1 | Formalize data formats and portable schemas | 10% | 75% | 7.5 points |
| 2 | Reconstruct the headless game core | 40% | 60% | 24.0 points |
| 3 | Windows/Linux desktop prototype | 30% | 0% | 0 points |
| 4 | Android platform port | 15% | 0% | 0 points |
| **Total** | | **100%** | | **35.8 → 36%** |

Formula: sum(`stage weight × stage completion`). Round the final result to the nearest whole percentage point. Keep the stage weights fixed unless the project scope itself is deliberately revised; record any such change here and explain it.

### Why Stage 2 is 60%, not the raw checklist ratio

The roadmap currently has 46 of 52 Stage 2 checkboxes complete (about 88.5%). That is useful task tracking, but it overstates completion of the game core because checklist entries are not equal in size and do not prove that the systems work together as a playable mission.

The Stage 2 estimate uses these functional work areas:

| Headless-core work area | Stage 2 weight | Completion | Basis |
|---|---:|---:|---|
| Portable runtime state and native data tables | 10% | 100% | Core records and extracted UnitInfo, PilotInfo, item, upgrade-limit, weapon, and terrain data are present. |
| Scenario parsing, conditionals, event collection and dispatch | 15% | 90% | Verified grammar, predicates, collectors, queue, flush, and actions are implemented; some noun/predicate/value forms remain unsupported. |
| Unit, pilot, item, stat, and scenario state transitions | 20% | 95% | Many verified state transitions and derived getters are tested; remaining attributes and stage-specific state are not complete. |
| Map, terrain, mobility, and logical movement | 15% | 80% | Native field costs, occupancy, queue order, path decoding, `#move`, and `#place` are modeled; additional collision/terrain and full integration remain. |
| Combat, AI, real time, full turn loop, win/lose evaluation | 25% | 22% | The ordinary Tianerx Optimus calculation, hit/miss wrapper, normal/critical result construction, and a separate `Battle.applyAttackResult:by:target:` consumer are now reconstructed. The consumer applies projected damage to live target HP, commits PP6-adjusted Pilot EXP, performs the native 1000-EXP level transition with PP recalculation and conditional full HP/EN refill, updates the AttackResult level/EXP words, and increments Pilot kill count for destroyed targets. These helpers remain separate from the complete Battle.finishBattle / counter-area / event sequence and scenario `#attack`; weapon-resource use, kill-event dispatch, Arch Thunder, other tables, AI, clock/turn loop and win/lose evaluation are still missing. The 22% is partial credit for verified combat leaves, not a complete combat system. |
| Complete early-mission integration and deterministic replay | 15% | 0% | The Stage01 opening setup is verified, but a complete mission has not yet been executed headlessly from start to win/lose with deterministic regression coverage. |

These are explicit engineering estimates, not measured percentages emitted by the software. Raise them only when behavior is implemented and supported by original-binary evidence, focused tests, and integrated scenario validation. Do not count a parser or helper as a finished subsystem when its native caller, required branches, or end-to-end integration are still missing.

### Progress change record

- **2026-12-05 — 35.8% overall (36% rounded), Stage 2: 60%.** In addition to the ordinary Optimus hit/miss and AttackResult result builders, `Battle.applyAttackResult:by:target:` at `0x27d90` is now covered by `apply_attack_result(...)`. It applies damage to the target's live HP, reproduces PP6-adjusted Pilot EXP mutation and the 1000-EXP level transition, recalculates PP levels, refills only previously full attached-unit HP/EN, updates result words, and increments the attacker Pilot's kill count when destroyed. Six focused tests cover these effects and fail-closed paths. The combat work-area score rises from 20% to 22%; the helper is not wired into the complete `Battle.finishBattle` call sequence, `#attack`, weapon resource use, counter/area follow-ups or kill-event dispatch. Weighted score: 4.3 + 7.5 + 24.0 = 35.8%.
- **2026-12-05 — 35.4% overall (35% rounded), Stage 2: 59%.** The `attackResultAgainstUnit:withWeapon:calculation:` consumer at `0x2791c` now copies the calculation tail into AttackResult, makes the normal/critical choice, projects HP through `adjustedHP:`, and sets hit/critical/destroyed flags. This raised the combat work-area score from 16% to 18%. It did not yet roll/check hit chance, mutate live HP, calculate battle EXP, perform the full counterattack, dispatch kill events, or implement scenario `#attack`. The weighted score is 4.3 + 7.5 + 23.6 = 35.4%.
- **2026-12-05 — 35.2% overall (35% rounded), Stage 2: 58.5%.** The ordinary Optimus `calculationWithWeapon:againstUnit:counterWeapon:` routine at `0x28cf8` is now reconstructed as an immutable seven-field result for weapon entries 0–4. It includes damage and critical channels, armor/effectiveBarrier/terrain mitigation, hit chance, and the native -2/-3 calculation modifiers. The combat work-area score rises from 12% to 16%; hit rolling, AttackResult application, HP mutation, kill-event handling, Arch Thunder, other tables, full counter/area attacks, AI, and the turn loop remain missing. The weighted score is 4.3 + 7.5 + 23.4 = 35.2%.
- **2026-12-05 — 34.8% overall (35% rounded), Stage 2: 57.5%.** The first partial re-score recognized six separately verified native combat leaves (34.6% overall; Stage 2 57%). This update raises the combat work-area score from 10% to 12% because the ordinary five-entry Tianerx Optimus `Unit.weaponInfo:againstUnit:` path is now reconstructed and tested, including current Pilot/PP/ammo-dependent changes in the copied record. Arch Thunder's target-dependent path and the full attack pipeline remain unimplemented. The weighted project score is 4.3 + 7.5 + 23.0 = 34.8%.
- Future updates must report both the exact weighted score (one decimal place) and the rounded whole percentage. Re-score relevant work areas when verified behavior changes, even when the rounded whole percentage does not move. Do not increase progress merely because a commit, test, or checklist item was added.


## Current verified snapshot

- Repository: [metastigma-translations/Eustrath](https://github.com/metastigma-translations/Eustrath)
- Active PR: [#2 — Reconstruct native events and movement mechanics](https://github.com/metastigma-translations/Eustrath/pull/2)
- Branch: `research/special-event-collectors`
- Latest code/test milestone: `7d346072b5ae860e169083b216eaba329585e4f4` (native level-99 cap regression). The last CI-verified implementation/docs revision is `540c7aa55ff9503139d9cfbcd9f9132aa58a2430`; subsequent changes on this branch have been documentation-only and do not change code or tests.
- PR #2 is **open, Draft, and not merged**. PR #1 is merged.
- The last paired CI validation on implementation/docs head `540c7aa55ff9503139d9cfbcd9f9132aa58a2430` passed push run [#47547041332](https://github.com/metastigma-translations/Eustrath/actions/runs/47547041332) and pull_request run [#47547045002](https://github.com/metastigma-translations/Eustrath/actions/runs/47547045002). Each run executed **301 tests** successfully and passed `python -m compileall -q tools tests`. The subsequent head `69b427d428349e3b91b9e480d1efa704132d4c12` changes only the checklist-count explanation in this status file; no code or tests changed. The attack-result tests cover the strict hit boundary, miss result, target-dependent EXP formulas, PP6 scaling, actual Pilot level progression and 99 cap, target HP application, full-resource refill rules, destruction kill-count update, nil-Pilot behavior, and fail-closed inputs.
- The current tested Stage01 slice processes its opening 37 commands, resolves 8 Unit instances and their mounted Pilots, creates 8 live/map Units, and registers 6 event descriptors. This is an opening-state pass, not a playable mission. Standalone helpers now mirror the confirmed Tianerx Optimus `Unit.usedWeapon:` resource subroutine, the positive-only `AttackResult` override at `0x278d0`, `Unit.adjustedHP:` minHP/maxHP clamping, the critical-ratio / zero-based roll path, and `Unit.elementalAdjust:ofWeapon:` at `0xdf64`, `Pilot.effectivePP:againstPilot:` at `0xcc04`, and the five ordinary-weapon branch of `Unit.weaponInfo:againstUnit:` at `0x10ee4`, and the ordinary Tianerx Optimus calculation path at `0x28cf8` and its `attackResultAgainstUnit:withWeapon:calculation:` consumer at `0x2791c`. The composed `attack_result_with_weapon(...)` mirrors the ordinary Tianerx Optimus `attackResultWithWeapon:againstUnit:counterWeapon:` path at `0x29244`: it applies the strict zero-based hit gate (`roll < hitChance`), returns the native miss record without a critical roll, or calls the AttackResult consumer on a hit and calculates the target-dependent EXP award and projected Pilot level. A separate `apply_attack_result(...)` mirrors `Battle.applyAttackResult:by:target:` at `0x27d90`: it commits target HP, PP6-adjusted Pilot EXP, actual level transition and PP recalculation, the native conditional full HP/EN refill, the AttackResult return words, and Pilot kill count on destruction. Both are deterministic helpers with injected hit/critical dice where applicable, and neither is wired into scenario `#attack` or the whole `Battle.finishBattle` sequence. Weapon resource application, destruction/kill-event dispatch, complete counter/area orchestration, Arch Thunder's target-dependent path, other weapon tables, and complete turn integration remain outstanding.

The repository/PR/CI fields above are a snapshot. At the start of every resumed session, check the live branch head, PR state, and latest CI again; never assume these recorded values are still current.

## Largest remaining blockers

1. Wire the already reconstructed ordinary Optimus result and `Battle.applyAttackResult:by:target:` helpers into the native caller / `Battle.finishBattle` sequence; integrate `Unit.usedWeapon:` resource application in native order, then dispatch `killing` / `killed` / `isdestroyed` events and reconstruct complete counterattack/area sequences. Then recover Arch Thunder's target-dependent path and remaining WeaponInfo tables/costs, and connect the complete verified path to scenario `#attack`.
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

**Next session opening line should contain:** `Overall port: 35.8% ≈ 36% — Stage 0: 86%, Stage 1: 75%, Stage 2: 60%, Stage 3: 0%, Stage 4: 0% (weighted; 2026-12-05).`
