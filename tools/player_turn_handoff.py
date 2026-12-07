"""Headless trace of GameStage.startPlayerTurn through the initial UI input edge.

The original Objective-C callback starts the player-facing map UI, refreshes
its unit/focus state, and forwards the focused cell to MapUiController. This
module records those verified selector requests without pretending to render
the interface or execute a player command.
"""
from __future__ import annotations

from dataclasses import dataclass

from tools.runtime_state import Position, RuntimeState
from tools.turn_progression import TurnStartReport


@dataclass(frozen=True)
class PlayerTurnHandoffStep:
    """One selector sent by the native startPlayerTurn UI handoff."""

    method: str
    argument_source: str | None = None
    argument_value: int | None = None


@dataclass(frozen=True)
class PlayerTurnHandoffReport:
    """Verified startPlayerTurn trace, ending at the UI input callback."""

    active_unit: str
    pilot_name: str
    is_ally: bool
    focus_pointer_style: int
    active_unit_list: tuple[str, ...]
    focus_cell_source: str
    focus_cell: Position
    input_callback_requested: bool
    input_action_executed: bool
    steps: tuple[PlayerTurnHandoffStep, ...]


def prepare_start_player_turn_handoff(
    state: RuntimeState,
    dispatch_report: TurnStartReport,
) -> PlayerTurnHandoffReport:
    """Build the native startPlayerTurn trace after a matching playATurn.

    The report intentionally stops at ``MapUiController.tappedCell:``. The
    dynamic UI-state implementation decides what the tap means; no player
    movement, attack, command script or UI rendering is guessed here.
    """
    if not isinstance(dispatch_report, TurnStartReport):
        raise ValueError("startPlayerTurn requires a TurnStartReport from playATurn")
    if dispatch_report.dispatch_selector != "startPlayerTurn":
        raise ValueError("playATurn did not select startPlayerTurn")
    if (
        dispatch_report.player_controlled is not True
        or dispatch_report.auto_play_mode is not False
    ):
        raise ValueError(
            "startPlayerTurn requires a player-controlled Pilot with autoPlayMode disabled"
        )
    if (
        dispatch_report.action_flags_reset is not True
        or dispatch_report.wait_condition_prepared is not True
    ):
        raise ValueError("startPlayerTurn requires the completed playATurn prefix")

    stage = state.stage
    active_name = stage.active_unit
    if active_name != dispatch_report.active_unit:
        raise ValueError("startPlayerTurn dispatch no longer matches GameStage.activeUnit")
    if not isinstance(active_name, str) or not active_name:
        raise ValueError("GameStage.activeUnit must be a non-empty unit name")

    unit = state.units.get(active_name)
    if unit is None:
        raise ValueError(f"active Unit {active_name!r} is not loaded")
    if unit.pilot_name is None or unit.pilot_name != dispatch_report.pilot_name:
        raise ValueError("startPlayerTurn dispatch no longer matches active Unit.pilot")
    pilot = state.pilots.get(unit.pilot_name)
    if pilot is None:
        raise ValueError(
            f"active Unit {active_name!r} references unloaded Pilot {unit.pilot_name!r}"
        )
    if pilot.player_controlled is not True:
        raise ValueError("active Pilot is no longer player-controlled")
    faction = pilot.faction
    if isinstance(faction, bool) or not isinstance(faction, int):
        raise ValueError(f"active Pilot {pilot.name!r} faction is unresolved")
    if not isinstance(unit.cell_position, Position):
        raise ValueError(f"active Unit {active_name!r} has no resolved cellPosition")
    if any(flag is not False for flag in (stage.did_move, stage.did_attack, stage.did_repair)):
        raise ValueError("startPlayerTurn requires the playATurn action flags to remain reset")
    if stage.turn_finished_condition_signaled is not False:
        raise ValueError("startPlayerTurn requires turnFinishedCondition to remain unsignaled")

    live_units = stage.live_units
    if not isinstance(live_units, list) or any(
        not isinstance(name, str) or not name for name in live_units
    ):
        raise ValueError("GameStage.liveUnits must be a resolved ordered Unit-name list")
    if active_name not in live_units:
        raise ValueError("active Unit is not present in GameStage.liveUnits")
    missing_live_units = [name for name in live_units if name not in state.units]
    if missing_live_units:
        raise ValueError(
            "GameStage.liveUnits references unloaded Units: "
            + ", ".join(missing_live_units)
        )

    # Unit.isAllyUnit (0xe450) delegates to Pilot.isAlly (0xb610):
    # faction 0 yields YES; faction 1 yields NO. The screen selects style 1/2.
    is_ally = faction == 0
    focus_pointer_style = 1 if is_ally else 2
    steps: list[PlayerTurnHandoffStep] = [
        PlayerTurnHandoffStep("+[DarkTouch darkTouch]"),
        PlayerTurnHandoffStep("-[DarkTouch takeSnapshot]"),
        PlayerTurnHandoffStep("-[FieldMapScreen beginUserTurn]"),
        PlayerTurnHandoffStep("-[MapUiController beginUserTurn]"),
        PlayerTurnHandoffStep("-[FieldMapScreen showFieldInfo]"),
        PlayerTurnHandoffStep("-[FieldMapScreen showUnitInfo]"),
        PlayerTurnHandoffStep("-[FieldMapScreen resumeUserInteraction]"),
        PlayerTurnHandoffStep("+[DarkTouch tutorialPanel]"),
        PlayerTurnHandoffStep("-[FieldMapScreen fieldTutorialName]"),
        PlayerTurnHandoffStep(
            "-[TutorialPanel maybeShowTutorial:]",
            argument_source="FieldMapScreen.fieldTutorialName",
        ),
        PlayerTurnHandoffStep("-[FieldMapScreen turnStarted]"),
        PlayerTurnHandoffStep("-[TurnResultPanel reset]"),
    ]

    def append_focus_active_unit() -> None:
        steps.extend((
            PlayerTurnHandoffStep("-[FieldMapScreen focusActiveUnit]"),
            PlayerTurnHandoffStep("-[FieldMapScreen setFocusPointerEffect:]", argument_value=0),
            PlayerTurnHandoffStep("-[FieldMapScreen activeUnit]"),
            PlayerTurnHandoffStep("-[Unit isAllyUnit]"),
            PlayerTurnHandoffStep(
                "-[FieldMapScreen setFocusPointerStyle:]",
                argument_value=focus_pointer_style,
            ),
            PlayerTurnHandoffStep("-[MapUiController setFocusOnActiveUnit]"),
        ))

    # FieldMapScreen.turnStarted resets the result panel, focuses once, then
    # refreshes ActiveUnitList from GameStage.liveUnits in native array order.
    append_focus_active_unit()
    steps.extend((
        PlayerTurnHandoffStep(
            "-[ActiveUnitList setActiveUnitList:]",
            argument_source="GameStage.liveUnits",
        ),
        PlayerTurnHandoffStep("-[FieldMapScreen focusAndActivateActiveUnit]"),
    ))
    # focusAndActivateActiveUnit focuses a second time before forwarding the
    # FieldMapScreen.focusCell CGPoint to the dynamic MapUiController.
    append_focus_active_unit()
    steps.append(PlayerTurnHandoffStep(
        "-[MapUiController tappedCell:]",
        argument_source="FieldMapScreen.focusCell",
    ))

    return PlayerTurnHandoffReport(
        active_unit=active_name,
        pilot_name=pilot.name,
        is_ally=is_ally,
        focus_pointer_style=focus_pointer_style,
        active_unit_list=tuple(live_units),
        focus_cell_source="FieldMapScreen.focusCell",
        focus_cell=unit.cell_position,
        input_callback_requested=True,
        input_action_executed=False,
        steps=tuple(steps),
    )


def execute_start_player_turn_handoff(
    state: RuntimeState,
    dispatch_report: TurnStartReport,
) -> PlayerTurnHandoffReport:
    """Append the verified selector trace to RuntimeState.scene_events.

    This must follow ``HeadlessScenarioRuntime.prepare_active_unit_turn`` (or
    its lower-level equivalent) and consumes that most recent dispatch request
    exactly once. It records UI and input requests only; it does not execute
    MapUiController's dynamic UI-state behavior.
    """
    report = prepare_start_player_turn_handoff(state, dispatch_report)
    last_dispatch_index = next((
        index for index in range(len(state.scene_events) - 1, -1, -1)
        if state.scene_events[index].get("type") == "native_turn_dispatch_requested"
    ), None)
    if last_dispatch_index is None:
        raise ValueError("startPlayerTurn has no preceding playATurn dispatch request")
    dispatch_event = state.scene_events[last_dispatch_index]
    if (
        dispatch_event.get("selector") != "startPlayerTurn"
        or dispatch_event.get("active_unit") != report.active_unit
        or dispatch_event.get("pilot") != report.pilot_name
    ):
        raise ValueError("latest playATurn dispatch does not match this startPlayerTurn report")
    if any(
        event.get("type") == "native_player_turn_callback_step_requested"
        and event.get("dispatch_event_index") == last_dispatch_index
        for event in state.scene_events[last_dispatch_index + 1:]
    ):
        raise ValueError("startPlayerTurn callback was already traced for this dispatch")

    state.scene_events.append({
        "type": "native_player_turn_callback_started",
        "method": "GameStage.startPlayerTurn",
        "active_unit": report.active_unit,
        "pilot": report.pilot_name,
        "dispatch_event_index": last_dispatch_index,
        "focus_pointer_style": report.focus_pointer_style,
        "focus_cell_source": report.focus_cell_source,
    })
    for ordinal, step in enumerate(report.steps, start=1):
        event: dict[str, object] = {
            "type": "native_player_turn_callback_step_requested",
            "method": step.method,
            "active_unit": report.active_unit,
            "pilot": report.pilot_name,
            "dispatch_event_index": last_dispatch_index,
            "ordinal": ordinal,
            "total_steps": len(report.steps),
        }
        if step.argument_source is not None:
            event["argument_source"] = step.argument_source
        if step.argument_value is not None:
            event["argument_value"] = step.argument_value
        if step.method == "-[ActiveUnitList setActiveUnitList:]":
            event["unit_names"] = list(report.active_unit_list)
        state.scene_events.append(event)

    state.scene_events.append({
        "type": "native_player_turn_input_handoff_requested",
        "method": "MapUiController.tappedCell:",
        "active_unit": report.active_unit,
        "pilot": report.pilot_name,
        "focus_cell_source": report.focus_cell_source,
        "focus_cell": {"x": report.focus_cell.x, "y": report.focus_cell.y},
        "input_action_executed": False,
        "dispatch_event_index": last_dispatch_index,
    })
    return report
