# Player-turn UI handoff

## Scope

This is the first headless continuation of the `GameStage.playATurn` player dispatch. It reconstructs the verified `GameStage.startPlayerTurn` selector sequence through the request to `MapUiController.tappedCell:`. It does not execute the dynamic map-UI state handler, render UI, consume a player tap, or choose a movement/attack command.

## Native evidence

Original ARMv7 Mach-O methods and IMPs:

- `GameStage.startPlayerTurn`: IMP `0x17f75` / Thumb `0x17f74`.
- `FieldMapScreen.beginUserTurn`: IMP `0x2f151` / Thumb `0x2f150`.
- `FieldMapScreen.turnStarted`: IMP `0x2f595` / Thumb `0x2f594`.
- `FieldMapScreen.focusActiveUnit`: IMP `0x2f8c5` / Thumb `0x2f8c4`.
- `FieldMapScreen.focusAndActivateActiveUnit`: IMP `0x30a4d` / Thumb `0x30a4c`.
- `FieldMapScreen.showFieldInfo`: IMP `0x2fcbd` / Thumb `0x2fcbc`.
- `FieldMapScreen.showUnitInfo`: IMP `0x2fd29` / Thumb `0x2fd28`.
- `FieldMapScreen.resumeUserInteraction`: IMP `0x2f1d1` / Thumb `0x2f1d0`.
- `Unit.isAllyUnit`: IMP `0xe451` / Thumb `0xe450`; `Pilot.isAlly`: IMP `0xb611` / Thumb `0xb610`.
- `MapUiController.setFocusOnActiveUnit`: IMP `0x45359` / Thumb `0x45358`.
- `MapUiController.tappedCell:`: IMP `0x45005` / Thumb `0x45004`; `FocusedMapUiController.tappedCell:` is `0x45f4d` / `0x45f4c`, and `OpenMapUiController.tappedCell:` is `0x48571` / `0x48570`.

`GameStage.startPlayerTurn` sends these top-level messages in order:

1. `+[DarkTouch darkTouch]`, then `-[DarkTouch takeSnapshot]`.
2. `-[FieldMapScreen beginUserTurn]`.
3. `-[FieldMapScreen turnStarted]`.
4. `-[FieldMapScreen focusAndActivateActiveUnit]`.

`FieldMapScreen.beginUserTurn` expands into `MapUiController.beginUserTurn`, `showFieldInfo`, `showUnitInfo`, `resumeUserInteraction`, then `DarkTouch.tutorialPanel` and `TutorialPanel.maybeShowTutorial:` using `FieldMapScreen.fieldTutorialName`.

`FieldMapScreen.turnStarted` resets `TurnResultPanel`, calls `focusActiveUnit`, then calls `ActiveUnitList.setActiveUnitList:` with `GameStage.liveUnits` in native order. Each `focusActiveUnit` call sends `setFocusPointerEffect:0`, obtains the current active Unit, asks `Unit.isAllyUnit`, sets focus-pointer style 1 for faction 0 or 2 otherwise, and calls `MapUiController.setFocusOnActiveUnit`. `focusAndActivateActiveUnit` repeats that focus operation and forwards `FieldMapScreen.focusCell` to `MapUiController.tappedCell:`.

The active `MapUiController` is a dynamic object (the binary contains focused and open controller variants). The helper deliberately retains the selector boundary instead of guessing its concrete class or executing its current UI-state implementation. The actual CGPoint returned by `FieldMapScreen.focusCell` is also not synthesized from `Unit.cellPosition`.

## Headless usage

After preparing the native `playATurn` prefix:

```python
from tools.player_turn_handoff import execute_start_player_turn_handoff

dispatch = runtime.prepare_active_unit_turn(auto_play_mode=False)
handoff = execute_start_player_turn_handoff(runtime.state, dispatch)
```

`execute_start_player_turn_handoff` validates that the latest dispatch selected a player-controlled Pilot with autoplay disabled, that the active Unit/Pilot and live-unit ordering still match, and that turn action flags remain reset. It records the ordered selector requests in `RuntimeState.scene_events` exactly once per dispatch. `PlayerTurnHandoffReport.input_callback_requested` is true, while `input_action_executed` remains false.

## Verified boundary and remaining work

The handoff ends at the request for `MapUiController.tappedCell:` with source `FieldMapScreen.focusCell`; its CGPoint is recorded as unresolved. No movement, attacks, ability use, command scripts, action flags, or turn-finished signaling are changed. The dynamic focused/open UI-state behavior, initial action menu, player movement/attack/ability policy, and subsequent player-turn completion remain outstanding.

Focused tests: `python -m unittest tests.test_player_turn_handoff -v`.

Full local validation on the supplied checkout with the original Stage01 archive root set: 692 tests passed, zero skipped; `python -m compileall -q tools tests` passed. The original Stage01 `.isn` and `.fd` files remain external and are not committed.
