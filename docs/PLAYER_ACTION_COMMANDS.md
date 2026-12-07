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
| `MapUiController.useAbility:` | `0x453c0` | The callback calls `Unit.makeUnitVisible:` for the active Unit, resolves `GameStage.activeUnit` and `GameStage.activePilot`, calls `Pilot.activatePP:` with the selected index, calls `FieldMapScreen.unitStatusChanged:`, issues `_DLWaitTime(0x33333333)`, then calls `resumeUserInteraction`. | This is the actual PP activation edge. The selected ability index must be carried from the panel callback; opening the panel is not consumption. |
| `commandAreaAttack:` | `0x460e4` | Play sound `0x16`; inspect the sender button's `isSelected`. If not selected, inspect `activeUnit.areaWeaponId` and switch to `FocusedMapUiStateArchThunderAim` for ID 0 or `FocusedMapUiStateMassAttackAim` otherwise. If selected, read the current `mapScreen.effectView.massAttackArea` when the non-Arch-Thunder branch applies, send `GameStage.setAttackArea:` (nil for the Arch Thunder branch), call `FieldMapScreen.endUserTurn`, then call `GameStage.areaAttack`. | The first press only enters aim mode. The second/selected press is the actual confirmation path. The current headless generic-area producer's AI nil-target aim search is not equivalent by evidence to the player's selected `effectView.massAttackArea`; do not substitute it for that selected area. Arch Thunder's `FieldMapScreen.focusCell` to `GameStage.focusCell` handoff also needs explicit proof. |

## Aim-state behavior

The focused aim states are distinct from the default and UnitMenu states. Both `FocusedMapUiStateArchThunderAim.tappedCell:withController:` and `FocusedMapUiStateMassAttackAim.tappedCell:withController:` are empty (`bx lr`); a tap alone does not confirm the selected target/area. Their `moveFocusToCell:withController:` implementations forward to the superclass and then the controller's `setFocusOnCell:`. Preserve this distinction when adding aim-state traces.

For the Arch Thunder path, do not assume that `FieldMapScreen.focusCell` and `GameStage.focusCell` are interchangeable. The area producer reads `GameStage.focusCell` before setting the class-global `Unit.archThunderAimPoint`. Record the transfer only after the actual setter/call path is verified.

## Existing headless building blocks

The current branch already contains useful state-changing leaves:

- **Movement:** `HeadlessScenarioRuntime.calculate_unit_mobility_map(...)` builds the mobility/occupancy map from native `Map.unitList`; `apply_mobility_map_path(...)` reconstructs and applies the logical route. `apply_resolved_movement_path(...)` records each `setCellPosition:` without rendering animation. `Map.canReachCell:` must be represented by the native cell-mobility result (reachable iff its value is nonzero), not by an independent distance heuristic.
- **Repair:** `tools.ai_repair.apply_game_stage_repair(state, repair_unit_name)` implements the shared `GameStage.repairUnit:` / `Unit.repair:` state effects, including HP restoration, eligible ally XP/Will changes, repair PP cleanup and `did_repair`. The player callback still needs its exact `endUserTurn` and `signalTurnFinished` wrapper/order.
- **PP activation:** `tools.pilot_info.activate_pilot_pp(state, pilot_name, ability_index)` implements `Pilot.activatePP:`, including the special PP 7 and PP 11 branches and Will cost. The UI adapter must use the active Pilot and the selected index from `MapUiController.useAbility:`.
- **Ordinary battle:** the existing Battle/attack-result/finish-turn leaves are downstream building blocks. They must be entered only from the actual attack-panel confirmation path, not from `commandAttack` itself.
- **Area attack:** `HeadlessScenarioRuntime.area_attack(...)` already composes supported GameStage area-result/resource/turn-signal work for its modeled branches. It must not be used as proof that player-selected aim geometry is implemented until `attackArea`, active `areaWeaponId`, aim position, and target order are passed through the same confirmed path as the original callback.

## Safe implementation order

1. **Move callback:** connect the controller's focus cell to the existing native mobility-map builder; check the target through cell mobility; apply the decoded backpointer path; then set `did_move` and record the UI/audio requests in native order. Add both reachable and unreachable-cell tests.
2. **Repair callback:** wrap the existing repair leaf with the recovered player callback order, then signal `turnFinishedCondition`. Test HP/XP/Will/PP effects and signal ordering.
3. **Ability callback:** represent panel opening separately from its selection callback; connect the selected index to `activate_pilot_pp`; preserve PP 7 / PP 11 special cases and UI resume requests.
4. **Attack panel:** recover the panel's confirmation selector and its handoff into `enterBattle` / `Battle.showBattleScene`; do not set `didAttack` at the panel-open boundary.
5. **Area attack:** first resolve the player-selected `massAttackArea` and Arch Thunder focus-cell handoff; only then connect the confirmation callback to the already implemented area-result core.

## Current boundary

This document records reverse-engineered callback behavior and implementation constraints; it does not claim that these five player callbacks have been wired into the runtime. In particular, do not mark a command complete from a UI event request alone. Each new adapter needs focused tests for state mutations, selector order, failure/no-op branches, and the correct turn-finished signal boundary.

The existing project status remains **36.3% overall** (Stage 2: **61.3%**). This research note does not by itself change the weighted completion estimate.
