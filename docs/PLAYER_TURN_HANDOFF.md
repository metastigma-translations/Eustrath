# Player-turn UI handoff

## Scope

This is the first headless continuation after the native `GameStage.playATurn` player dispatch. It reconstructs the verified `GameStage.startPlayerTurn` selector sequence through `MapUiController.tappedCell:` and resolves the tap point to the active Unit's cell. The next explicitly gated focused/default UI-state callback is documented separately in [FOCUSED_MAP_UI_STATE.md](FOCUSED_MAP_UI_STATE.md).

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
- `MapUiController.tappedCell:`: IMP `0x45005` / Thumb `0x45004`.
- `FocusedMapUiController.tappedCell:`: IMP `0x45f4d` / Thumb `0x45f4c`; `OpenMapUiController.tappedCell:`: IMP `0x48571` / Thumb `0x48570`.

`GameStage.startPlayerTurn` sends these top-level messages in order:

1. `+[DarkTouch darkTouch]`, then `-[DarkTouch takeSnapshot]`.
2. `-[FieldMapScreen beginUserTurn]`.
3. `-[FieldMapScreen turnStarted]`.
4. `-[FieldMapScreen focusAndActivateActiveUnit]`.

`FieldMapScreen.beginUserTurn` expands into `MapUiController.beginUserTurn`, `showFieldInfo`, `showUnitInfo`, `resumeUserInteraction`, then `DarkTouch.tutorialPanel` and `TutorialPanel.maybeShowTutorial:` using `FieldMapScreen.fieldTutorialName`.

`FieldMapScreen.turnStarted` resets `TurnResultPanel`, calls `focusActiveUnit`, then calls `ActiveUnitList.setActiveUnitList:` with `GameStage.liveUnits` in native order. Each `focusActiveUnit` call sends `setFocusPointerEffect:0`, obtains the active Unit, asks `Unit.isAllyUnit`, sets focus-pointer style 1 for faction 0 or 2 otherwise, and calls `MapUiController.setFocusOnActiveUnit`.

`focusAndActivateActiveUnit` performs the focus operation again, then forwards `FieldMapScreen.focusCell` to `MapUiController.tappedCell:`. The focus coordinate is not guessed: `MapUiController.setFocusOnActiveUnit` reads `GameStage.activeUnit.cellPosition` and sends it through `setFocusOnCell:` to `FieldMapScreen`. Therefore, at this handoff boundary, `focusCell` is the active Unit's resolved `Position`.

The active `MapUiController` class remains dynamic: the binary contains focused and open controller variants. The handoff helper preserves that uncertainty rather than choosing a concrete controller class.

## Headless usage

After preparing the native `playATurn` prefix:

```python
from tools.player_turn_handoff import execute_start_player_turn_handoff

dispatch = runtime.prepare_active_unit_turn(auto_play_mode=False)
handoff = execute_start_player_turn_handoff(runtime.state, dispatch)
```

`execute_start_player_turn_handoff` validates that the latest dispatch selected a player-controlled Pilot with autoplay disabled, that the active Unit/Pilot and live-unit ordering still match, that the Unit position is resolved, and that turn action flags remain reset. It records the ordered selector requests and the resolved focus cell in `RuntimeState.scene_events` exactly once per dispatch. `input_callback_requested` is true; `input_action_executed` remains false.

## Verified boundary and remaining work

The handoff ends at the request for `MapUiController.tappedCell:` with `focusCell == activeUnit.cellPosition`. For the explicitly resolved `FocusedMapUiController` / `FocusedMapUiStateDefault` path, [FOCUSED_MAP_UI_STATE.md](FOCUSED_MAP_UI_STATE.md) documents the subsequent native first-Unit-at-cell lookup and UnitMenu / UnitInfo transition. The open-controller branch remains separate. No movement, attacks, ability use, action flags, command scripts, or turn-finished signaling are changed by this handoff.

Focused tests: `python -m unittest tests.test_player_turn_handoff -v`.

Full local validation on the supplied checkout with the original Stage01 archive root set: **702 tests passed, zero skipped**; `python -m compileall -q tools tests` passed. The original Stage01 `.isn` and `.fd` files remain external and are not committed.
