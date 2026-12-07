# Focused map UI default tap state

## Scope

This continues the player-turn handoff only when the host has explicitly resolved the dynamic UI object as `FocusedMapUiController` with its current state `FocusedMapUiStateDefault`. The branch is not inferred from the generic `MapUiController.tappedCell:` request, and the `OpenMapUiController` / `OpenMapUiStateDefault` path remains separate.

## Native evidence

Recovered ARMv7 Thumb method bodies:

- `FocusedMapUiController.beginUserTurn`: `0x46508`. It sends `showUnitMenu`, obtains `+[FocusedMapUiState stateDefault]`, then sends `changeToUiState:` with that state. Therefore a known Focused controller entering a user turn initializes its current state to the focused default state.
- `FocusedMapUiController.tappedCell:`: `0x45f4c`. It reads its current `uiState` ivar and forwards the tapped point plus controller to `-[FocusedMapUiState tappedCell:withController:]`.
- `FocusedMapUiStateDefault.tappedCell:withController:`: `0x457a8`. The method sends two messages to the supplied controller in this exact order: `showDefaultMenu`, then `updateBasicInfoPanels`.
- `FocusedMapUiController.showDefaultMenu`: `0x46700`; its internals are not expanded by this trace.
- `MapUiController.updateBasicInfoPanels`: `0x451b8`.

The method body at `0x457a8` was resolved through its Objective-C selector references: the first is `showDefaultMenu`, the second is `updateBasicInfoPanels`. The generic focused-controller tap body dispatches to the current UI state, so the state-specific callback is a separate step after `MapUiController.tappedCell:`.

## Headless usage

After `execute_start_player_turn_handoff(state, dispatch_report)` has appended the `native_player_turn_input_handoff_requested` boundary:

```python
from tools.focused_map_ui_state import execute_focused_default_tapped_cell

report = execute_focused_default_tapped_cell(
    runtime.state,
    controller_class="FocusedMapUiController",
    current_state_class="FocusedMapUiStateDefault",
)
```

The concrete controller and current-state class names are required arguments. Any other class combination fails closed. The helper also validates the prior `startPlayerTurn` dispatch reference and rejects duplicate callback execution.

It records the dynamic controller dispatch, the `FocusedMapUiStateDefault.tappedCell:withController:` callback, then the two controller requests. The `FieldMapScreen.focusCell` CGPoint remains unresolved; the default-state method's observed body does not inspect it.

## Boundary

This is a selector/request trace, not rendered UI execution. `showDefaultMenu` is recorded as a request; the internal menu-building logic, unit selection behavior, controller UI mutations, and `updateBasicInfoPanels` rendering are not executed. The open-controller/default-state family, focused non-default states, player movement/attack/ability policy, and subsequent player-turn lifecycle remain outstanding.

Focused tests: `python -m unittest tests.test_focused_map_ui_state -v`.

Local validation on the supplied checkout with `EUSTRATH_ORIGINAL_ARCHIVE_ROOT` pointing at the extracted original archive: **699 tests passed, zero skipped**, including the original Stage01 source-backed regression; `python -m compileall -q tools tests` passed. The original `.isn` and `.fd` files remain outside Git.
