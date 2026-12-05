# Eustrath — project status and cross-chat handoff

**Status snapshot:** 2026-12-05  
**Overall port completion:** **36.3% (weighted estimate; 36% rounded)**  
**Current development target:** headless game-core reconstruction, before the Windows/Linux desktop prototype  
**Canonical roadmap:** [ROADMAP.md](ROADMAP.md)  
**Runtime evidence and limitations:** [HEADLESS_RUNTIME.md](HEADLESS_RUNTIME.md)

## Overall progress calculation

The overall percentage measures progress toward a portable, playable game on the planned targets (Windows/Linux first, Android afterward). It is not the percentage of source-analysis tasks or unit tests completed.

| Stage | Scope | Project weight | Stage completion | Weighted contribution |
|---|---|---:|---:|---:|
| 0 | Preserve and characterize original evidence | 5% | 86% | 4.3 points |
| 1 | Formalize data formats and portable schemas | 10% | 75% | 7.5 points |
| 2 | Reconstruct the headless game core | 40% | 61.3% | 24.5 points |
| 3 | Windows/Linux desktop prototype | 30% | 0% | 0 points |
| 4 | Android platform port | 15% | 0% | 0 points |
| **Total** | | **100%** | | **36.3 → 36%** |

Formula: sum(`stage weight × stage completion`). Round the final result to the nearest whole percentage point. Keep the stage weights fixed unless the project scope itself is deliberately revised; record any such change here and explain it.

### Why Stage 2 is 61.3%, not the raw checklist ratio

The roadmap currently has 54 of 60 Stage 2 checkboxes complete (90.0%). That is useful task tracking, but it overstates completion of the game core because checklist entries are not equal in size and do not prove that the systems work together as a playable mission.

The Stage 2 estimate uses these functional work areas:

| Headless-core work area | Stage 2 weight | Completion | Basis |
|---|---:|---:|---|
| Portable runtime state and native data tables | 10% | 100% | Core records and extracted UnitInfo, PilotInfo, item, upgrade-limit, weapon, and terrain data are present. |
| Scenario parsing, conditionals, event collection and dispatch | 15% | 90% | Verified grammar, predicates, collectors, queue, flush, and actions are implemented; some noun/predicate/value forms remain unsupported. |
| Unit, pilot, item, stat, and scenario state transitions | 20% | 95% | Many verified state transitions and derived getters are tested; remaining attributes and stage-specific state are not complete. |
| Map, terrain, mobility, and logical movement | 15% | 80% | Native field costs, occupancy, queue order, path decoding, `#move`, and `#place` are modeled; additional collision/terrain and full integration remain. |
| Combat, AI, real time, full turn loop, win/lose evaluation | 25% | 27% | The ordinary Tianerx Optimus calculation/result path and `Battle.applyAttackResult:by:target:` consumer are reconstructed. `HeadlessScenarioRuntime.finish_battle(document)` composes the state-changing portion of `Battle.finishBattle` at `0x279e4`: event/kill branches, player-controlled XP/level transfer and display suppression, stored-item return and counted-bag behavior, Will trigger adjustments from the extracted 34×11 Pilot table, and the final four-call PP cleanup. `HeadlessScenarioRuntime.finish_battle_scene()` composes `Battle.battleSceneFinished` at `0x27ccc`: primary / reverse-counter result application, conditional `didAttack`, and unconditional `turnFinishedCondition` signaling. The deterministic scheduling leaf of `GameStage.findNextActiveUnit` is now implemented and tested: live-player detection / `gameOver`, `isStageOver`, `remainingTurn` ordering and name tie-break, boss-Pilot / PP8 agility, `timeTick` / `stageTime`, and per-Unit `timeElapsed:` updates. Remaining gaps are the complete `playATurn` callback path, a real blocking condition wait, player scripting / AI dispatch, remaining `finishTurn` branches, `Unit.usedWeapon:` integration and scenario `#attack`, full counter/area decision logic, Arch Thunder and other weapon tables, real clock / turn-loop orchestration, and win/lose evaluation. The 27% remains partial credit: the scheduler is a tested headless leaf, not yet integrated into an end-to-end playable mission. |
| Complete early-mission integration and deterministic replay | 15% | 0% | The Stage01 opening setup is verified, but a complete mission has not yet been executed headlessly from start to win/lose with deterministic regression coverage. |

These are explicit engineering estimates, not measured percentages emitted by the software. Raise them only when behavior is implemented and supported by original-binary evidence, focused tests, and integrated scenario validation. Do not count a parser or helper as a finished subsystem when its native caller, required branches, or end-to-end integration are still missing.

### Progress change record

- **2026-12-05 — no weighted progress change (36.3% overall, Stage 2: 61.3%).** Added the deterministic `GameStage.findNextActiveUnit` scheduling leaf: player-controlled live-Pilot detection, `isStageOver`, native `remainingTurn` order/name tie-break, boss-Pilot plus PP8 agility, `timeTick` / `stageTime`, and every live Unit's `timeElapsed:` update. Added a nonblocking representation of the condition wait and gated the existing finish-turn Unit-accounting tail on the signal. Ten focused regression tests pass. The functional-area score remains unchanged because `playATurn` callback dispatch and scenario-level mission integration are not yet present. The Stage 2 checklist moves from 53/59 to 54/60; the checklist ratio is not used as the weighted completion score.
- **2026-12-05 — 36.3% overall (36% rounded), Stage 2: 61.3%.** `Battle.battleSceneFinished` is now covered through its tail as well as result application. After the primary and optional reverse-counter `applyAttackResult:` calls, it reads `Battle.isEvent` at `+0x74`: normal battles send `GameStage.setDidAttack:YES`, event battles skip that setter, and both branches call `GameStage.signalTurnFinished`. The signal sets `turnFinishedCondition`'s BooleanCondition predicate and wakes the waiting condition; `prepareWaitingTurnFinished` resets that predicate before the next wait. `finish_battle_scene()` models this order and records the signal without UI delay or actual thread blocking. Five focused tests cover normal/event branching, primary/counter HP application, unconditional signaling, reset, and fail-closed event state. Combat work-area score rises from 26% to 27%. Weighted score: 4.3 + 7.5 + 24.5 = 36.3%; the GameStage next-turn wait/selection loop and scenario `#attack` integration still remain.
- **2026-12-05 — 35.9% overall (36% rounded), Stage 2: 60.3%.** `Battle.battleSceneFinished` at `0x27ccc` now has a tested headless composition, `apply_battle_scene_results(...)`: apply the primary `attackResult` from attackUnit to opponentUnit, then evaluate the native `opponentCountered` sign test and, when true, apply `counterResult` from opponentUnit back to attackUnit. Four tests cover the negative no-counter sentinel, zero-damage counter branch, reverse argument order and fail-closed missing result word. This composes the separately reconstructed `Battle.applyAttackResult:by:target:` consumer without claiming the earlier `Battle.finishBattle` event/experience/resource sequence or the later GameStage turn signals. The combat work-area estimate rises from 22% to 23%. Weighted score: 4.3 + 7.5 + 24.1 = 35.9%.
- **2026-12-05 — no weighted progress change (35.9% overall, Stage 2: 60.3%).** Added the exact PP cleanup tail called by `Battle.finishBattle`: `Pilot.battlePPUsed` clears nine native flag slots, then `Pilot.consumeTempActPPsCost` consumes remaining temporary flags with zero active PP level using the extracted 15-entry `abilityCost` table. `apply_battle_pilot_pp_usage(...)` reproduces the attacker-then-opponent call order and preserves nil-message behavior. This is still only the PP tail; the earlier event / EXP / temp-item / will branches and later GameStage signals remain missing, so the weighted stage estimate is intentionally unchanged.
- **2026-12-05 — 35.4% overall (35% rounded), Stage 2: 59%.** The `attackResultAgainstUnit:withWeapon:calculation:` consumer at `0x2791c` now copies the calculation tail into AttackResult, makes the normal/critical choice, projects HP through `adjustedHP:`, and sets hit/critical/destroyed flags. This raised the combat work-area score from 16% to 18%. It did not yet roll/check hit chance, mutate live HP, calculate battle EXP, perform the full counterattack, dispatch kill events, or implement scenario `#attack`. The weighted score is 4.3 + 7.5 + 23.6 = 35.4%.
- **2026-12-05 — 35.2% overall (35% rounded), Stage 2: 58.5%.** The ordinary Optimus `calculationWithWeapon:againstUnit:counterWeapon:` routine at `0x28cf8` is now reconstructed as an immutable seven-field result for weapon entries 0–4. It includes damage and critical channels, armor/effectiveBarrier/terrain mitigation, hit chance, and the native -2/-3 calculation modifiers. The combat work-area score rises from 12% to 16%; hit rolling, AttackResult application, HP mutation, kill-event handling, Arch Thunder, other tables, full counter/area attacks, AI, and the turn loop remain missing. The weighted score is 4.3 + 7.5 + 23.4 = 35.2%.
- **2026-12-05 — 34.8% overall (35% rounded), Stage 2: 57.5%.** The first partial re-score recognized six separately verified native combat leaves (34.6% overall; Stage 2 57%). This update raises the combat work-area score from 10% to 12% because the ordinary five-entry Tianerx Optimus `Unit.weaponInfo:againstUnit:` path is now reconstructed and tested, including current Pilot/PP/ammo-dependent changes in the copied record. Arch Thunder's target-dependent path and the full attack pipeline remain unimplemented. The weighted project score is 4.3 + 7.5 + 23.0 = 34.8%.
- Future updates must report both the exact weighted score (one decimal place) and the rounded whole percentage. Re-score relevant work areas when verified behavior changes, even when the rounded whole percentage does not move. Do not increase progress merely because a commit, test, or checklist item was added.


## Current verified snapshot

- Repository: [metastigma-translations/Eustrath](https://github.com/metastigma-translations/Eustrath)
- Active PR: [#2 — Reconstruct native events and movement mechanics](https://github.com/metastigma-translations/Eustrath/pull/2)
- Branch: `research/special-event-collectors`
- Latest code/test head: `b1834aa72f509189955414d289bbad17ba5a2fe9` (Battle.battleSceneFinished event flag / didAttack / turn-finished signal transition; 351-test suite). Scene-tail implementation commit: `78dd253db76618e085b8d810cbc688671f20454d`; state fields: `77594403d026ce983f12326287e53865d6b4112d`; regression tests: `b1834aa72f509189955414d289bbad17ba5a2fe9`. The composed Battle.finishBattle state transition remains at code/test head `138c4150ad53b618cfadb394bbbba847cf4ee686` before this scene-tail addition.
- PR #2 is **open, Draft, and not merged**. PR #1 is merged.
- The latest paired CI validation on code/test head `b1834aa72f509189955414d289bbad17ba5a2fe9` passed push run [#47552526822](https://github.com/metastigma-translations/Eustrath/actions/runs/47552526822) and pull_request run [#47552532696](https://github.com/metastigma-translations/Eustrath/actions/runs/47552532696). Each run executed **351 tests** successfully (`OK`) and passed `python -m compileall -q tools tests`. Five new Battle.battleSceneFinished tail tests cover normal/event isEvent behavior, didAttack setting, unconditional turn condition signaling, predicate reset, and fail-closed state.
- The current tested Stage01 slice processes its opening 37 commands, resolves 8 Unit instances and their mounted Pilots, creates 8 live/map Units, and registers 6 event descriptors. This is an opening-state pass, not a playable mission. Standalone helpers now mirror the confirmed Tianerx Optimus `Unit.usedWeapon:` resource subroutine, the positive-only `AttackResult` override at `0x278d0`, `Unit.adjustedHP:` minHP/maxHP clamping, the critical-ratio / zero-based roll path, and `Unit.elementalAdjust:ofWeapon:` at `0xdf64`, `Pilot.effectivePP:againstPilot:` at `0xcc04`, and the five ordinary-weapon branch of `Unit.weaponInfo:againstUnit:` at `0x10ee4`, and the ordinary Tianerx Optimus calculation path at `0x28cf8` and its `attackResultAgainstUnit:withWeapon:calculation:` consumer at `0x2791c`. The composed `attack_result_with_weapon(...)` mirrors the ordinary Tianerx Optimus `attackResultWithWeapon:againstUnit:counterWeapon:` path at `0x29244`: it applies the strict zero-based hit gate (`roll < hitChance`), returns the native miss record without a critical roll, or calls the AttackResult consumer on a hit and calculates the target-dependent EXP award and projected Pilot level. A separate `apply_attack_result(...)` mirrors `Battle.applyAttackResult:by:target:` at `0x27d90`: it commits target HP, PP6-adjusted Pilot EXP, actual level transition and PP recalculation, the native conditional full HP/EN refill, the AttackResult return words, and Pilot kill count on destruction. `finish_battle(document)` composes the state-changing `Battle.finishBattle` operations: event/kill callbacks, player-controlled XP/level selection and display suppression, stored-item rewards with counted-bag rules, main/reverse-counter Will deltas from the native table, and the final four-call PP cleanup. `finish_battle_scene()` composes `Battle.battleSceneFinished`: apply the primary and optional reverse-counter results, set `GameStage.didAttack` only for non-event battles, and always signal `turnFinishedCondition`; `prepare_waiting_turn_finished()` models the native predicate reset. The result consumer and signal are both covered, but the GameStage wait/next-turn/action-selection loop, `Unit.usedWeapon:` resource ordering, complete counter/area decision logic, scenario `#attack` integration, Arch Thunder, other weapon tables, AI and full turn integration remain outstanding.

The repository/PR/CI fields above are a snapshot. At the start of every resumed session, check the live branch head, PR state, and latest CI again; never assume these recorded values are still current.

## Largest remaining blockers

1. Reconstruct the GameStage wait/active-unit next-turn selection and remaining turn callbacks after `signalTurnFinished`. Then integrate `Unit.usedWeapon:` resource costs, finish counter/area orchestration, and connect the complete attack path to scenario `#attack`.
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

**Next session opening line should contain:** `Overall port: 36.3% ≈ 36% — Stage 0: 86%, Stage 1: 75%, Stage 2: 61.3%, Stage 3: 0%, Stage 4: 0% (weighted; 2026-12-05).`
