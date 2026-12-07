"""Headless adapters for verified FocusedMapUiController player callbacks.

Panel/aim preparation remains separate from gameplay mutation. Rendering,
input widgets, sound playback and blocking waits stay host responsibilities.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from tools.ai_repair import apply_game_stage_repair
from tools.pilot_info import activate_pilot_pp
from tools.runtime_state import Position, RuntimeState


SOUND_ID_PLAYER_COMMAND = 0x16
SOUND_ID_USE_ABILITY_PANEL = 0x1A
UI_STATE_UNIT_MOVED = "FocusedMapUiStateUnitMoved"
UI_STATE_ARCH_THUNDER_AIM = "FocusedMapUiStateArchThunderAim"
UI_STATE_MASS_ATTACK_AIM = "FocusedMapUiStateMassAttackAim"
WAIT_ARGUMENT_ABILITY_CALLBACK = 0x33333333


@dataclass(frozen=True)
class PlayerMoveCommandReport:
    active_unit: str
    focus_cell: Position
    sound_id: int
    reachable: bool
    movement_path: tuple[Position, ...]
    did_move: bool
    next_state: str | None
    requested_selectors: tuple[str, ...]


@dataclass(frozen=True)
class PlayerRepairCommandReport:
    active_unit: str
    repair_target: str
    repair_application: Any
    turn_finished_condition_signaled: bool
    requested_selectors: tuple[str, ...]


@dataclass(frozen=True)
class PlayerAttackPanelCommandReport:
    active_unit: str
    opponent_unit: str
    sound_id: int
    attack_panel_argument: int
    battle_created: bool
    did_attack: bool | None
    requested_selectors: tuple[str, ...]


@dataclass(frozen=True)
class PlayerAbilityPanelCommandReport:
    active_unit: str
    active_pilot: str
    sound_id: int
    panel_requested: bool
    requested_selectors: tuple[str, ...]


@dataclass(frozen=True)
class PlayerAbilityUseReport:
    active_unit: str
    active_pilot: str
    ability_index: int
    activation: Any
    wait_argument: int
    interaction_resumed: bool
    requested_selectors: tuple[str, ...]


@dataclass(frozen=True)
class PlayerAreaAimCommandReport:
    active_unit: str
    area_weapon_id: int
    next_state: str
    sound_id: int
    selected_button: bool
    requested_selectors: tuple[str, ...]


def _position(value: Position | tuple[int, int], label: str) -> Position:
    if isinstance(value, Position):
        point = value
    elif isinstance(value, tuple) and len(value) == 2:
        x, y = value
        if (
            isinstance(x, bool) or isinstance(y, bool)
            or not isinstance(x, int) or not isinstance(y, int)
        ):
            raise ValueError(f"{label} must contain two integer coordinates")
        point = Position(x, y)
    else:
        raise ValueError(f"{label} must be Position or an (x, y) tuple")
    return point


def _active_unit(state: RuntimeState):
    name = state.stage.active_unit
    if not isinstance(name, str) or not name:
        raise ValueError("GameStage.activeUnit is unresolved")
    unit = state.units.get(name)
    if unit is None:
        raise ValueError(f"active Unit {name!r} is not loaded")
    return name, unit


def _focused_unit(state: RuntimeState, name: str):
    if not isinstance(name, str) or not name:
        raise ValueError("focused Unit is unresolved")
    unit = state.units.get(name)
    if unit is None:
        raise ValueError(f"focused Unit {name!r} is not loaded")
    if name not in state.stage.map_units:
        raise ValueError(f"focused Unit {name!r} is not present in native Map.unitList")
    return unit


def _step(
    state: RuntimeState,
    command: str,
    method: str,
    *,
    native_effect_applied: bool = False,
    **details: object,
) -> None:
    state.scene_events.append({
        "type": "native_focused_player_command_step",
        "command": command,
        "method": method,
        "native_effect_applied": native_effect_applied,
        **details,
    })


def _sound(state: RuntimeState, command: str, sound_id: int) -> tuple[str, str]:
    selectors = (
        "+[SoundManager soundManager]",
        "-[SoundManager playSound:]",
    )
    _step(state, command, selectors[0])
    _step(
        state, command, selectors[1],
        sound_id=sound_id,
        sound_playback_simulated=False,
    )
    return selectors


def execute_focused_command_move(
    runtime: Any,
    terrain_types: list[int] | tuple[int, ...],
    width: int,
    height: int,
    focus_cell: Position | tuple[int, int],
    *,
    mobility: int | None = None,
    movement_type: int | None = None,
) -> PlayerMoveCommandReport:
    """Execute the logical part of FocusedMapUiController.commandMove.

    The native reachability result is taken from the same mobility map used to
    reconstruct Map.canReachCell:. Unreachable input only plays the command
    sound; reachable input applies the backpointer route, sets didMove, and
    records the native UI-state requests. Animation and sound are not played.
    """
    state = runtime.state
    if not isinstance(state, RuntimeState):
        raise ValueError("runtime.state must be a RuntimeState")
    active_name, unit = _active_unit(state)
    if active_name not in state.stage.map_units:
        raise ValueError("active Unit is not present in native Map.unitList")
    if unit.cell_position is None:
        raise ValueError("active Unit cellPosition is unresolved")
    target = _position(focus_cell, "focus_cell")
    if state.stage.did_move is True:
        raise ValueError("active Unit has already completed its move action")

    selectors = list(_sound(state, "commandMove", SOUND_ID_PLAYER_COMMAND))
    mobility_map = runtime.calculate_unit_mobility_map(
        active_name, terrain_types, width, height,
        mobility=mobility, movement_type=movement_type,
    )
    remaining = mobility_map.remaining_at(target)
    reachable = remaining > 0
    selectors.append("-[Map canReachCell:]")
    _step(
        state, "commandMove", "-[Map canReachCell:]",
        focus_cell={"x": target.x, "y": target.y},
        remaining_mobility=remaining,
        reachable=reachable,
    )
    if not reachable:
        state.scene_events.append({
            "type": "native_player_move_command_completed",
            "active_unit": active_name,
            "focus_cell": {"x": target.x, "y": target.y},
            "reachable": False,
            "did_move": state.stage.did_move,
            "gameplay_action_executed": False,
        })
        return PlayerMoveCommandReport(
            active_unit=active_name,
            focus_cell=target,
            sound_id=SOUND_ID_PLAYER_COMMAND,
            reachable=False,
            movement_path=(),
            did_move=bool(state.stage.did_move),
            next_state=None,
            requested_selectors=tuple(selectors),
        )

    selectors.extend((
        "-[FieldMapScreen disableUserInteraction]",
        "-[Map moveUnit:toCell:]",
        "-[GameStage setDidMove:]",
        "-[FieldMapScreen enableUserInteraction]",
        "-[FocusedMapUiController changeToUiState:]",
        "+[FocusedMapUiState stateUnitMoved]",
    ))
    _step(state, "commandMove", selectors[-6])
    _step(
        state, "commandMove", selectors[-5],
        focus_cell={"x": target.x, "y": target.y},
        active_unit=active_name,
    )
    path = tuple(runtime.apply_mobility_map_path(active_name, mobility_map, target))
    state.stage.did_move = True
    _step(
        state, "commandMove", selectors[-4],
        native_effect_applied=True,
        value=True,
    )
    _step(state, "commandMove", selectors[-3])
    _step(
        state, "commandMove", selectors[-2],
        native_effect_applied=False,
        next_state=UI_STATE_UNIT_MOVED,
    )
    _step(state, "commandMove", selectors[-1], next_state=UI_STATE_UNIT_MOVED)
    state.scene_events.append({
        "type": "native_player_move_command_completed",
        "active_unit": active_name,
        "focus_cell": {"x": target.x, "y": target.y},
        "movement_path": [{"x": point.x, "y": point.y} for point in path],
        "reachable": True,
        "did_move": True,
        "next_state": UI_STATE_UNIT_MOVED,
        "gameplay_action_executed": True,
        "visual_animation_simulated": False,
    })
    return PlayerMoveCommandReport(
        active_unit=active_name,
        focus_cell=target,
        sound_id=SOUND_ID_PLAYER_COMMAND,
        reachable=True,
        movement_path=path,
        did_move=True,
        next_state=UI_STATE_UNIT_MOVED,
        requested_selectors=tuple(selectors),
    )


def execute_focused_command_attack(
    state: RuntimeState,
    focused_unit_name: str,
) -> PlayerAttackPanelCommandReport:
    """Execute only commandAttack's opponent selection / attack-panel handoff.

    The native callback does not create a Battle or resolve an attack. This
    adapter therefore sets opponentUnit and records showAttackPanel:NO only.
    """
    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    active_name, _active = _active_unit(state)
    _focused_unit(state, focused_unit_name)
    selectors = list(_sound(state, "commandAttack", SOUND_ID_PLAYER_COMMAND))
    selectors.append("-[FocusedMapUiController hideActionArea]")
    _step(state, "commandAttack", selectors[-1])
    selectors.extend((
        "-[MapUiController focusedUnit]",
        "-[GameStage setOpponentUnit:]",
        "-[FieldMapScreen showAttackPanel:]",
    ))
    _step(
        state, "commandAttack", selectors[-3],
        focused_unit=focused_unit_name,
    )
    state.stage.opponent_unit = focused_unit_name
    _step(
        state, "commandAttack", selectors[-2],
        native_effect_applied=True,
        opponent_unit=focused_unit_name,
    )
    _step(
        state, "commandAttack", selectors[-1],
        native_effect_applied=False,
        argument=0,
        panel_rendered=False,
    )
    state.scene_events.append({
        "type": "native_player_attack_panel_requested",
        "active_unit": active_name,
        "opponent_unit": focused_unit_name,
        "argument": 0,
        "battle_created": False,
        "did_attack": state.stage.did_attack,
    })
    return PlayerAttackPanelCommandReport(
        active_unit=active_name,
        opponent_unit=focused_unit_name,
        sound_id=SOUND_ID_PLAYER_COMMAND,
        attack_panel_argument=0,
        battle_created=False,
        did_attack=state.stage.did_attack,
        requested_selectors=tuple(selectors),
    )


def execute_focused_command_repair(
    state: RuntimeState,
    focused_unit_name: str,
) -> PlayerRepairCommandReport:
    """Execute commandRepair through repairUnit: and signalTurnFinished."""
    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    active_name, _active = _active_unit(state)
    _focused_unit(state, focused_unit_name)
    if state.stage.turn_finished_condition_signaled:
        raise ValueError("turnFinishedCondition is already signaled for this turn")

    selectors = ["-[FieldMapScreen endUserTurn]"]
    _step(state, "commandRepair", selectors[-1])
    selectors.append("-[MapUiController focusedUnit]")
    _step(state, "commandRepair", selectors[-1], focused_unit=focused_unit_name)
    selectors.append("-[GameStage repairUnit:]")
    repair = apply_game_stage_repair(state, focused_unit_name)
    _step(
        state, "commandRepair", selectors[-1],
        native_effect_applied=True,
        active_unit=active_name,
        repair_target=focused_unit_name,
        hp_restored=repair.hp_restored,
    )
    selectors.append("-[GameStage signalTurnFinished]")
    state.stage.turn_finished_condition_signaled = True
    state.scene_events.append({
        "type": "native_condition_signaled",
        "method": "signalTurnFinished",
        "condition": "turnFinishedCondition",
        "source": "FocusedMapUiController.commandRepair",
        "predicate": True,
    })
    _step(
        state, "commandRepair", selectors[-1],
        native_effect_applied=True,
        condition="turnFinishedCondition",
    )
    state.scene_events.append({
        "type": "native_player_repair_command_completed",
        "active_unit": active_name,
        "repair_target": focused_unit_name,
        "turn_finished_condition_signaled": True,
    })
    return PlayerRepairCommandReport(
        active_unit=active_name,
        repair_target=focused_unit_name,
        repair_application=repair,
        turn_finished_condition_signaled=True,
        requested_selectors=tuple(selectors),
    )


def execute_focused_command_use_ability(
    state: RuntimeState,
) -> PlayerAbilityPanelCommandReport:
    """Open the active Pilot ability panel; this does not activate a PP."""
    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    active_name, active = _active_unit(state)
    pilot_name = active.pilot_name
    if not isinstance(pilot_name, str) or not pilot_name:
        raise ValueError("active Unit's Pilot is unresolved")
    if pilot_name not in state.pilots:
        raise ValueError(f"active Unit references unloaded Pilot {pilot_name!r}")

    selectors = list(_sound(state, "commandUseAbility", SOUND_ID_USE_ABILITY_PANEL))
    selectors.append("-[FieldMapScreen disableUserInteraction]")
    _step(state, "commandUseAbility", selectors[-1])
    selectors.append("-[FieldMapScreen showAbilityPanel:]")
    _step(
        state, "commandUseAbility", selectors[-1],
        active_pilot=pilot_name,
        panel_rendered=False,
    )
    state.scene_events.append({
        "type": "native_player_ability_panel_requested",
        "active_unit": active_name,
        "active_pilot": pilot_name,
        "sound_id": SOUND_ID_USE_ABILITY_PANEL,
        "pp_activated": False,
    })
    return PlayerAbilityPanelCommandReport(
        active_unit=active_name,
        active_pilot=pilot_name,
        sound_id=SOUND_ID_USE_ABILITY_PANEL,
        panel_requested=True,
        requested_selectors=tuple(selectors),
    )


def execute_map_ui_use_ability(
    state: RuntimeState,
    ability_index: int,
) -> PlayerAbilityUseReport:
    """Execute the selected ability callback MapUiController.useAbility:."""
    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    active_name, active = _active_unit(state)
    pilot_name = active.pilot_name
    if not isinstance(pilot_name, str) or not pilot_name:
        raise ValueError("active Unit's Pilot is unresolved")
    pilot = state.pilots.get(pilot_name)
    if pilot is None:
        raise ValueError(f"active Unit references unloaded Pilot {pilot_name!r}")
    if isinstance(ability_index, bool) or not isinstance(ability_index, int) or not 0 <= ability_index < 15:
        raise ValueError("Pilot.activatePP: ability index must be an integer in 0..14")

    selectors = [
        "-[GameStage activeUnit]",
        "-[FieldMapScreen makeUnitVisible:]",
        "-[GameStage activePilot]",
        "-[Pilot activatePP:]",
        "-[GameStage activeUnit]",
        "-[FieldMapScreen unitStatusChanged:]",
        "_DLWaitTime",
        "-[FieldMapScreen resumeUserInteraction]",
    ]
    _step(state, "useAbility:", selectors[0], active_unit=active_name)
    _step(
        state, "useAbility:", selectors[1],
        unit=active_name,
        visual_visibility_simulated=False,
    )
    _step(state, "useAbility:", selectors[2], active_pilot=pilot_name)
    activation = activate_pilot_pp(state, pilot_name, ability_index)
    _step(
        state, "useAbility:", selectors[3],
        native_effect_applied=True,
        pilot=pilot_name,
        ability_index=ability_index,
    )
    _step(state, "useAbility:", selectors[4], active_unit=active_name)
    _step(
        state, "useAbility:", selectors[5],
        unit=active_name,
        status_update_rendered=False,
    )
    _step(
        state, "useAbility:", selectors[6],
        wait_argument=WAIT_ARGUMENT_ABILITY_CALLBACK,
        blocking_wait_simulated=False,
    )
    _step(state, "useAbility:", selectors[7])
    state.scene_events.append({
        "type": "native_player_ability_use_completed",
        "active_unit": active_name,
        "active_pilot": pilot_name,
        "ability_index": ability_index,
        "pp_activated": True,
        "interaction_resumed": True,
        "wait_argument": WAIT_ARGUMENT_ABILITY_CALLBACK,
    })
    return PlayerAbilityUseReport(
        active_unit=active_name,
        active_pilot=pilot_name,
        ability_index=ability_index,
        activation=activation,
        wait_argument=WAIT_ARGUMENT_ABILITY_CALLBACK,
        interaction_resumed=True,
        requested_selectors=tuple(selectors),
    )


def begin_focused_area_attack_aim(
    state: RuntimeState,
    area_weapon_id: int,
) -> PlayerAreaAimCommandReport:
    """Execute only the first, unselected commandAreaAttack: button press.

    The caller must pass the value obtained from the active Unit's native
    areaWeaponId getter. A selected-button confirmation is deliberately not
    implemented here: the player massAttackArea shape and Arch Thunder focus
    handoff must be wired to the existing result core first.
    """
    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    active_name, _active = _active_unit(state)
    if isinstance(area_weapon_id, bool) or not isinstance(area_weapon_id, int):
        raise ValueError("area_weapon_id must be a resolved integer")
    next_state = (
        UI_STATE_ARCH_THUNDER_AIM
        if area_weapon_id == 0
        else UI_STATE_MASS_ATTACK_AIM
    )
    selectors = list(_sound(state, "commandAreaAttack:", SOUND_ID_PLAYER_COMMAND))
    selectors.extend((
        "-[UIButton isSelected]",
        "-[GameStage activeUnit]",
        "-[Unit areaWeaponId]",
        "-[FocusedMapUiController changeToUiState:]",
        (
            "+[FocusedMapUiState stateArchThunderAim]"
            if area_weapon_id == 0
            else "+[FocusedMapUiState stateMassAttackAim]"
        ),
    ))
    _step(state, "commandAreaAttack:", selectors[-5], selected=False)
    _step(state, "commandAreaAttack:", selectors[-4], active_unit=active_name)
    _step(state, "commandAreaAttack:", selectors[-3], area_weapon_id=area_weapon_id)
    _step(
        state, "commandAreaAttack:", selectors[-2],
        next_state=next_state,
        native_effect_applied=False,
    )
    _step(state, "commandAreaAttack:", selectors[-1], next_state=next_state)
    state.scene_events.append({
        "type": "native_player_area_attack_aim_requested",
        "active_unit": active_name,
        "area_weapon_id": area_weapon_id,
        "selected_button": False,
        "next_state": next_state,
        "aim_cell_committed": False,
        "area_attack_executed": False,
    })
    return PlayerAreaAimCommandReport(
        active_unit=active_name,
        area_weapon_id=area_weapon_id,
        next_state=next_state,
        sound_id=SOUND_ID_PLAYER_COMMAND,
        selected_button=False,
        requested_selectors=tuple(selectors),
    )
