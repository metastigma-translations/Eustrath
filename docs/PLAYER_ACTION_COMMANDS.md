# Native focused-map player action callbacks

## Scope and evidence

This note continues the explicitly resolved `FocusedMapUiController` player-turn path after `showDefaultMenu`. It records the actual ARMv7 Objective-C callback boundaries and distinguishes menu/aim preparation from gameplay mutation. The source executable is the supplied `Eustrath HD` Mach-O (ARMv7), SHA-256:

`495cc253907e93aeb40c58013c7f1dae411d6620139bce5f0ada0f46c2d51148`.

The executable and original scenario/map files remain external to Git. Addresses below are Thumb addresses unless noted otherwise.

## Button callbacks

| Callback | Native IMP | Confirmed sequence | Gameplay boundary |
|---|---:|---|---|
| `commandMove` | `0x47410` | Play sound `0x16`; obtain `Map` and the controller `focusCell`; call `Map.canReachCell:`. On YES, call `disableUserInteraction`, send `Map.moveUnit:toCell:` with `GameStage.activeUnit` and the same focus cell, set `GameStage.didMove = YES`, call `enableUserInteraction`, then switch to `FocusedMapUiStateUnitMoved`. On NO, return after the sound. An unreachable cell returns after the sound. | This is a real logical movement command, not just a menu request. The map method resolves a route and the screen animation path updates logical `Unit.cellPosition` at each waypoint. Rendering and sound playback remain host/UI work. |
| `commandAttack` | `0x462e4` | Play sound `0x16`; call `hideActionArea`; resolve `focusedUnit`; send `GameStage.setOpponentUnit:` with that Unit; call `FieldMapScreen.showAttackPanel:` with `NO` (0). | This callback selects the opponent and opens the attack panel. It does **not** create a `Battle`, calculate damage, consume a weapon, or set `didAttack`. The attack-panel confirmation callback is a separate unresolved edge. |
| `commandFinishTurn` | `0x46088` | Play sound `0x16`; call `FieldMapScreen.endUserTurn`; then call `GameStage.signalTurnFinished`. | Direct UnitMenu wait/finish action. This signals the turn-finished condition; it does not itself execute the later `GameStage.finishTurn` accounting, touch wait, or result presentation. |
| `commandHeal` | `0x476d8` | Play sound `0x16`; disable user interaction; call `_DLWaitTime(0x3fd33333)`; invoke `GameStage.healUnit:` with `focusedUnit`; then hide the Heal button, focus the active Unit, re-enable interaction, and return to UnitMenu. | The callback is a PP11 heal action, not the ordinary `repairUnit:` command. The target HP restoration and PP cost happen inside `GameStage.healUnit:`. |
| `commandRepair` | `0x46208` | Call `FieldMapScreen.endUserTurn`; resolve `focusedUnit`; call `GameStage.repairUnit:`; call `GameStage.signalTurnFinished`. | This is a real repair action and immediately signals the active turn as finished. Do not model it as merely opening a repair panel. |
| `commandUseAbility` | `0x46274` | Obtain the SoundManager and play `0x1a`; call `disableUserInteraction`; resolve `GameStage.activePilot`; call `FieldMapScreen.showAbilityPanel:` with that Pilot. | This only opens the ability panel. It does not activate a PP. |
| `MapUiController.useAbility:` | `0x453c0` | The callback resolves `GameStage.activeUnit`, calls `FieldMapScreen.makeUnitVisible:` for that Unit, resolves `GameStage.activePilot`, calls `Pilot.activatePP:` with the selected index, resolves the active Unit again for `FieldMapScreen.unitStatusChanged:`, issues `_DLWaitTime(0x33333333)`, then calls `resumeUserInteraction`. | This is the actual PP activation edge. The selected ability index must be carried from the panel callback; opening the panel is not consumption. |
| `commandAreaAttack:` | `0x460e4` | Play sound `0x16`; inspect sender `isSelected`. If not selected, inspect `activeUnit.areaWeaponId` and switch to `FocusedMapUiStateArchThunderAim` for ID 0 or `FocusedMapUiStateMassAttackAim` otherwise. If selected and the ID is 1–6, read `mapScreen.effectView.massAttackArea.attackArea`, send `GameStage.setAttackArea:`, call `GameStage.endUserTurn`, then `GameStage.areaAttack`. The ID0 Arch Thunder branch skips `setAttackArea:` and uses the separate `GameStage.focusCell` route. | IDs 1–6 now have headless aim preparation/update and selected-confirmation composition through result production/resource use/`finishAreaAttack`. Arch Thunder's `MapUiController.focusCell` to `GameStage.focusCell` handoff remains unproven and the new UI adapter fails closed for ID0. |

## Aim-state behavior

The focused aim states are distinct from the default and UnitMenu states. Both `FocusedMapUiStateArchThunderAim.tappedCell:withController:` and `FocusedMapUiStateMassAttackAim.tappedCell:withController:` are empty (`bx lr`); a tap alone does not confirm the selected target/area. Their `moveFocusToCell:withController:` implementations forward to the superclass and then the controller's `setFocusOnCell:`. Preserve this distinction when adding aim-state traces.

For the Arch Thunder path, do not assume that `FieldMapScreen.focusCell` and `GameStage.focusCell` are interchangeable. The area producer reads `GameStage.focusCell` before setting the class-global `Unit.archThunderAimPoint`. Record the transfer only after the actual setter/call path is verified.

## Existing headless building blocks

The current branch now has headless adapters in `tools/player_action_callbacks.py`, with the following supported boundaries:

- **Movement — connected:** `execute_focused_command_move(...)` calls `HeadlessScenarioRuntime.calculate_unit_mobility_map(...)`, applies the native `Map.canReachCell:` gate using cell mobility `> 0`, then uses `apply_mobility_map_path(...)` to update each logical `setCellPosition:`. It sets `didMove` and records interaction enable/disable and `FocusedMapUiStateUnitMoved` requests in native order. Animation and playback are not simulated.
- **Heal (PP11) — connected:** `execute_focused_command_heal(...)` resolves the focused target, computes native `Unit.maxHP`, applies `floor(maxHP × (PP11 level + 1) / 10)`, preflights and executes `Pilot.activatePP:11` (Will cost, no PP-flag write), then records the map effect `40`, HP animation, status update and UnitMenu handoff. Invalid Will/PP state is rejected before HP mutation. Animation, wait timing and UI rendering remain host responsibilities.
- **Direct finish-turn action — connected:** `execute_focused_command_finish_turn(...)` reproduces `FocusedMapUiController.commandFinishTurn` (Thumb `0x46088`): SoundManager sound `0x16`, `FieldMapScreen.endUserTurn`, then `GameStage.signalTurnFinished`. It has a duplicate-signal guard and does not claim that the later finish-turn accounting or result UI has run.
- **Repair — connected:** `execute_focused_command_repair(...)` wraps `apply_game_stage_repair(...)` with `FieldMapScreen.endUserTurn`, the focused-unit lookup and `GameStage.signalTurnFinished`. It applies HP/eligible ally XP/Will/repair-PP effects and signals the turn condition after the repair.
- **PP activation — connected:** `execute_focused_command_use_ability(...)` records only the sound / interaction-disable / ability-panel request. The separate `execute_map_ui_use_ability(...)` callback requires the selected index, records `FieldMapScreen.makeUnitVisible:`, calls `activate_pilot_pp(...)`, updates unit status and resumes interaction. PP 7 and PP 11 special cases and Will cost remain in the shared native helper.
- **Ordinary battle — panel boundary only:** `execute_focused_command_attack(...)` sets `GameStage.opponentUnit` and requests `FieldMapScreen.showAttackPanel:0`. It intentionally does not create a `Battle`, set `didAttack`, consume resources or apply damage. The attack-panel confirmation selector is still unresolved.
- **Area attack — generic player IDs 1–6 connected:** `begin_focused_area_attack_aim(...)` reproduces the unselected button press. `prepare_focused_mass_attack_aim_mode(...)` models `setMassAttackAimMode`, using the separate `MapUiController.focusCell` to create the view-owned `AttackAreaState`; `update_focused_mass_attack_aim(...)` recomputes it after focus movement. `execute_focused_command_area_attack(...)` reproduces the selected-button branch, copies the current view object to `GameStage.attackArea`, then composes `endUserTurn` → `areaAttack` → ordered target results → one resource use → `finishAreaAttack`. This player target scan has no AI gain calculation or >3-live-unit guard. The non-player generic branch continues to use its distinct AI nil-target aim search. Arch Thunder ID0 stays fail-closed in the new UI adapter until the `MapUiController.focusCell` → `GameStage.focusCell` transfer is proven.

## Safe implementation order

1. **Move callback:** connect the controller's focus cell to the existing native mobility-map builder; check the target through cell mobility; apply the decoded backpointer path; then set `did_move` and record the UI/audio requests in native order. Add both reachable and unreachable-cell tests.
2. **Repair callback:** wrap the existing repair leaf with the recovered player callback order, then signal `turnFinishedCondition`. Test HP/XP/Will/PP effects and signal ordering.
3. **Ability callback:** represent panel opening separately from its selection callback; connect the selected index to `activate_pilot_pp`; preserve PP 7 / PP 11 special cases and UI resume requests.
4. **Attack panel:** recover `BattleSetupController` weapon selection and confirmation, preserve the counter-psychic temporary PP chain and delayed `maybeDoBattle` handoff, then enter the already reconstructed `processProvoking` / `finishedProvoking` / `Battle.showBattleScene` path. The ordinary attack path is now connected and integration-tested through the battle-scene finish callback.
5. **Area attack:** generic player MassAttack IDs1–6 are connected through final turn presentation. Remaining: prove the Arch Thunder ID0 `MapUiController.focusCell` → `GameStage.focusCell` transfer and connect that separate selected-button path.

## Current boundary

This document records the reverse-engineered callbacks and the current adapters. Move, ordinary repair, PP11 Heal and direct finish-turn execute their supported logical state transitions; the ordinary attack path now continues from panel setup through weapon selection, counter-psychic PP evaluation, delayed `engageBattle`, `maybeDoBattle`, the `processProvoking` / `finishedProvoking` handoff and `Battle.showBattleScene`. The async worker/main-thread callbacks are stepped explicitly by the headless host; no OS thread, UI animation or blocking wait is simulated. Ability-panel opening and PP activation remain separate callbacks. Player generic Mass Attack IDs 1–6 are composed from aim setup and focus movement through selected confirmation, result production, resource use and `finishAreaAttack`; Arch Thunder UI focus transfer remains open. The supported direct wait/end-turn route is also composed through final result presentation, but not every attack/area branch or a complete player mission is integrated.

The expanded `tests/test_player_action_callbacks.py` covers movement reachability, repair/signal ordering, PP11 Heal restoration/Will cost and failed-preflight atomicity, the direct finish-turn callback and duplicate-signal guard, attack-panel separation, PP-panel/application separation, both aim states, BattleSetup weapon choice, temporary battle PP delay, `engageBattle` / `maybeDoBattle` order, and one controlled end-to-end ordinary attack through `finish_battle_scene`. The end-to-end fixture injects deterministic weapon-selection outcomes; native weapon scoring and availability have their own tests.

The current weighted project status is **37.0% overall (37% rounded)** (Stage 2: **63.10%**). The later direct player Mass Attack integration accounts for the latest score increase; PP11 Heal and the earlier direct finish-turn callback were recorded as separate functional milestones.


## Adapter validation — 2026-12-07

The new player-action callback module and tests are on the PR branch. GitHub Actions run [#47801796923](https://github.com/metastigma-translations/Eustrath/actions/runs/47801796923) passed **708 tests** with one expected opt-in source-archive skip; the Python compile step passed. The source-backed Stage01 regression was not run on the public CI runner because the original archive is retained outside Git and unavailable there.


## Ordinary player attack continuation — 2026-12-07

The confirmed manual path after `commandAttack` is:

1. `FieldMapScreen.showAttackPanel:0` calls `BattleSetupController.beginWithStage:attacker:` with attackerType 0.
2. `BattleSetupController.selectWeapons` asks the active Unit for `weaponForAttackAgainst:hasMoved:isCounter:usability:` using the current `didMove` state, stores `activeWeapon`, then asks the opponent for a counter weapon with moved=NO / counter=YES and stores `opponentWeapon`. A missing counter weapon is represented by -1.
3. `selectWeapon:` accepts only an index whose `weaponUsable` byte is set; it updates the active weapon and status view. The adapter recomputes the native availability gate and excludes area weapons from this ordinary attack panel.
4. `commandEngage` plays sound 0x20, invokes `updateAiPsychic`, and schedules `engageBattle` after the float delay returned by that method. `updateAiPsychic` first calls `Pilot.cancelTempActPPs`, then `Unit.aiUsePsychicsOnCounterAgainstUnit:opponentWeapon:withWeapon:` (Veto; Elude/Fortify; then Aim/Strengthen when the selected ally weapon is nonnegative). These selectors leave selected temporary PP flags active for the battle cleanup path; they do not call `Pilot.activatePP:` or immediately charge Will. If `Pilot.battlePPActive` finds any active PP index 0..4, the controller disables interaction, refreshes the battle status, calls `notifyBattleAbilityUsed` and delays `engageBattle` by 1.0 seconds; otherwise the delay is 0.
5. `engageBattle` calls `finishBattleSetup` and schedules `GameStage.maybeDoBattle` after 0.2 seconds. `maybeDoBattle` calls `endUserTurn`; with an opponent it sets `didAttack = NO`, removes `sys_battledisagreed`, and schedules `processProvoking` on a background worker.
6. Existing runtime methods `process_provoking`, `finished_provoking` and `enter_battle` implement the next handoff: collect/flush provoked-with events, then enter an ordinary non-event Battle when the disagreement flag is absent. `continue_after_finished_provoking` connects this to the existing `Battle.showBattleScene` result/resource producer.

New adapter functions in `tools/player_action_callbacks.py`: `prepare_focused_player_battle_setup`, `select_focused_battle_weapon`, `execute_battle_setup_command_engage`, `execute_battle_setup_engage_battle` and `execute_player_maybe_do_battle`. They preserve the delayed callback boundaries rather than running them inline. The attack integration test explicitly pumps the worker/main-thread callback entry points and ends at `finish_battle_scene`. The later non-combat finish-turn handoff is separately covered by the `commandFinishTurn` → `finish_turn_before_user_touch` → user-touch → `finish_turn_presentation` regression; a single attack-to-final-presentation player replay is not yet claimed.

The native `aiUseEludeAndFortifyAgainstUnit:opponentWeapon:` first returns when neither PP1 nor PP3 is learned, before dereferencing `opponentWeapon`. The Python helper now mirrors this order, so a missing counter weapon (-1) is harmless for that no-learned-PP branch; when either PP is learned, a negative counter weapon still fails closed.


## Direct UnitMenu finish-turn callback — 2026-12-07

The ARMv7 Thumb body of `FocusedMapUiController.commandFinishTurn` at `0x46088` was verified in the retained executable. Its call sequence is SoundManager lookup, `playSound:0x16`, the controller's `mapScreen.endUserTurn`, then the GameStage singleton's `signalTurnFinished`. No `finishBattle`, `showTurnResults`, or user-touch callback is sent by this method itself.

The new `execute_focused_command_finish_turn(...)` adapter records that sequence, signals the headless `turn_finished_condition`, and rejects a duplicate signal. Two regressions cover selector ordering and duplicate prevention. The callback itself only signals the condition; the later `GameStage.finishTurn` continuation is connected separately and is covered by the move-only end-to-end handoff test below.


## PP11 heal callback — connected and integration-tested

The native path is now traced far enough to separate it from `commandRepair`:

- `FocusedMapUiController.commandHeal` (Thumb `0x476d8`) plays sound `0x16`, disables interaction, calls `_DLWaitTime(0x3fd33333)`, resolves `focusedUnit`, and sends `GameStage.healUnit:`. On return it calls `hideHealButton`, `setFocusOnActiveUnit`, `enableUserInteraction`, and changes to `FocusedMapUiStateUnitMenu`.
- `GameStage.healUnit:` (Thumb `0x1d738`) gets the target Unit's `cellPosition`, requests `showRepairAimingFromCell:toCell:` on its map-screen object, resolves `GameStage.activeUnit.pilot`, reads `ppLevel:11`, calls `target.restoreByAbility:` with that level, calls `Pilot.activatePP:11`, and finally requests `unitStatusChanged:` for the target.
- `Unit.restoreByAbility:` (Thumb `0xe82c`) computes the restore delta from `maxHP` and the supplied level, then delegates to `Unit.repair:`. The recovered arithmetic is `floor(maxHP * (level + 1) / 10)`. `Unit.repair:` calls `adjustHP:`; when the Unit is in Map and HP increases, it requests Map effect `40` and `animateHPChangeForUnit:from:to:`.
- This route spends PP11 through `Pilot.activatePP:11`; that native special branch pays its Will cost but does not set a transient PP flag. Do not route it through `commandRepair`, `repairUnit:`, or the PP7 restore branch.

The headless adapter `execute_focused_command_heal(state, focused_unit_name)` now combines these steps. It derives the heal amount from the target's computed native `Unit.maxHP`, reads the active Pilot's PP11 level, preflights the PP11 Will activation on an isolated state copy, then applies the HP restoration, PP11 activation, Map repair-effect/HP-animation requests, status update, Heal-button hide, focus return, interaction enable and UnitMenu handoff in native order. The preflight ensures an invalid PP/Will state cannot leave the target partially healed. The adapter does not simulate the delay, render the repair aiming/effect views or perform actual input interaction.


## PP11 Heal adapter validation — 2026-12-07

The player Heal route is now implemented in `execute_focused_command_heal(...)`. The adapter uses computed `Unit.maxHP` (including native pilot-level and equipment bonuses), reproduces the `(PP11 level + 1) / 10` restoration, and applies the separate PP11 `Pilot.activatePP:11` Will cost. It preflights the activation on a deep copy before mutating target HP, so malformed Will/PP state cannot leave a partial heal. It records `Map.includesUnit:`, effect `40`, HP animation, target status update and the focus/UI return requests in recovered order; visual and timed waits remain host responsibilities.

Two focused tests cover the computed-MaxHP restore and Will change without ending the turn, plus a failed Will preflight that leaves HP and the event queue untouched. GitHub Actions push run [#47810228503](https://github.com/metastigma-translations/Eustrath/actions/runs/47810228503) succeeded: **719 tests, 1 expected external-archive skip**, plus Python compile.

The direct selected Mass Attack path is now counted separately: **37.1% overall (37% rounded)** and **63.35% Stage 2**. Arch Thunder focus transfer, remaining NPC policies and full mission replay remain outstanding.


### 2026-12-07 — direct player finish-turn end-to-end composition

The direct `commandFinishTurn` adapter now has an integration regression that starts at the UnitMenu button, signals `turnFinishedCondition`, then calls the existing `HeadlessScenarioRuntime.finish_turn_before_user_touch(...)` path. It verifies active-Unit action-gauge accounting, `userTouchCondition` preparation, turn-result display/wait, the explicit user-touch signal, result-panel hide, battle-music stop request and final scene-event flush. The fixture covers the supported move-only/no-combat branch; it does not claim every combat/area branch or a complete mission is playable.

GitHub Actions [#47810904489](https://github.com/metastigma-translations/Eustrath/actions/runs/47810904489) passed **720 tests with one expected external-archive skip** and Python compileall. This end-to-end connection is the basis for the current functional score of **36.9% overall / Stage 2 62.85%**; the PP11 Heal callback remains a separately documented addition without its own score increment.


## Player-selected MassAttack integration — 2026-12-07

The active player MassAttack UI is now connected for generic area weapon IDs 1–6:

- `prepare_focused_mass_attack_aim_mode(...)` mirrors `setMassAttackAimMode`: hide the action area, disable field menu, show the area-attack menu, obtain active Unit cellPosition and the separate `MapUiController.focusCell`, call `massAttackAreaWithAimPoint:`, and request `MapEffectView.setMassAttackFrom:attackArea:` / button enablement.
- `update_focused_mass_attack_aim(...)` mirrors `FocusedMapUiStateMassAttackAim.moveFocusToCell:` → `updateMassAttackAttackMenu`; it recomputes the view-owned AttackArea from the latest map-controller focus. It does not write `GameStage.focusCell`.
- `execute_focused_command_area_attack(...)` mirrors the selected-button branch: `UIButton.isSelected`, read `effectView.massAttackArea.attackArea`, `GameStage.setAttackArea:`, `endUserTurn`, then `areaAttack`. The headless result producer consumes that selected AttackArea, preserves `liveUnits` order, skips only the attacker, and does not apply the AI scorer's candidate search, gain calculation, or >3-unit guard. It validates all deterministic roll inputs before queuing records and uses the existing one-shot resource / didAttack / turn-finished / finishAreaAttack path.
- The non-player `GameStage.areaAttack` generic branch remains on the separately tested AI nil-target aim route; it is not substituted with the view-owned player AttackArea. The result report leaves AI gain unset for the player path.
- The ID0 Arch Thunder button branch is deliberately excluded from this adapter. Its `MapUiController.focusCell` → `GameStage.focusCell` ownership transfer is still not proven; the new adapter rejects it before mutating state.

An end-to-end regression covers three BigBang targets, 0x30-byte result queuing, one weapon resource handoff, signal ordering and the subsequent `finishAreaAttack` consumer. CI [#47814824917](https://github.com/metastigma-translations/Eustrath/actions/runs/47814824917) passed **728 tests with one expected external-archive skip** and Python compileall. This is deterministic headless composition, not rendered UI, real waits or app-process execution. The current weighted status is **37.0% overall / Stage 2 63.10%**; Arch Thunder focus transfer and full mission replay remain open.


### 2026-12-07 — full generic player MassAttack turn-presentation integration

The three-target BigBang ID4 regression now continues beyond `finishAreaAttack` using the same runtime state. It invokes `finish_turn_before_user_touch(...)`, verifies that the area queue and one-shot resource handoff are cleared before the user-touch wait, confirms the turn-results screen is prepared, explicitly calls `signal_user_touch()`, and then invokes `finish_turn_presentation(...)`. The test verifies the final result hide and `turn_presentation_completed` / scene-event flush ordering.

The full selected generic player path is therefore covered from `MassAttackAim` focus creation/update through selected `commandAreaAttack:`, result production, weapon resource consumption, `finishAreaAttack`, active-Unit finish-turn accounting, turn-results wait, user-touch signal and final presentation. It does not cover Arch Thunder ID0's separate focus-cell transfer, real rendered UI/audio, OS thread scheduling or a complete early mission.

GitHub Actions [#47815645365](https://github.com/metastigma-translations/Eustrath/actions/runs/47815645365) passed **728 tests** with one expected external-archive skip and Python compileall. Current weighted project status: **37.1% overall / Stage 2 63.35%**.
