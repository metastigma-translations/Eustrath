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
| `commandRepair` | `0x46208` | Call `FieldMapScreen.endUserTurn`; resolve `focusedUnit`; call `GameStage.repairUnit:`; call `GameStage.signalTurnFinished`. | This is a real repair action and immediately signals the active turn as finished. Do not model it as merely opening a repair panel. |
| `commandUseAbility` | `0x46274` | Obtain the SoundManager and play `0x1a`; call `disableUserInteraction`; resolve `GameStage.activePilot`; call `FieldMapScreen.showAbilityPanel:` with that Pilot. | This only opens the ability panel. It does not activate a PP. |
| `MapUiController.useAbility:` | `0x453c0` | The callback resolves `GameStage.activeUnit`, calls `FieldMapScreen.makeUnitVisible:` for that Unit, resolves `GameStage.activePilot`, calls `Pilot.activatePP:` with the selected index, resolves the active Unit again for `FieldMapScreen.unitStatusChanged:`, issues `_DLWaitTime(0x33333333)`, then calls `resumeUserInteraction`. | This is the actual PP activation edge. The selected ability index must be carried from the panel callback; opening the panel is not consumption. |
| `commandAreaAttack:` | `0x460e4` | Play sound `0x16`; inspect the sender button's `isSelected`. If not selected, inspect `activeUnit.areaWeaponId` and switch to `FocusedMapUiStateArchThunderAim` for ID 0 or `FocusedMapUiStateMassAttackAim` otherwise. If selected, read the current `mapScreen.effectView.massAttackArea` when the non-Arch-Thunder branch applies, send `GameStage.setAttackArea:` (nil for the Arch Thunder branch), call `FieldMapScreen.endUserTurn`, then call `GameStage.areaAttack`. | The first press only enters aim mode. The second/selected press is the actual confirmation path. The current headless generic-area producer's AI nil-target aim search is not equivalent by evidence to the player's selected `effectView.massAttackArea`; do not substitute it for that selected area. Arch Thunder's `FieldMapScreen.focusCell` to `GameStage.focusCell` handoff also needs explicit proof. |

## Aim-state behavior

The focused aim states are distinct from the default and UnitMenu states. Both `FocusedMapUiStateArchThunderAim.tappedCell:withController:` and `FocusedMapUiStateMassAttackAim.tappedCell:withController:` are empty (`bx lr`); a tap alone does not confirm the selected target/area. Their `moveFocusToCell:withController:` implementations forward to the superclass and then the controller's `setFocusOnCell:`. Preserve this distinction when adding aim-state traces.

For the Arch Thunder path, do not assume that `FieldMapScreen.focusCell` and `GameStage.focusCell` are interchangeable. The area producer reads `GameStage.focusCell` before setting the class-global `Unit.archThunderAimPoint`. Record the transfer only after the actual setter/call path is verified.

## Existing headless building blocks

The current branch now has headless adapters in `tools/player_action_callbacks.py`, with the following supported boundaries:

- **Movement — connected:** `execute_focused_command_move(...)` calls `HeadlessScenarioRuntime.calculate_unit_mobility_map(...)`, applies the native `Map.canReachCell:` gate using cell mobility `> 0`, then uses `apply_mobility_map_path(...)` to update each logical `setCellPosition:`. It sets `didMove` and records interaction enable/disable and `FocusedMapUiStateUnitMoved` requests in native order. Animation and playback are not simulated.
- **Repair — connected:** `execute_focused_command_repair(...)` wraps `apply_game_stage_repair(...)` with `FieldMapScreen.endUserTurn`, the focused-unit lookup and `GameStage.signalTurnFinished`. It applies HP/eligible ally XP/Will/repair-PP effects and signals the turn condition after the repair.
- **PP activation — connected:** `execute_focused_command_use_ability(...)` records only the sound / interaction-disable / ability-panel request. The separate `execute_map_ui_use_ability(...)` callback requires the selected index, records `FieldMapScreen.makeUnitVisible:`, calls `activate_pilot_pp(...)`, updates unit status and resumes interaction. PP 7 and PP 11 special cases and Will cost remain in the shared native helper.
- **Ordinary battle — panel boundary only:** `execute_focused_command_attack(...)` sets `GameStage.opponentUnit` and requests `FieldMapScreen.showAttackPanel:0`. It intentionally does not create a `Battle`, set `didAttack`, consume resources or apply damage. The attack-panel confirmation selector is still unresolved.
- **Area attack — aim entry only:** `begin_focused_area_attack_aim(...)` reproduces the first, unselected button press and selects Arch Thunder Aim for ID 0 or Mass Attack Aim otherwise. The selected-button confirmation path remains unimplemented. `effectView.massAttackArea`, target ordering and the Arch Thunder `FieldMapScreen.focusCell` → `GameStage.focusCell` transfer must be supplied to the existing result core; the AI nil-target area search is not a substitute.

## Safe implementation order

1. **Move callback:** connect the controller's focus cell to the existing native mobility-map builder; check the target through cell mobility; apply the decoded backpointer path; then set `did_move` and record the UI/audio requests in native order. Add both reachable and unreachable-cell tests.
2. **Repair callback:** wrap the existing repair leaf with the recovered player callback order, then signal `turnFinishedCondition`. Test HP/XP/Will/PP effects and signal ordering.
3. **Ability callback:** represent panel opening separately from its selection callback; connect the selected index to `activate_pilot_pp`; preserve PP 7 / PP 11 special cases and UI resume requests.
4. **Attack panel:** recover the panel's confirmation selector and its handoff into `enterBattle` / `Battle.showBattleScene`; do not set `didAttack` at the panel-open boundary.
5. **Area attack:** first resolve the player-selected `massAttackArea` and Arch Thunder focus-cell handoff; only then connect the confirmation callback to the already implemented area-result core.

## Current boundary

This document records the reverse-engineered callbacks and the current adapters. Move and repair now execute their supported logical state transitions; attack stops at the panel request; ability-panel opening and PP activation are separate callbacks; area attack stops after entering aim mode. Do not mark the remaining command paths complete from a UI event request alone. The six regression tests in `tests/test_player_action_callbacks.py` cover reachable/unreachable movement, repair/signal ordering, attack-panel separation, PP-panel/application separation and both aim states. Attack-panel confirmation and selected area confirmation still need dedicated state-changing adapters and tests.

The existing project status remains **36.3% overall** (Stage 2: **61.3%**). This research note does not by itself change the weighted completion estimate.


## Adapter validation — 2026-12-07

The new player-action callback module and tests are on the PR branch. GitHub Actions run [#47801796923](https://github.com/metastigma-translations/Eustrath/actions/runs/47801796923) passed **708 tests** with one expected opt-in source-archive skip; the Python compile step passed. The source-backed Stage01 regression was not run on the public CI runner because the original archive is retained outside Git and unavailable there.
