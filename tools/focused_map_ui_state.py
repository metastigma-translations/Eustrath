"""Headless trace for the native FocusedMapUiStateDefault map-tap branch."""
from __future__ import annotations

from dataclasses import dataclass

from tools.runtime_state import Position, RuntimeState


FOCUSED_CONTROLLER_CLASS = "FocusedMapUiController"
FOCUSED_DEFAULT_STATE_CLASS = "FocusedMapUiStateDefault"
FOCUSED_UNIT_MENU_STATE_CLASS = "FocusedMapUiStateUnitMenu"
FOCUSED_UNIT_INFO_STATE_CLASS = "FocusedMapUiStateUnitInfo"
SOUND_ID_UNIT_MENU_OPEN = 0x21


@dataclass(frozen=True)
class FocusedDefaultTapReport:
    active_unit: str
    pilot_name: str
    focused_unit: str | None
    selected_unit: str
    next_state: str
    sound_id: int | None
    dispatch_event_index: int
    controller_class: str
    state_class: str
    focus_cell_source: str
    focus_cell: Position
    focus_cell_resolved: bool
    player_action_executed: bool
    requested_selectors: tuple[str, ...]


def _resolve_handoff(state: RuntimeState):
    index = next((
        i for i in range(len(state.scene_events) - 1, -1, -1)
        if state.scene_events[i].get("type")
        == "native_player_turn_input_handoff_requested"
    ), None)
    if index is None:
        raise ValueError("focused default tap has no preceding player-turn input handoff")
    handoff = state.scene_events[index]
    if (
        handoff.get("method") != "MapUiController.tappedCell:"
        or handoff.get("focus_cell_source") != "FieldMapScreen.focusCell"
        or handoff.get("input_action_executed") is not False
    ):
        raise ValueError("preceding player-turn input handoff is not a valid tappedCell request")

    active = handoff.get("active_unit")
    pilot = handoff.get("pilot")
    dispatch_index = handoff.get("dispatch_event_index")
    cell = handoff.get("focus_cell")
    if not isinstance(active, str) or not active:
        raise ValueError("player-turn input handoff has no resolved active Unit")
    if not isinstance(pilot, str) or not pilot:
        raise ValueError("player-turn input handoff has no resolved Pilot")
    if (
        isinstance(dispatch_index, bool)
        or not isinstance(dispatch_index, int)
        or not 0 <= dispatch_index < index
    ):
        raise ValueError("player-turn input handoff has no valid dispatch event reference")
    if not isinstance(cell, dict):
        raise ValueError("player-turn input handoff has no resolved focusCell CGPoint")
    x, y = cell.get("x"), cell.get("y")
    if any(isinstance(v, bool) or not isinstance(v, int) for v in (x, y)):
        raise ValueError("player-turn input handoff focusCell CGPoint is malformed")

    dispatch = state.scene_events[dispatch_index]
    if (
        dispatch.get("type") != "native_turn_dispatch_requested"
        or dispatch.get("selector") != "startPlayerTurn"
        or dispatch.get("active_unit") != active
        or dispatch.get("pilot") != pilot
    ):
        raise ValueError("player-turn input handoff no longer matches its startPlayerTurn dispatch")
    unit = state.units.get(active)
    if (
        state.stage.active_unit != active
        or unit is None
        or unit.pilot_name != pilot
        or unit.cell_position != Position(x, y)
    ):
        raise ValueError("focusCell no longer matches the active Unit/Pilot position")
    return index, handoff, dispatch_index, Position(x, y)


def execute_focused_default_tapped_cell(
    state: RuntimeState,
    *,
    controller_class: str,
    current_state_class: str,
) -> FocusedDefaultTapReport:
    """Trace showDefaultMenu, native Unit lookup and its exact next UI state.

    The concrete controller and current state must be supplied by the host.
    The method reproduces Map.unitAtCell:'s first-match Map.unitList scan. It
    records UI selector requests only; no movement, attack or player action is
    executed and no Objective-C view method is rendered.
    """
    if controller_class != FOCUSED_CONTROLLER_CLASS:
        raise ValueError("focused default tap requires the resolved FocusedMapUiController class")
    if current_state_class != FOCUSED_DEFAULT_STATE_CLASS:
        raise ValueError("focused default tap requires the resolved FocusedMapUiStateDefault state")

    handoff_index, handoff, dispatch_index, focus_cell = _resolve_handoff(state)
    active = str(handoff["active_unit"])
    pilot = str(handoff["pilot"])
    if any(
        event.get("type") == "native_focused_default_tap_step_requested"
        and event.get("handoff_event_index") == handoff_index
        for event in state.scene_events[handoff_index + 1:]
    ):
        raise ValueError("focused default tap callback was already traced for this input handoff")

    map_units = state.stage.map_units
    if not isinstance(map_units, list) or not map_units:
        raise ValueError("Map.unitList must be a non-empty resolved Unit-name list")
    if active not in map_units:
        raise ValueError("active Unit is not present in Map.unitList")
    for name in map_units:
        if not isinstance(name, str) or not name:
            raise ValueError("Map.unitList contains an unresolved Unit reference")
        unit = state.units.get(name)
        if unit is None:
            raise ValueError(f"Map.unitList references unloaded Unit {name!r}")
        if not isinstance(unit.cell_position, Position):
            raise ValueError(f"Map.unitList Unit {name!r} has unresolved cellPosition")

    # Native Map.unitAtCell: scans UnitList in its existing order and returns
    # the first Unit whose cellPosition is equal to the supplied CGPoint.
    focused = next((
        name for name in map_units
        if state.units[name].cell_position == focus_cell
    ), None)
    if focused is not None and focused != active:
        next_state = FOCUSED_UNIT_INFO_STATE_CLASS
        selected = focused
        sound_id = None
        branch = (
            "+[FocusedMapUiState stateUnitInfo]",
            "-[FocusedMapUiController changeToUiState:]",
            "-[FocusedMapUiStateUnitInfo beginWithController:]",
            "-[FocusedMapUiState beginWithController:]",
            "-[FocusedMapUiController centralizeFocusCell]",
            "-[FocusedMapUiController showActionAreaOfSelectedUnit]",
            "-[FocusedMapUiController disableFieldMenu]",
            "-[FocusedMapUiController showCancelButton]",
        )
    else:
        # showDefaultMenu assigns selectedUnit = activeUnit in this branch.
        next_state = FOCUSED_UNIT_MENU_STATE_CLASS
        selected = active
        sound_id = SOUND_ID_UNIT_MENU_OPEN
        branch = (
            "+[SoundManager soundManager]",
            "-[SoundManager playSound:]",
            "+[FocusedMapUiState stateUnitMenu]",
            "-[FocusedMapUiController changeToUiState:]",
            "-[FocusedMapUiStateUnitMenu beginWithController:]",
            "-[FocusedMapUiState beginWithController:]",
            "-[FocusedMapUiController centralizeFocusCell]",
            "-[FocusedMapUiController showActionAreaOfSelectedUnit]",
            "-[FocusedMapUiController showBasicUnitMenu]",
            "-[FocusedMapUiController updateUnitMenu]",
        )

    selectors = (
        "-[FocusedMapUiController tappedCell:]",
        "-[FocusedMapUiStateDefault tappedCell:withController:]",
        "-[FocusedMapUiController showDefaultMenu]",
        "-[MapUiController selectFocusedUnit]",
        "-[MapUiController focusedUnit]",
        "-[FieldMapScreen focusedUnit]",
        "-[Map unitAtCell:]",
        *branch,
        "-[FocusedMapUiController updateBasicInfoPanels]",
    )
    state.scene_events.append({
        "type": "native_focused_default_tap_started",
        "method": "-[FocusedMapUiController tappedCell:]",
        "state_method": "-[FocusedMapUiStateDefault tappedCell:withController:]",
        "active_unit": active,
        "pilot": pilot,
        "controller_class": controller_class,
        "current_state_class": current_state_class,
        "handoff_event_index": handoff_index,
        "dispatch_event_index": dispatch_index,
        "focus_cell_source": "FieldMapScreen.focusCell",
        "focus_cell": {"x": focus_cell.x, "y": focus_cell.y},
        "focused_unit": focused,
        "selected_unit": selected,
        "next_state": next_state,
        "sound_id": sound_id,
    })
    for ordinal, selector in enumerate(selectors, start=1):
        event: dict[str, object] = {
            "type": "native_focused_default_tap_step_requested",
            "method": selector,
            "active_unit": active,
            "pilot": pilot,
            "controller_class": controller_class,
            "current_state_class": current_state_class,
            "handoff_event_index": handoff_index,
            "dispatch_event_index": dispatch_index,
            "ordinal": ordinal,
            "total_steps": len(selectors),
            "input_action_executed": False,
        }
        if selector == "-[Map unitAtCell:]":
            event.update({
                "focus_cell": {"x": focus_cell.x, "y": focus_cell.y},
                "map_unit_order": list(map_units),
                "result_unit": focused,
            })
        elif selector == "-[MapUiController selectFocusedUnit]":
            event["selected_unit"] = focused
        elif selector == "-[FocusedMapUiController changeToUiState:]":
            event["next_state"] = next_state
        elif selector == "-[SoundManager playSound:]":
            event["sound_id"] = SOUND_ID_UNIT_MENU_OPEN
        elif selector == "-[FocusedMapUiController updateBasicInfoPanels]":
            event.update({
                "selected_unit": selected,
                "focused_unit": focused,
                "next_state": next_state,
            })
        state.scene_events.append(event)

    state.scene_events.append({
        "type": "native_focused_default_tap_completed",
        "active_unit": active,
        "pilot": pilot,
        "focused_unit": focused,
        "selected_unit": selected,
        "next_state": next_state,
        "sound_id": sound_id,
        "focus_cell": {"x": focus_cell.x, "y": focus_cell.y},
        "player_action_executed": False,
        "handoff_event_index": handoff_index,
        "dispatch_event_index": dispatch_index,
    })
    return FocusedDefaultTapReport(
        active_unit=active,
        pilot_name=pilot,
        focused_unit=focused,
        selected_unit=selected,
        next_state=next_state,
        sound_id=sound_id,
        dispatch_event_index=dispatch_index,
        controller_class=controller_class,
        state_class=current_state_class,
        focus_cell_source="FieldMapScreen.focusCell",
        focus_cell=focus_cell,
        focus_cell_resolved=True,
        player_action_executed=False,
        requested_selectors=selectors,
    )
