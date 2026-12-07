"""Headless trace for the verified focused/default map-tap state callback.

This is deliberately not the open-map controller or a complete player command
handler. The caller must provide the concrete Objective-C controller and state
classes already resolved by the host; this module never guesses the dynamic UI
class. It records the two verified requests made by the default focused state.
"""
from __future__ import annotations

from dataclasses import dataclass

from tools.runtime_state import RuntimeState


FOCUSED_CONTROLLER_CLASS = "FocusedMapUiController"
FOCUSED_DEFAULT_STATE_CLASS = "FocusedMapUiStateDefault"


@dataclass(frozen=True)
class FocusedDefaultTapReport:
    """Result of dispatching one tap to the known focused/default state."""

    active_unit: str
    pilot_name: str
    dispatch_event_index: int
    controller_class: str
    state_class: str
    focus_cell_source: str
    focus_cell_resolved: bool
    player_action_executed: bool
    requested_selectors: tuple[str, ...]


def execute_focused_default_tapped_cell(
    state: RuntimeState,
    *,
    controller_class: str,
    current_state_class: str,
) -> FocusedDefaultTapReport:
    """Record the native FocusedMapUiStateDefault tap callback.

    Required class names are explicit evidence supplied by the caller. The
    dynamic MapUiController class is not assumed to be Focused, and this helper
    rejects every controller/state combination except the exact recovered
    focused/default branch.

    The Thumb body at 0x457a8 receives the controller from its final argument
    and sends, in order, showDefaultMenu and updateBasicInfoPanels. The tap
    CGPoint itself is not inspected by this method, but its source remains
    recorded as unresolved by the preceding startPlayerTurn handoff.
    """
    if controller_class != FOCUSED_CONTROLLER_CLASS:
        raise ValueError(
            "focused default tap requires the resolved FocusedMapUiController class"
        )
    if current_state_class != FOCUSED_DEFAULT_STATE_CLASS:
        raise ValueError(
            "focused default tap requires the resolved FocusedMapUiStateDefault state"
        )

    handoff_index = next((
        index for index in range(len(state.scene_events) - 1, -1, -1)
        if state.scene_events[index].get("type")
        == "native_player_turn_input_handoff_requested"
    ), None)
    if handoff_index is None:
        raise ValueError("focused default tap has no preceding player-turn input handoff")

    handoff = state.scene_events[handoff_index]
    if (
        handoff.get("method") != "MapUiController.tappedCell:"
        or handoff.get("focus_cell_source") != "FieldMapScreen.focusCell"
        or handoff.get("input_action_executed") is not False
    ):
        raise ValueError("preceding player-turn input handoff is not a valid tappedCell request")
    active_unit = handoff.get("active_unit")
    pilot_name = handoff.get("pilot")
    dispatch_event_index = handoff.get("dispatch_event_index")
    if not isinstance(active_unit, str) or not active_unit:
        raise ValueError("player-turn input handoff has no resolved active Unit")
    if not isinstance(pilot_name, str) or not pilot_name:
        raise ValueError("player-turn input handoff has no resolved Pilot")
    if (
        isinstance(dispatch_event_index, bool)
        or not isinstance(dispatch_event_index, int)
        or not 0 <= dispatch_event_index < handoff_index
    ):
        raise ValueError("player-turn input handoff has no valid dispatch event reference")

    dispatch = state.scene_events[dispatch_event_index]
    if (
        dispatch.get("type") != "native_turn_dispatch_requested"
        or dispatch.get("selector") != "startPlayerTurn"
        or dispatch.get("active_unit") != active_unit
        or dispatch.get("pilot") != pilot_name
    ):
        raise ValueError("player-turn input handoff no longer matches its startPlayerTurn dispatch")

    if any(
        event.get("type") == "native_focused_default_tap_step_requested"
        and event.get("handoff_event_index") == handoff_index
        for event in state.scene_events[handoff_index + 1:]
    ):
        raise ValueError("focused default tap callback was already traced for this input handoff")

    selectors = (
        "-[FocusedMapUiController tappedCell:]",
        "-[FocusedMapUiStateDefault tappedCell:withController:]",
        "-[FocusedMapUiController showDefaultMenu]",
        "-[FocusedMapUiController updateBasicInfoPanels]",
    )
    state.scene_events.append({
        "type": "native_focused_default_tap_started",
        "method": "-[FocusedMapUiController tappedCell:]",
        "state_method": "-[FocusedMapUiStateDefault tappedCell:withController:]",
        "active_unit": active_unit,
        "pilot": pilot_name,
        "controller_class": controller_class,
        "current_state_class": current_state_class,
        "handoff_event_index": handoff_index,
        "dispatch_event_index": dispatch_event_index,
        "focus_cell_source": handoff["focus_cell_source"],
        "focus_cell_resolved": handoff.get("focus_cell") is not None,
    })
    for ordinal, selector in enumerate(selectors, start=1):
        state.scene_events.append({
            "type": "native_focused_default_tap_step_requested",
            "method": selector,
            "active_unit": active_unit,
            "pilot": pilot_name,
            "controller_class": controller_class,
            "current_state_class": current_state_class,
            "handoff_event_index": handoff_index,
            "dispatch_event_index": dispatch_event_index,
            "ordinal": ordinal,
            "total_steps": len(selectors),
            "input_action_executed": False,
        })

    return FocusedDefaultTapReport(
        active_unit=active_unit,
        pilot_name=pilot_name,
        dispatch_event_index=dispatch_event_index,
        controller_class=controller_class,
        state_class=current_state_class,
        focus_cell_source=handoff["focus_cell_source"],
        focus_cell_resolved=handoff.get("focus_cell") is not None,
        player_action_executed=False,
        requested_selectors=selectors,
    )
