# Focused map UI default tap state

## Scope

This continues the `startPlayerTurn` handoff only when the host explicitly resolves the dynamic object as `FocusedMapUiController` with current state `FocusedMapUiStateDefault`. The controller/state are not inferred from a generic `MapUiController.tappedCell:` request. The `OpenMapUiController` family remains separate.

The headless callback follows `showDefaultMenu` through selected-Unit lookup and the native state transition. It records UI/selector requests; it does not render panels, mutate gameplay, or issue player commands.

## Native evidence

Recovered ARMv7 Thumb method bodies:

- `FocusedMapUiController.beginUserTurn`: `0x46508`; sends `showUnitMenu`, obtains `+[FocusedMapUiState stateDefault]`, and calls `changeToUiState:`.
- `FocusedMapUiController.tappedCell:`: `0x45f4c`; loads current `uiState` and forwards the tapped point/controller to `tappedCell:withController:`.
- `FocusedMapUiStateDefault.tappedCell:withController:`: `0x457a8`; calls `showDefaultMenu`, then `updateBasicInfoPanels`.
- `FocusedMapUiController.showDefaultMenu`: `0x46700`.
- `MapUiController.selectFocusedUnit`: `0x45248`; assigns `selectedUnit = focusedUnit`.
- `MapUiController.focusedUnit`: `0x45268`; delegates to `FieldMapScreen.focusedUnit`.
- `FieldMapScreen.focusedUnit`: `0x2f3e8`; gets the Map and calls `Map.unitAtCell:` with `FieldMapScreen.focusCell`.
- `Map.unitAtCell:`: IMP `0xa0dd` / Thumb `0xa0dc`; scans the Map Unit collection in its existing order and returns the first matching `cellPosition`, or nil.
- `FocusedMapUiController.changeToUiState:`: `0x46428`; stores the new state and sends its `beginWithController:` callback.
- `FocusedMapUiState.beginWithController:`: `0x45520`; sends `centralizeFocusCell` to the controller.

`showDefaultMenu` first sends `selectFocusedUnit`, then compares the result with `GameStage.activeUnit`:

1. If selectedUnit is non-nil and differs from activeUnit, it obtains `+[FocusedMapUiState stateUnitInfo]` and switches state. `FocusedMapUiStateUnitInfo.beginWithController:` (`0x45ab8`) calls the superclass begin, `showActionAreaOfSelectedUnit`, `disableFieldMenu`, then `showCancelButton`.
2. If selectedUnit is nil or is activeUnit, it gets `+[SoundManager soundManager]`, plays sound **0x21 (33)**, assigns `selectedUnit = activeUnit`, obtains `+[FocusedMapUiState stateUnitMenu]`, and switches state. `FocusedMapUiStateUnitMenu.beginWithController:` (`0x45a28`) calls the superclass begin, `showActionAreaOfSelectedUnit`, `showBasicUnitMenu`, then `updateUnitMenu`.

The preceding `startPlayerTurn` path resolves the focus position: `focusAndActivateActiveUnit` repeats `focusActiveUnit`, which reaches `MapUiController.setFocusOnActiveUnit` (`0x45358`). That reads `GameStage.activeUnit.cellPosition` and sends `setFocusOnCell:`. Thus the `FieldMapScreen.focusCell` handed to `tappedCell:` is the active Unit's cell. The native `Map.unitAtCell:` scan still uses Map Unit order, so a preceding co-located Unit can be selected and take the UnitInfo branch.

`FocusedMapUiStateUnitMenu.tappedCell:withController:` is empty (`bx lr` at `0x45494`): tapping the map while already in this state does not perform unit selection. Button actions are separate controller callbacks.

## Headless usage

After `execute_start_player_turn_handoff(state, dispatch_report)`:

```python
from tools.focused_map_ui_state import execute_focused_default_tapped_cell

report = execute_focused_default_tapped_cell(
    runtime.state,
    controller_class="FocusedMapUiController",
    current_state_class="FocusedMapUiStateDefault",
)
```

The concrete controller and current-state names are required. The helper validates the preceding player-turn dispatch, active Unit/Pilot and focus position; it also requires every Unit in `GameStage.map_units` (runtime Map.unitList) to have a resolved `cellPosition`. It selects the first map-list match, then records the exact branch through `updateBasicInfoPanels`. Repeated callbacks are rejected.

The active-Unit branch requests sound 0x21 and switches to UnitMenu. If another Unit is first at the focus cell, it switches to UnitInfo without the sound. The report returns `focused_unit`, `selected_unit`, `next_state`, `sound_id`, resolved `focus_cell`, and the ordered selector requests.

## Boundary

This is a deterministic selector/request trace, not rendered UI execution. `showDefaultMenu`, `showActionAreaOfSelectedUnit`, `showBasicUnitMenu`, `updateUnitMenu`, `disableFieldMenu`, `showCancelButton`, and `updateBasicInfoPanels` are requests only. Their internal view mutation/rendering and button enablement logic are not executed. The OpenMap controller/state family, UnitMenu button callbacks, Focused non-default states, player movement/attack/ability commands, and subsequent player-turn completion remain outstanding.

Focused tests: `python -m unittest tests.test_focused_map_ui_state -v`.

Local validation on the supplied checkout with `EUSTRATH_ORIGINAL_ARCHIVE_ROOT` pointing to the extracted original archive: **702 tests passed, zero skipped**, including the original Stage01 `.isn` + `.fd` source-backed regression; `python -m compileall -q tools tests` passed. Original game files remain outside Git.
