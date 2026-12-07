"""Headless adapters for verified FocusedMapUiController player callbacks.

Panel/aim preparation remains separate from gameplay mutation. Rendering,
input widgets, sound playback and blocking waits stay host responsibilities.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from typing import Any

from tools.ai_repair import apply_game_stage_repair
from tools.attack_result import adjusted_hp
from tools.ai_expectation import native_weapon_for_attack
from tools.ai_psychics import (
    evaluate_native_ai_use_aim_against_unit,
    evaluate_native_ai_use_elude_and_fortify_against_unit,
    evaluate_native_ai_use_strengthen_against_unit,
    evaluate_native_ai_use_veto_against_unit,
)
from tools.combat_resources import unit_area_weapon_selection, unit_is_area_weapon, unit_is_weapon_available
from tools.pilot_info import activate_pilot_pp, pilot_cancel_temp_act_pp
from tools.runtime_state import ArchThunderAimState, AttackAreaState, Position, RuntimeState
from tools.combat_calculation import area_weapon_range, arch_thunder_ranges
from tools.attack_area_geometry import resolve_mass_attack_area_shape
from tools.unit_movement_stats import active_pp_level, calculate_max_hp
from tools.validate_maps import FieldTypeGrid


SOUND_ID_PLAYER_COMMAND = 0x16
SOUND_ID_USE_ABILITY_PANEL = 0x1A
UI_STATE_UNIT_MOVED = "FocusedMapUiStateUnitMoved"
UI_STATE_ARCH_THUNDER_AIM = "FocusedMapUiStateArchThunderAim"
UI_STATE_MASS_ATTACK_AIM = "FocusedMapUiStateMassAttackAim"
WAIT_ARGUMENT_ABILITY_CALLBACK = 0x33333333
WAIT_ARGUMENT_HEAL_CALLBACK = 0x3FD33333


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
class PlayerFinishTurnCommandReport:
    sound_id: int
    turn_finished_condition_signaled: bool
    requested_selectors: tuple[str, ...]


@dataclass(frozen=True)
class PlayerHealCommandReport:
    active_unit: str
    heal_target: str
    active_pilot: str
    ability_index: int
    ability_level: int
    hp_before: int
    hp_after: int
    hp_restored: int
    will_power_before: int
    will_power_after: int
    wait_argument: int
    activation: Any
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


@dataclass(frozen=True)
class PlayerArchThunderAimModeReport:
    active_unit: str
    weapon_index: int
    focus_cell: Position
    aim_range: int
    attack_range: int
    aim_cell_valid: bool
    area_attack_button_enabled: bool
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


def execute_focused_command_finish_turn(
    state: RuntimeState,
) -> PlayerFinishTurnCommandReport:
    """Execute the native UnitMenu commandFinishTurn callback.

    The native order is sound 0x16, FieldMapScreen.endUserTurn, then
    GameStage.signalTurnFinished. This direct menu action is distinct from
    the post-Battle maybeDoBattle / result-presentation continuation.
    """
    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    _active_name, _active = _active_unit(state)
    if state.stage.turn_finished_condition_signaled:
        raise ValueError("turnFinishedCondition is already signaled for this turn")

    selectors = list(_sound(
        state, "commandFinishTurn", SOUND_ID_PLAYER_COMMAND
    ))
    selectors.append("-[FieldMapScreen endUserTurn]")
    _step(state, "commandFinishTurn", selectors[-1])
    selectors.append("-[GameStage signalTurnFinished]")
    state.stage.turn_finished_condition_signaled = True
    state.scene_events.append({
        "type": "native_condition_signaled",
        "method": "signalTurnFinished",
        "condition": "turnFinishedCondition",
        "source": "FocusedMapUiController.commandFinishTurn",
        "predicate": True,
    })
    _step(
        state, "commandFinishTurn", selectors[-1],
        native_effect_applied=True,
        condition="turnFinishedCondition",
    )
    state.scene_events.append({
        "type": "native_player_finish_turn_command_completed",
        "sound_id": SOUND_ID_PLAYER_COMMAND,
        "turn_finished_condition_signaled": True,
        "post_battle_result_presentation": False,
    })
    return PlayerFinishTurnCommandReport(
        sound_id=SOUND_ID_PLAYER_COMMAND,
        turn_finished_condition_signaled=True,
        requested_selectors=tuple(selectors),
    )


def execute_focused_command_heal(
    state: RuntimeState,
    focused_unit_name: str,
) -> PlayerHealCommandReport:
    """Execute the focused-map Heal command through native PP11 restoration.

    The native command is distinct from commandRepair: it restores the
    focused Unit by active Pilot PP11's level, pays PP11's Will cost through
    Pilot.activatePP:11, and returns to UnitMenu without ending the turn.
    """
    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    active_name, active = _active_unit(state)
    target = _focused_unit(state, focused_unit_name)
    if active.cell_position is None:
        raise ValueError("active Unit cellPosition is unresolved")
    if target.cell_position is None:
        raise ValueError("Heal target cellPosition is unresolved")
    pilot_name = active.pilot_name
    if not isinstance(pilot_name, str) or not pilot_name:
        raise ValueError("active Unit's Pilot is unresolved")
    pilot = state.pilots.get(pilot_name)
    if pilot is None:
        raise ValueError(f"active Unit references unloaded Pilot {pilot_name!r}")
    levels = pilot.pp_levels
    if levels is None or len(levels) != 15:
        raise ValueError(f"Pilot {pilot_name!r} has no decoded 15-entry PP level array")
    ability_level = levels[11]
    if (
        isinstance(ability_level, bool)
        or not isinstance(ability_level, int)
        or not 0 <= ability_level <= 127
    ):
        raise ValueError(f"Pilot {pilot_name!r} PP11 level is not a non-negative signed byte")

    hp_before = target.current_hp
    if isinstance(hp_before, bool) or not isinstance(hp_before, int):
        raise ValueError(f"Heal target {target.name!r} current HP is unresolved")
    maximum_hp = calculate_max_hp(state, target.name)
    restore_amount = (maximum_hp * (ability_level + 1)) // 10
    hp_after = adjusted_hp(state, target.name, restore_amount)

    # Pilot.activatePP:11 mutates Will. Validate it on an isolated copy before
    # committing the target's HP, so malformed PP/Will state cannot partially
    # apply a heal.
    preview = deepcopy(state)
    activation_preview = activate_pilot_pp(preview, pilot_name, 11)
    will_power_before = activation_preview.will_before
    will_power_after = activation_preview.will_after

    selectors = list(_sound(state, "commandHeal", SOUND_ID_PLAYER_COMMAND))
    selectors.append("-[FieldMapScreen disableUserInteraction]")
    _step(state, "commandHeal", selectors[-1])
    selectors.append("_DLWaitTime")
    _step(
        state, "commandHeal", selectors[-1],
        wait_argument=WAIT_ARGUMENT_HEAL_CALLBACK,
        blocking_wait_simulated=False,
    )
    selectors.append("-[GameStage healUnit:]")
    _step(
        state, "commandHeal", selectors[-1],
        active_unit=active_name,
        heal_target=target.name,
    )

    # GameStage.healUnit: first asks the screen to display the repair-aim
    # handoff, then Unit.restoreByAbility: -> Unit.repair: applies the HP delta.
    selectors.extend((
        "-[FieldMapScreen showRepairAimingFromCell:toCell:]",
        "-[Unit restoreByAbility:]",
        "-[Unit maxHP]",
        "-[Unit repair:]",
        "-[Unit adjustHP:]",
    ))
    _step(
        state, "commandHeal", selectors[-5],
        active_unit=active_name,
        heal_target=target.name,
        animation_requested=False,
    )
    _step(
        state, "commandHeal", selectors[-4],
        native_effect_applied=False,
        unit=target.name,
        ability_level=ability_level,
    )
    _step(
        state, "commandHeal", selectors[-3],
        max_hp=maximum_hp,
    )
    target.current_hp = hp_after
    _step(
        state, "commandHeal", selectors[-2],
        native_effect_applied=True,
        unit=target.name,
        hp_delta=restore_amount,
    )
    _step(
        state, "commandHeal", selectors[-1],
        native_effect_applied=True,
        unit=target.name,
        hp_before=hp_before,
        hp_after=hp_after,
    )
    selectors.append("-[Map includesUnit:]")
    _step(
        state, "commandHeal", selectors[-1],
        native_effect_applied=True,
        unit=target.name,
        included=target.name in state.stage.map_units,
    )
    if target.name in state.stage.map_units and hp_after > hp_before:
        selectors.extend((
            "-[Map setEffect:]",
            "-[Map animateHPChangeForUnit:from:to:]",
        ))
        _step(
            state, "commandHeal", selectors[-2],
            native_effect_applied=False,
            unit=target.name,
            effect=40,
        )
        state.scene_events.append({
            "type": "native_unit_heal_map_effect_requested",
            "method": "setEffect:",
            "unit": target.name,
            "effect": 40,
            "rendered": False,
        })
        _step(
            state, "commandHeal", selectors[-1],
            native_effect_applied=False,
            unit=target.name,
            hp_before=hp_before,
            hp_after=hp_after,
            animation_rendered=False,
        )
        state.scene_events.append({
            "type": "map_unit_hp_animation_requested",
            "method": "animateHPChangeForUnit:from:to:",
            "unit": target.name,
            "hp_before": hp_before,
            "hp_after": hp_after,
            "rendered": False,
        })

    selectors.extend((
        "-[GameStage activeUnit]",
        "-[Unit pilot]",
        "-[Pilot ppLevel:]",
        "-[Pilot activatePP:]",
        "-[FieldMapScreen unitStatusChanged:]",
    ))
    _step(state, "commandHeal", selectors[-5], active_unit=active_name)
    _step(state, "commandHeal", selectors[-4], active_pilot=pilot_name)
    _step(
        state, "commandHeal", selectors[-3],
        active_pilot=pilot_name,
        ability_index=11,
        ability_level=ability_level,
    )
    activation = activate_pilot_pp(state, pilot_name, 11)
    _step(
        state, "commandHeal", selectors[-2],
        native_effect_applied=True,
        active_pilot=pilot_name,
        ability_index=11,
        will_power_before=activation.will_before,
        will_power_after=activation.will_after,
        pp_flag_written=False,
    )
    _step(
        state, "commandHeal", selectors[-1],
        native_effect_applied=False,
        unit=target.name,
        status_update_rendered=False,
    )

    selectors.extend((
        "-[FocusedMapUiController hideHealButton]",
        "-[MapUiController setFocusOnActiveUnit]",
        "-[FieldMapScreen enableUserInteraction]",
        "+[FocusedMapUiState stateUnitMenu]",
        "-[FocusedMapUiController changeToUiState:]",
    ))
    for selector in selectors[-5:]:
        _step(
            state, "commandHeal", selector,
            next_state="FocusedMapUiStateUnitMenu"
            if selector == "-[FocusedMapUiController changeToUiState:]" else None,
        )
    state.scene_events.append({
        "type": "native_player_heal_command_completed",
        "active_unit": active_name,
        "heal_target": target.name,
        "active_pilot": pilot_name,
        "ability_index": 11,
        "ability_level": ability_level,
        "hp_before": hp_before,
        "hp_after": hp_after,
        "hp_restored": hp_after - hp_before,
        "will_power_before": activation.will_before,
        "will_power_after": activation.will_after,
        "turn_finished_condition_signaled": state.stage.turn_finished_condition_signaled,
        "next_state": "FocusedMapUiStateUnitMenu",
    })
    return PlayerHealCommandReport(
        active_unit=active_name,
        heal_target=target.name,
        active_pilot=pilot_name,
        ability_index=11,
        ability_level=ability_level,
        hp_before=hp_before,
        hp_after=hp_after,
        hp_restored=hp_after - hp_before,
        will_power_before=activation.will_before,
        will_power_after=activation.will_after,
        wait_argument=WAIT_ARGUMENT_HEAL_CALLBACK,
        activation=activation,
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



def _field_grid_contains_cell(
    field_grid: FieldTypeGrid,
    point: Position,
) -> bool:
    if not isinstance(field_grid, FieldTypeGrid):
        raise ValueError("Arch Thunder focus requires a native FieldTypeGrid")
    width = field_grid.width
    height = field_grid.height
    cells = field_grid.field_types
    if (
        isinstance(width, bool) or not isinstance(width, int) or width <= 0
        or isinstance(height, bool) or not isinstance(height, int) or height <= 0
        or len(cells) != width * height
    ):
        raise ValueError("Arch Thunder focus requires a valid native map grid")
    return 0 <= point.x < width and 0 <= point.y < height


def _make_focused_arch_thunder_aim_state(
    state: RuntimeState,
    focus_cell: Position | tuple[int, int],
    field_grid: FieldTypeGrid,
) -> ArchThunderAimState:
    active_name, active = _active_unit(state)
    if active.cell_position is None:
        raise ValueError("active Unit cellPosition is unresolved for Arch Thunder Aim")
    selection = unit_area_weapon_selection(state, active_name)
    if selection.weapon_index != 5 or selection.area_weapon_id != 0:
        raise ValueError("active Unit does not have the reconstructed Arch Thunder weapon")
    point = _position(focus_cell, "FieldMapScreen.focusCell")
    ranges = arch_thunder_ranges(state, active_name)
    # MapEffectView.canAimCell: delegates to Map.isValidCell:. The AimRange
    # circle is drawn separately; it is not the focus-cell validity predicate.
    aim_cell_valid = _field_grid_contains_cell(field_grid, point)
    return ArchThunderAimState(
        attacker_unit_name=active_name,
        weapon_index=selection.weapon_index,
        attack_position=active.cell_position,
        focus_cell=point,
        aim_range=ranges.aim_range,
        attack_range=ranges.attack_range,
        aim_cell_valid=aim_cell_valid,
    )


def prepare_focused_arch_thunder_aim_mode(
    state: RuntimeState,
    focus_cell: Position | tuple[int, int],
    field_grid: FieldTypeGrid,
) -> PlayerArchThunderAimModeReport:
    """Prepare the native ArchThunderAim overlay; FieldMapScreen owns its focus.

    The native GameStage.archThunderAttack reads GameStage.fieldScreen.focusCell
    directly. There is no GameStage.focusCell setter or transfer callback.
    """
    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    if state.stage.turn_finished_condition_signaled:
        raise ValueError("cannot enter ArchThunderAim after the turn-finished signal")
    aim = _make_focused_arch_thunder_aim_state(state, focus_cell, field_grid)
    selectors = (
        "-[FocusedMapUiController hideActionArea]",
        "-[FocusedMapUiController disableFieldMenu]",
        "-[FocusedMapUiController showAreaAttackMenu]",
        "-[MapUiController effectView]",
        "-[GameStage activeUnit]",
        "-[Unit cellPosition]",
        "-[Unit archThunderAimRange]",
        "-[MapEffectView setNormalAttackPosition:range:]",
        "-[Unit archThunderAttackRange]",
        "-[MapEffectView setArchThunderAttackAt:reach:]",
        "-[MapUiController focusCell]",
        "-[MapEffectView moveArchThunderAttackPositionTo:]",
        "-[FieldMapScreen setFocusPointerEffect:]",
        "-[FocusedMapUiController setAreaAttackButtonEnabled:]",
    )
    for selector in selectors[:3]:
        _step(state, "setArchThunderAimMode", selector)
    _step(state, "setArchThunderAimMode", selectors[3])
    _step(state, "setArchThunderAimMode", selectors[4], active_unit=aim.attacker_unit_name)
    _step(
        state, "setArchThunderAimMode", selectors[5],
        attack_position={"x": aim.attack_position.x, "y": aim.attack_position.y},
    )
    _step(
        state, "setArchThunderAimMode", selectors[6],
        aim_range=aim.aim_range,
    )
    _step(
        state, "setArchThunderAimMode", selectors[7],
        native_effect_applied=False,
        attack_position={"x": aim.attack_position.x, "y": aim.attack_position.y},
        reach=aim.aim_range,
        rendered=False,
    )
    _step(
        state, "setArchThunderAimMode", selectors[8],
        attack_range=aim.attack_range,
    )
    _step(
        state, "setArchThunderAimMode", selectors[9],
        native_effect_applied=False,
        attack_position={"x": aim.attack_position.x, "y": aim.attack_position.y},
        reach=aim.attack_range,
        rendered=False,
    )
    _step(
        state, "updateArchThunderAttackMenu", selectors[10],
        focus_cell={"x": aim.focus_cell.x, "y": aim.focus_cell.y},
    )
    _step(
        state, "updateArchThunderAttackMenu", selectors[11],
        native_effect_applied=False,
        focus_cell={"x": aim.focus_cell.x, "y": aim.focus_cell.y},
    )
    _step(
        state, "updateArchThunderAttackMenu", "-[MapEffectView canAimCell:]",
        focus_cell={"x": aim.focus_cell.x, "y": aim.focus_cell.y},
        result=aim.aim_cell_valid,
    )
    _step(
        state, "updateArchThunderAttackMenu", "-[Map isValidCell:]",
        focus_cell={"x": aim.focus_cell.x, "y": aim.focus_cell.y},
        map_size={"width": field_grid.width, "height": field_grid.height},
        result=aim.aim_cell_valid,
    )
    _step(
        state, "updateArchThunderAttackMenu", selectors[12],
        native_effect_applied=False,
        focus_pointer_enabled=aim.aim_cell_valid,
    )
    _step(
        state, "updateArchThunderAttackMenu", selectors[13],
        native_effect_applied=False,
        enabled=aim.aim_cell_valid,
    )
    state.field_screen_focus_cell = aim.focus_cell
    state.map_controller_focus_cell = aim.focus_cell
    state.map_effect_arch_thunder_aim = aim
    state.map_effect_mass_attack_area = None
    state.scene_events.append({
        "type": "native_player_arch_thunder_aim_prepared",
        "active_unit": aim.attacker_unit_name,
        "weapon_index": aim.weapon_index,
        "focus_cell": {"x": aim.focus_cell.x, "y": aim.focus_cell.y},
        "aim_range": aim.aim_range,
        "attack_range": aim.attack_range,
        "aim_cell_valid": aim.aim_cell_valid,
        "area_attack_button_enabled": aim.aim_cell_valid,
        "map_effect_rendered": False,
    })
    return PlayerArchThunderAimModeReport(
        active_unit=aim.attacker_unit_name,
        weapon_index=aim.weapon_index,
        focus_cell=aim.focus_cell,
        aim_range=aim.aim_range,
        attack_range=aim.attack_range,
        aim_cell_valid=aim.aim_cell_valid,
        area_attack_button_enabled=aim.aim_cell_valid,
        requested_selectors=selectors,
    )


def update_focused_arch_thunder_aim(
    state: RuntimeState,
    focus_cell: Position | tuple[int, int],
    field_grid: FieldTypeGrid,
) -> PlayerArchThunderAimModeReport:
    """Mirror ArchThunderAim.moveFocusToCell through FieldMapScreen.setFocusOnCell."""
    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    current = state.map_effect_arch_thunder_aim
    if not isinstance(current, ArchThunderAimState):
        raise ValueError("ArchThunderAim has no prepared MapEffectView overlay")
    updated = _make_focused_arch_thunder_aim_state(state, focus_cell, field_grid)
    if (
        updated.attacker_unit_name != current.attacker_unit_name
        or updated.weapon_index != current.weapon_index
        or updated.attack_position != current.attack_position
    ):
        raise ValueError("active Unit/Arch Thunder weapon changed while aim mode was open")
    selectors = (
        "-[FocusedMapUiStateArchThunderAim moveFocusToCell:withController:]",
        "-[FocusedMapUiController moveFocusToCell:]",
        "-[FieldMapScreen setFocusOnCell:]",
        "-[MapEffectView setFocusCell:]",
        "-[FieldMapScreen updateFocusedCellInfo]",
    )
    for selector in selectors:
        _step(
            state, "moveArchThunderFocus",
            selector,
            focus_cell={"x": updated.focus_cell.x, "y": updated.focus_cell.y},
        )
    state.field_screen_focus_cell = updated.focus_cell
    state.map_controller_focus_cell = updated.focus_cell
    state.map_effect_arch_thunder_aim = updated
    state.scene_events.append({
        "type": "native_player_arch_thunder_aim_updated",
        "active_unit": updated.attacker_unit_name,
        "focus_cell": {"x": updated.focus_cell.x, "y": updated.focus_cell.y},
        "aim_range": updated.aim_range,
        "aim_cell_valid": updated.aim_cell_valid,
        "area_attack_button_enabled": updated.aim_cell_valid,
        "map_effect_rendered": False,
    })
    return PlayerArchThunderAimModeReport(
        active_unit=updated.attacker_unit_name,
        weapon_index=updated.weapon_index,
        focus_cell=updated.focus_cell,
        aim_range=updated.aim_range,
        attack_range=updated.attack_range,
        aim_cell_valid=updated.aim_cell_valid,
        area_attack_button_enabled=updated.aim_cell_valid,
        requested_selectors=selectors,
    )


def _make_focused_mass_attack_area(
    state: RuntimeState,
    focus_cell: Position | tuple[int, int],
) -> AttackAreaState:
    active_name, active = _active_unit(state)
    if active.cell_position is None:
        raise ValueError("active Unit cellPosition is unresolved for MassAttackAim")
    point = _position(focus_cell, "MapUiController.focusCell")
    selection = unit_area_weapon_selection(state, active_name)
    if selection.weapon_index < 0:
        raise ValueError(f"active Unit {active_name!r} has no native area weapon")
    if selection.area_weapon_id == 0:
        raise ValueError("Arch Thunder uses its separate FieldMapScreen.focusCell path")
    shape = resolve_mass_attack_area_shape(selection.area_weapon_id)
    if not 1 <= selection.area_weapon_id <= 6:
        raise ValueError(
            f"player MassAttackAim does not support areaWeaponId {selection.area_weapon_id}"
        )
    reach = area_weapon_range(state, active_name)
    if reach < 0:
        raise ValueError("native areaWeaponRange must be non-negative")
    return AttackAreaState(
        attacker_unit_name=active_name,
        weapon_index=selection.weapon_index,
        area_weapon_id=selection.area_weapon_id,
        area_class_name=shape.class_name,
        attack_position=active.cell_position,
        aim_point=point,
        reach=reach,
    )


def prepare_focused_mass_attack_aim_mode(
    state: RuntimeState,
    focus_cell: Position | tuple[int, int],
) -> PlayerMassAttackAimModeReport:
    """Mirror setMassAttackAimMode after entering FocusedMapUiStateMassAttackAim.

    MapUiController.focusCell is explicit input derived from the screen-owned
    FieldMapScreen.focusCell. Arch Thunder reads that same screen-owned focus
    through GameStage.fieldScreen; there is no GameStage.focusCell property.
    """
    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    if state.stage.turn_finished_condition_signaled:
        raise ValueError("cannot enter MassAttackAim after the turn-finished signal")
    area = _make_focused_mass_attack_area(state, focus_cell)
    active = state.units[area.attacker_unit_name]
    selectors = [
        "-[FocusedMapUiController hideActionArea]",
        "-[FocusedMapUiController disableFieldMenu]",
        "-[FocusedMapUiController showAreaAttackMenu]",
        "-[GameStage activeUnit]",
        "-[Unit cellPosition]",
        "-[MapUiController focusCell]",
        "-[Unit massAttackAreaWithAimPoint:]",
        "-[MapUiController effectView]",
        "-[MapEffectView setMassAttackFrom:attackArea:]",
        "-[FocusedMapUiController setAreaAttackButtonEnabled:]",
    ]
    _step(state, "setMassAttackAimMode", selectors[0])
    _step(state, "setMassAttackAimMode", selectors[1])
    _step(state, "setMassAttackAimMode", selectors[2])
    _step(state, "setMassAttackAimMode", selectors[3], active_unit=area.attacker_unit_name)
    _step(
        state, "setMassAttackAimMode", selectors[4],
        attack_position={"x": area.attack_position.x, "y": area.attack_position.y},
    )
    _step(
        state, "setMassAttackAimMode", selectors[5],
        focus_cell={"x": area.aim_point.x, "y": area.aim_point.y},
    )
    _step(
        state, "setMassAttackAimMode", selectors[6],
        native_effect_applied=False,
        area_weapon_id=area.area_weapon_id,
        area_class_name=area.area_class_name,
        reach=area.reach,
    )
    _step(state, "setMassAttackAimMode", selectors[7])
    _step(
        state, "setMassAttackAimMode", selectors[8],
        native_effect_applied=False,
        attack_area_created=True,
        rendered=False,
    )
    _step(
        state, "setMassAttackAimMode", selectors[9],
        native_effect_applied=False,
        enabled=True,
    )
    state.field_screen_focus_cell = area.aim_point
    state.map_controller_focus_cell = area.aim_point
    state.map_effect_arch_thunder_aim = None
    state.map_effect_mass_attack_area = area
    state.scene_events.append({
        "type": "native_player_mass_attack_aim_prepared",
        "active_unit": area.attacker_unit_name,
        "weapon_index": area.weapon_index,
        "area_weapon_id": area.area_weapon_id,
        "area_class_name": area.area_class_name,
        "attack_position": {"x": area.attack_position.x, "y": area.attack_position.y},
        "focus_cell": {"x": area.aim_point.x, "y": area.aim_point.y},
        "reach": area.reach,
        "area_attack_button_enabled": True,
        "map_effect_rendered": False,
    })
    return PlayerMassAttackAimModeReport(
        active_unit=area.attacker_unit_name,
        weapon_index=area.weapon_index,
        area_weapon_id=area.area_weapon_id,
        focus_cell=area.aim_point,
        attack_area=area,
        area_attack_button_enabled=True,
        requested_selectors=tuple(selectors),
    )


def update_focused_mass_attack_aim(
    state: RuntimeState,
    focus_cell: Position | tuple[int, int],
) -> PlayerMassAttackAimModeReport:
    """Mirror MassAttackAim.moveFocusToCell -> updateMassAttackAttackMenu."""
    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    if state.map_effect_mass_attack_area is None:
        raise ValueError("MassAttackAim has no prepared MapEffectView.massAttackArea")
    area = _make_focused_mass_attack_area(state, focus_cell)
    current = state.map_effect_mass_attack_area
    if (
        current.attacker_unit_name != area.attacker_unit_name
        or current.weapon_index != area.weapon_index
        or current.area_weapon_id != area.area_weapon_id
    ):
        raise ValueError("active Unit/area weapon changed while MassAttackAim was open")
    selectors = [
        "-[FocusedMapUiStateMassAttackAim moveFocusToCell:withController:]",
        "-[FocusedMapUiController updateMassAttackAttackMenu]",
        "-[GameStage activeUnit]",
        "-[Unit cellPosition]",
        "-[MapUiController focusCell]",
        "-[Unit massAttackAreaWithAimPoint:]",
        "-[MapUiController effectView]",
        "-[MapEffectView setMassAttackFrom:attackArea:]",
    ]
    for selector in selectors[:2]:
        _step(state, "updateMassAttackAttackMenu", selector)
    _step(state, "updateMassAttackAttackMenu", selectors[2], active_unit=area.attacker_unit_name)
    _step(
        state, "updateMassAttackAttackMenu", selectors[3],
        attack_position={"x": area.attack_position.x, "y": area.attack_position.y},
    )
    _step(
        state, "updateMassAttackAttackMenu", selectors[4],
        focus_cell={"x": area.aim_point.x, "y": area.aim_point.y},
    )
    _step(
        state, "updateMassAttackAttackMenu", selectors[5],
        native_effect_applied=False,
        area_weapon_id=area.area_weapon_id,
        area_class_name=area.area_class_name,
    )
    _step(state, "updateMassAttackAttackMenu", selectors[6])
    _step(
        state, "updateMassAttackAttackMenu", selectors[7],
        native_effect_applied=False,
        rendered=False,
    )
    state.field_screen_focus_cell = area.aim_point
    state.map_controller_focus_cell = area.aim_point
    state.map_effect_arch_thunder_aim = None
    state.map_effect_mass_attack_area = area
    state.scene_events.append({
        "type": "native_player_mass_attack_aim_updated",
        "active_unit": area.attacker_unit_name,
        "area_weapon_id": area.area_weapon_id,
        "focus_cell": {"x": area.aim_point.x, "y": area.aim_point.y},
        "reach": area.reach,
        "map_effect_rendered": False,
    })
    return PlayerMassAttackAimModeReport(
        active_unit=area.attacker_unit_name,
        weapon_index=area.weapon_index,
        area_weapon_id=area.area_weapon_id,
        focus_cell=area.aim_point,
        attack_area=area,
        area_attack_button_enabled=True,
        requested_selectors=tuple(selectors),
    )


def execute_focused_command_area_attack(
    state: RuntimeState,
    field_grid: FieldTypeGrid,
    rolls_by_target: dict[str, tuple[int, int | None]],
) -> PlayerMassAttackCommandReport:
    """Execute the selected-button branch for generic Mass Attack or Arch Thunder.

    IDs 1..6 pass the live view-owned MassAttackArea to GameStage.setAttackArea:.
    ID0 passes nil; GameStage.archThunderAttack reads the current
    GameStage.fieldScreen.focusCell directly. The validated operation is
    composed on a detached RuntimeState before committing any gameplay change.
    """
    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    if not isinstance(field_grid, FieldTypeGrid):
        raise ValueError("player area confirmation requires a native FieldTypeGrid")
    if state.stage.turn_finished_condition_signaled:
        raise ValueError("turnFinishedCondition is already signaled")
    active_name, active = _active_unit(state)
    selection = unit_area_weapon_selection(state, active_name)
    is_arch_thunder = selection.area_weapon_id == 0

    if is_arch_thunder:
        aim = state.map_effect_arch_thunder_aim
        if not isinstance(aim, ArchThunderAimState):
            raise ValueError("ArchThunderAim has no prepared MapEffectView overlay")
        focus_cell = state.field_screen_focus_cell
        if (
            aim.attacker_unit_name != active_name
            or aim.weapon_index != selection.weapon_index
            or active.cell_position != aim.attack_position
            or focus_cell != aim.focus_cell
            or state.map_controller_focus_cell != focus_cell
        ):
            raise ValueError(
                "Arch Thunder FieldMapScreen.focusCell is stale for the active Unit/focus/weapon"
            )
        if not aim.aim_cell_valid or not _field_grid_contains_cell(field_grid, focus_cell):
            raise ValueError("Arch Thunder selected focus cell is outside the native map")
        if state.stage.attack_area is not None:
            raise ValueError("Arch Thunder confirmation must pass nil GameStage.attackArea")
        weapon_index = aim.weapon_index
        focus_point = aim.focus_cell
        selected_area = None
    else:
        area = state.map_effect_mass_attack_area
        if not isinstance(area, AttackAreaState):
            raise ValueError(
                "selected UIButton requires a prepared effectView.massAttackArea.attackArea"
            )
        if (
            area.attacker_unit_name != active_name
            or area.weapon_index != selection.weapon_index
            or area.area_weapon_id != selection.area_weapon_id
            or active.cell_position != area.attack_position
            or state.map_controller_focus_cell != area.aim_point
            or state.field_screen_focus_cell != area.aim_point
        ):
            raise ValueError(
                "selected MassAttackArea is stale for the active Unit/focus/weapon"
            )
        weapon_index = area.weapon_index
        focus_point = area.aim_point
        selected_area = area

    from tools.headless_runtime import HeadlessScenarioRuntime

    shadow = deepcopy(state)
    selectors = list(_sound(shadow, "commandAreaAttack:", SOUND_ID_PLAYER_COMMAND))
    selectors.extend((
        "-[UIButton isSelected]",
        "-[GameStage activeUnit]",
        "-[Unit areaWeaponId]",
    ))
    _step(shadow, "commandAreaAttack:", selectors[-3], selected=True)
    _step(shadow, "commandAreaAttack:", selectors[-2], active_unit=active_name)
    _step(
        shadow, "commandAreaAttack:", selectors[-1],
        area_weapon_id=selection.area_weapon_id,
    )

    if is_arch_thunder:
        selectors.extend((
            "-[GameStage setAttackArea:]",
            "-[GameStage endUserTurn]",
            "-[GameStage areaAttack]",
        ))
        shadow.stage.attack_area = None
        _step(
            shadow, "commandAreaAttack:", selectors[-3],
            native_effect_applied=True,
            area=None,
            area_weapon_id=0,
        )
        _step(shadow, "commandAreaAttack:", selectors[-2])
        _step(shadow, "commandAreaAttack:", selectors[-1])
    else:
        assert selected_area is not None
        selectors.extend((
            "-[MapUiController effectView]",
            "-[MapEffectView massAttackArea]",
            "-[MassAttackArea attackArea]",
            "-[GameStage setAttackArea:]",
            "-[GameStage endUserTurn]",
            "-[GameStage areaAttack]",
        ))
        _step(shadow, "commandAreaAttack:", selectors[-6])
        _step(
            shadow, "commandAreaAttack:", selectors[-5],
            area_weapon_id=selected_area.area_weapon_id,
            area_class_name=selected_area.area_class_name,
        )
        _step(
            shadow, "commandAreaAttack:", selectors[-4],
            native_effect_applied=False,
            aim_point={"x": selected_area.aim_point.x, "y": selected_area.aim_point.y},
        )
        shadow.stage.attack_area = selected_area
        _step(
            shadow, "commandAreaAttack:", selectors[-3],
            native_effect_applied=True,
            area_weapon_id=selected_area.area_weapon_id,
            area_class_name=selected_area.area_class_name,
        )
        _step(shadow, "commandAreaAttack:", selectors[-2])
        _step(shadow, "commandAreaAttack:", selectors[-1])

    area_turn = HeadlessScenarioRuntime(shadow).area_attack(
        field_grid,
        rolls_by_target,
    )
    # Commit the validated copy in place. Other runtime components may
    # already hold references to Unit, Pilot, GameStageState or event-list
    # objects; replacing whole dictionaries would leave those references stale.
    state.arch_thunder_aim_point = shadow.arch_thunder_aim_point
    state.field_screen_focus_cell = shadow.field_screen_focus_cell
    state.stage.__dict__.clear()
    state.stage.__dict__.update(deepcopy(shadow.stage.__dict__))
    for name in tuple(state.units):
        if name not in shadow.units:
            del state.units[name]
    for name, shadow_unit in shadow.units.items():
        if name not in state.units:
            state.units[name] = deepcopy(shadow_unit)
        else:
            state.units[name].__dict__.clear()
            state.units[name].__dict__.update(deepcopy(shadow_unit.__dict__))
    for name in tuple(state.pilots):
        if name not in shadow.pilots:
            del state.pilots[name]
    for name, shadow_pilot in shadow.pilots.items():
        if name not in state.pilots:
            state.pilots[name] = deepcopy(shadow_pilot)
        else:
            state.pilots[name].__dict__.clear()
            state.pilots[name].__dict__.update(deepcopy(shadow_pilot.__dict__))
    state.flags.clear()
    state.flags.update(shadow.flags)
    state.scene_events[:] = deepcopy(shadow.scene_events)
    state.field_screen_focus_cell = shadow.field_screen_focus_cell
    state.map_controller_focus_cell = shadow.map_controller_focus_cell
    state.map_effect_arch_thunder_aim = deepcopy(shadow.map_effect_arch_thunder_aim)
    state.map_effect_mass_attack_area = deepcopy(shadow.map_effect_mass_attack_area)
    result_type = (
        "native_player_arch_thunder_command_completed"
        if is_arch_thunder
        else "native_player_mass_attack_command_completed"
    )
    state.scene_events.append({
        "type": result_type,
        "active_unit": active_name,
        "weapon_index": weapon_index,
        "area_weapon_id": selection.area_weapon_id,
        "focus_cell": {"x": focus_point.x, "y": focus_point.y},
        "aim_source": (
            "GameStage.fieldScreen.focusCell"
            if is_arch_thunder
            else "MapEffectView.massAttackArea.attackArea"
        ),
        "target_order": [target.unit_name for target in area_turn.producer.targets],
        "turn_finished_condition_signaled": area_turn.turn_finished_condition_signaled,
    })
    return PlayerMassAttackCommandReport(
        active_unit=active_name,
        weapon_index=weapon_index,
        area_weapon_id=selection.area_weapon_id,
        focus_cell=focus_point,
        area_turn=area_turn,
        requested_selectors=tuple(selectors),
    )



SOUND_ID_BATTLE_ENGAGE = 0x20
SOUND_ID_BATTLE_WEAPON_SELECT = 0x22
SOUND_ID_BATTLE_ABILITY_USED = 0x27
BATTLE_SETUP_ATTACKER_TYPE_PLAYER = 0
BATTLE_SETUP_ENGAGE_DELAY_WITH_PP = 1.0
BATTLE_SETUP_MAYBE_DO_BATTLE_DELAY = 0.2


@dataclass(frozen=True)
class PlayerMassAttackAimModeReport:
    active_unit: str
    weapon_index: int
    area_weapon_id: int
    focus_cell: Position
    attack_area: AttackAreaState
    area_attack_button_enabled: bool
    requested_selectors: tuple[str, ...]


@dataclass(frozen=True)
class PlayerMassAttackCommandReport:
    active_unit: str
    weapon_index: int
    area_weapon_id: int
    focus_cell: Position
    area_turn: Any
    requested_selectors: tuple[str, ...]


@dataclass(frozen=True)
class PlayerBattleSetupReport:
    active_unit: str
    opponent_unit: str
    attacker_type: int
    ally_unit: str
    enemy_unit: str
    ally_weapon_index: int
    enemy_weapon_index: int
    active_weapon_index: int
    opponent_weapon_index: int
    weapon_usable: tuple[bool, ...]
    requested_selectors: tuple[str, ...]


@dataclass(frozen=True)
class PlayerBattleWeaponSelectionReport:
    active_unit: str
    opponent_unit: str
    selected_weapon_index: int
    distance: int
    moved: bool
    weapon_usable: bool
    requested_selectors: tuple[str, ...]


@dataclass(frozen=True)
class PlayerBattleEngageReport:
    active_unit: str
    ally_unit: str
    enemy_unit: str
    ally_weapon_index: int
    enemy_weapon_index: int
    cleared_temporary_pp_indices: tuple[int, ...]
    psychic_reports: tuple[Any, ...]
    active_battle_pp_indices: tuple[int, ...]
    battle_pp_active: bool
    psychic_delay_seconds: float
    engage_battle_scheduled: bool
    requested_selectors: tuple[str, ...]


@dataclass(frozen=True)
class PlayerBattleEngageContinuationReport:
    active_unit: str
    opponent_unit: str
    finish_setup_requested: bool
    maybe_do_battle_delay_seconds: float
    maybe_do_battle_scheduled: bool
    requested_selectors: tuple[str, ...]


@dataclass(frozen=True)
class PlayerMaybeDoBattleReport:
    active_unit: str
    opponent_unit: str | None
    did_attack_before: bool | None
    did_attack_after: bool | None
    flag_removed: str | None
    process_provoking_scheduled: bool
    turn_finished_condition_signaled: bool
    requested_selectors: tuple[str, ...]


def _latest_player_battle_setup(state: RuntimeState) -> dict[str, object]:
    for event in reversed(state.scene_events):
        if event.get("type") == "native_player_battle_setup_completed":
            if (
                event.get("active_unit") != state.stage.active_unit
                or event.get("opponent_unit") != state.stage.opponent_unit
                or event.get("attacker_type") != BATTLE_SETUP_ATTACKER_TYPE_PLAYER
            ):
                raise ValueError("BattleSetupController state no longer matches active/opponent Unit")
            return event
    raise ValueError("no completed player BattleSetupController.beginWithStage:attacker: handoff")


def prepare_focused_player_battle_setup(
    state: RuntimeState,
    field_grid: FieldTypeGrid,
    *,
    attacker_type: int = BATTLE_SETUP_ATTACKER_TYPE_PLAYER,
) -> PlayerBattleSetupReport:
    """Mirror FieldMapScreen.showAttackPanel: and BattleSetupController.beginWithStage:.

    This builds the controller's default weapon state and ally/enemy panels.
    It does not create a Battle or resolve either attack. Only the player
    attackerType 0 branch is currently supported.
    """
    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    if not isinstance(field_grid, FieldTypeGrid):
        raise ValueError("field_grid must be the original FieldTypeGrid")
    if (
        isinstance(attacker_type, bool)
        or not isinstance(attacker_type, int)
        or attacker_type != BATTLE_SETUP_ATTACKER_TYPE_PLAYER
    ):
        raise ValueError("only the native player BattleSetupController attackerType 0 branch is implemented")

    active_name, active = _active_unit(state)
    opponent_name = state.stage.opponent_unit
    opponent = _focused_unit(state, opponent_name)
    if active_name == opponent_name:
        raise ValueError("BattleSetupController requires distinct active and opponent Units")
    if active.cell_position is None or opponent.cell_position is None:
        raise ValueError("BattleSetupController requires both Unit cellPositions")
    if type(state.stage.did_move) is not bool:
        raise ValueError("GameStage.didMove must be resolved before selectWeapons")
    if state.stage.battle is not None:
        raise ValueError("BattleSetupController cannot replace an existing Battle")

    active_pilot_name = active.pilot_name
    if not isinstance(active_pilot_name, str) or active_pilot_name not in state.pilots:
        raise ValueError("active Unit must have a resolved Pilot for BattleSetupController")
    active_pilot = state.pilots[active_pilot_name]
    if isinstance(active_pilot.faction, bool) or not isinstance(active_pilot.faction, int):
        raise ValueError("active Pilot faction is unresolved for Unit.isAllyUnit")

    active_choice = native_weapon_for_attack(
        state,
        active_name,
        opponent_name,
        field_grid,
        moved=state.stage.did_move,
        is_counter=False,
    )
    counter_choice = native_weapon_for_attack(
        state,
        opponent_name,
        active_name,
        field_grid,
        moved=False,
        is_counter=True,
    )

    if (
        isinstance(active.num_weapons, bool)
        or not isinstance(active.num_weapons, int)
        or not 0 <= active.num_weapons <= 7
    ):
        raise ValueError("BattleSetupController requires a resolved weapon count in 0..7")
    distance = abs(active.cell_position.x - opponent.cell_position.x) + abs(
        active.cell_position.y - opponent.cell_position.y
    )
    usable: list[bool] = []
    for weapon_index in range(active.num_weapons):
        available = unit_is_weapon_available(
            state,
            active_name,
            weapon_index,
            distance=distance,
            moved=state.stage.did_move,
            is_counter=False,
        )
        is_area = unit_is_area_weapon(state, active_name, weapon_index).is_area_weapon
        usable.append(available and not is_area)

    # BattleSetupController.selectWeapons writes these values into GameStage.
    state.stage.active_weapon = active_choice.weapon_index
    state.stage.opponent_weapon = counter_choice.weapon_index

    # Unit.isAllyUnit uses its mounted Pilot's faction, not Unit.faction.
    if active_pilot.faction == 0:
        ally_name, enemy_name = active_name, opponent_name
        ally_weapon, enemy_weapon = active_choice.weapon_index, counter_choice.weapon_index
    else:
        ally_name, enemy_name = opponent_name, active_name
        ally_weapon, enemy_weapon = counter_choice.weapon_index, active_choice.weapon_index

    selectors = (
        "-[FieldMapScreen showAimingFromCell:toCell:]",
        "-[BattleSetupController beginWithStage:attacker:]",
        "-[FieldMapScreen hideActiveUnitInfo]",
        "-[FieldMapScreen hideUnitInfo]",
        "-[FieldMapScreen hideFieldInfo]",
        "-[BattleSetupController prepareViews]",
        "-[BattleSetupController selectWeapons]",
        "-[GameStage setActiveWeapon:]",
        "-[GameStage setOpponentWeapon:]",
        "-[UIButton setSelected:NO]",
        "-[BattleSetupController showOtherButtons]",
        "-[Unit isAllyUnit]",
        "-[Pilot isAlly]",
        "-[Unit isAllyUnit]",
        "-[Unit isAllyUnit]",
        "-[BattleStatusView setUnit:]",
        "-[BattleStatusView setWeapon:]",
        "-[BattleSetupController fillWeaponList]",
        "-[BattleSetupController updateBattleStatus]",
        "-[DarkTouch autoPlayMode]",
    )
    state.scene_events.append({
        "type": "native_player_battle_setup_started",
        "method": "-[FieldMapScreen showAttackPanel:",
        "active_unit": active_name,
        "opponent_unit": opponent_name,
        "attacker_type": attacker_type,
        "rendered": False,
    })
    state.scene_events.append({
        "type": "native_player_battle_setup_completed",
        "method": "-[BattleSetupController beginWithStage:attacker:]",
        "active_unit": active_name,
        "opponent_unit": opponent_name,
        "attacker_type": attacker_type,
        "ally_unit": ally_name,
        "enemy_unit": enemy_name,
        "ally_weapon_index": ally_weapon,
        "enemy_weapon_index": enemy_weapon,
        "active_weapon_index": active_choice.weapon_index,
        "opponent_weapon_index": counter_choice.weapon_index,
        "active_weapon_choice": {
            "weapon_index": active_choice.weapon_index,
            "distance": active_choice.distance,
            "damage": active_choice.normal_damage,
            "hit_chance": active_choice.hit_chance,
        },
        "counter_weapon_choice": {
            "weapon_index": counter_choice.weapon_index,
            "distance": counter_choice.distance,
            "damage": counter_choice.normal_damage,
            "hit_chance": counter_choice.hit_chance,
        },
        "weapon_usable": usable,
        "native_battle_created": False,
        "rendered": False,
    })
    return PlayerBattleSetupReport(
        active_unit=active_name,
        opponent_unit=opponent_name,
        attacker_type=attacker_type,
        ally_unit=ally_name,
        enemy_unit=enemy_name,
        ally_weapon_index=ally_weapon,
        enemy_weapon_index=enemy_weapon,
        active_weapon_index=active_choice.weapon_index,
        opponent_weapon_index=counter_choice.weapon_index,
        weapon_usable=tuple(usable),
        requested_selectors=selectors,
    )


def select_focused_battle_weapon(
    state: RuntimeState,
    weapon_index: int,
) -> PlayerBattleWeaponSelectionReport:
    """Mirror BattleSetupController.selectWeapon: for the manual player side."""
    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    setup = _latest_player_battle_setup(state)
    if isinstance(weapon_index, bool) or not isinstance(weapon_index, int):
        raise ValueError("selected weapon index must be an integer")
    active_name, active = _active_unit(state)
    opponent_name = str(setup["opponent_unit"])
    opponent = _focused_unit(state, opponent_name)
    if active.cell_position is None or opponent.cell_position is None:
        raise ValueError("weapon selection requires resolved active/opponent positions")
    usability = setup.get("weapon_usable")
    if not isinstance(usability, list) or not 0 <= weapon_index < len(usability):
        raise ValueError("selected weapon index is outside the BattleSetupController weapon list")
    distance = abs(active.cell_position.x - opponent.cell_position.x) + abs(
        active.cell_position.y - opponent.cell_position.y
    )
    moved = state.stage.did_move
    if type(moved) is not bool:
        raise ValueError("GameStage.didMove is unresolved")
    available = unit_is_weapon_available(
        state,
        active_name,
        weapon_index,
        distance=distance,
        moved=moved,
        is_counter=False,
    )
    is_area = unit_is_area_weapon(state, active_name, weapon_index).is_area_weapon
    usable = bool(usability[weapon_index]) and available and not is_area
    selectors = (
        "+[SoundManager soundManager]",
        "-[SoundManager playSound:]",
        "-[WeaponButtonsPanel weaponForButton:]",
        "-[BattleSetupController weaponUsable]",
        "-[GameStage setActiveWeapon:]",
        "-[BattleStatusView setWeapon:]",
        "-[BattleSetupController updateBattleStatus]",
    )
    _step(state, "selectWeapon:", selectors[0])
    _step(state, "selectWeapon:", selectors[1], sound_id=SOUND_ID_BATTLE_WEAPON_SELECT, sound_playback_simulated=False)
    _step(state, "selectWeapon:", selectors[2], selected_weapon_index=weapon_index)
    _step(state, "selectWeapon:", selectors[3], selected=usable)
    if not usable:
        raise ValueError(f"BattleSetupController weapon {weapon_index} is not usable")
    state.stage.active_weapon = weapon_index
    if setup.get("ally_unit") == active_name:
        setup["ally_weapon_index"] = weapon_index
    elif setup.get("enemy_unit") == active_name:
        setup["enemy_weapon_index"] = weapon_index
    setup["active_weapon_index"] = weapon_index
    _step(
        state, "selectWeapon:", selectors[4],
        native_effect_applied=True,
        weapon_index=weapon_index,
    )
    _step(state, "selectWeapon:", selectors[5], weapon_index=weapon_index)
    _step(state, "selectWeapon:", selectors[6])
    state.scene_events.append({
        "type": "native_player_battle_weapon_selected",
        "active_unit": active_name,
        "opponent_unit": opponent_name,
        "weapon_index": weapon_index,
        "distance": distance,
        "moved": moved,
        "weapon_usable": True,
    })
    return PlayerBattleWeaponSelectionReport(
        active_unit=active_name,
        opponent_unit=opponent_name,
        selected_weapon_index=weapon_index,
        distance=distance,
        moved=moved,
        weapon_usable=True,
        requested_selectors=selectors,
    )


def execute_battle_setup_command_engage(
    state: RuntimeState,
    field_grid: FieldTypeGrid,
) -> PlayerBattleEngageReport:
    """Mirror commandEngage -> updateAiPsychic, leaving the delayed callback pending.

    The native psychic helper uses temporary PP flags. It does not charge Will
    through Pilot.activatePP:. Battle.finishBattle later owns battlePPUsed and
    consumeTempActPPsCost.
    """
    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    if not isinstance(field_grid, FieldTypeGrid):
        raise ValueError("field_grid must be the original FieldTypeGrid")
    setup = _latest_player_battle_setup(state)
    active_name, _active = _active_unit(state)
    if state.stage.battle is not None:
        raise ValueError("commandEngage cannot start when a Battle already exists")
    if any(
        event.get("type") == "native_player_battle_engage_scheduled"
        and event.get("active_unit") == active_name
        and event.get("enemy_unit") == state.stage.opponent_unit
        for event in state.scene_events
    ):
        raise ValueError("commandEngage was already issued for this BattleSetupController")
    ally_name = str(setup["ally_unit"])
    enemy_name = str(setup["enemy_unit"])
    ally_weapon = setup["ally_weapon_index"]
    enemy_weapon = setup["enemy_weapon_index"]
    if isinstance(ally_weapon, bool) or not isinstance(ally_weapon, int):
        raise ValueError("BattleSetupController allyWeapon is unresolved")
    if isinstance(enemy_weapon, bool) or not isinstance(enemy_weapon, int):
        raise ValueError("BattleSetupController enemyWeapon is unresolved")
    if ally_weapon < 0:
        raise ValueError("commandEngage requires a usable ally weapon selection")
    ally = state.units.get(ally_name)
    enemy = state.units.get(enemy_name)
    if ally is None or enemy is None:
        raise ValueError("BattleSetupController ally/enemy Unit is not loaded")
    pilot_name = ally.pilot_name
    if not isinstance(pilot_name, str) or pilot_name not in state.pilots:
        raise ValueError("BattleSetupController ally Unit has no resolved Pilot")
    pilot = state.pilots[pilot_name]

    selectors = list(_sound(state, "commandEngage", SOUND_ID_BATTLE_ENGAGE))
    selectors.append("-[BattleSetupController updateAiPsychic]")
    _step(state, "commandEngage", selectors[-1], attacker_type=setup["attacker_type"])

    cancelled_indices = tuple(
        index
        for index in range(15)
        if pilot_cancel_temp_act_pp(pilot, index)
    )
    state.scene_events.append({
        "type": "pilot_temporary_battle_pp_cancelled",
        "method": "-[Pilot cancelTempActPPs]",
        "pilot": pilot_name,
        "cleared_indices": list(cancelled_indices),
    })

    psychic_reports: list[Any] = []
    psychic_reports.append(
        evaluate_native_ai_use_veto_against_unit(state, ally_name, enemy_name)
    )
    state.scene_events.append({
        "type": "native_battle_psychic_selector_completed",
        "method": "-[Unit(Battle) aiUseVetoAgainstUnit:]",
        "unit": ally_name,
        "opponent": enemy_name,
        "selected": bool(psychic_reports[-1].native_return_value),
    })

    # Native invokes Elude/Fortify even when counterWeapon is -1. The recovered
    # helper now mirrors its early no-learned-PP return before reading that slot.
    psychic_reports.append(
        evaluate_native_ai_use_elude_and_fortify_against_unit(
            state, ally_name, enemy_name, enemy_weapon, field_grid
        )
    )
    state.scene_events.append({
        "type": "native_battle_psychic_selector_completed",
        "method": "-[Unit(Battle) aiUseEludeAndFortifyAgainstUnit:opponentWeapon:]",
        "unit": ally_name,
        "opponent": enemy_name,
        "opponent_weapon": enemy_weapon,
        "selected_pp_indices": list(psychic_reports[-1].selected_pp_indices),
    })

    if ally_weapon >= 0:
        psychic_reports.append(
            evaluate_native_ai_use_aim_against_unit(
                state, ally_name, enemy_name, ally_weapon, field_grid, is_first=False
            )
        )
        state.scene_events.append({
            "type": "native_battle_psychic_selector_completed",
            "method": "-[Unit(Battle) aiUseAimAgainstUnit:withWeapon:isFirst:]",
            "unit": ally_name,
            "opponent": enemy_name,
            "weapon_index": ally_weapon,
            "is_first": False,
            "selected": bool(psychic_reports[-1].native_return_value),
        })
        psychic_reports.append(
            evaluate_native_ai_use_strengthen_against_unit(
                state, ally_name, enemy_name, ally_weapon, field_grid
            )
        )
        state.scene_events.append({
            "type": "native_battle_psychic_selector_completed",
            "method": "-[Unit(Battle) aiUseStrengthenAgainstUnit:withWeapon:]",
            "unit": ally_name,
            "opponent": enemy_name,
            "weapon_index": ally_weapon,
            "selected": bool(psychic_reports[-1].native_return_value),
        })

    active_pp_indices = tuple(
        index for index in range(5)
        if active_pp_level(state, pilot_name, index) != 0
    )
    battle_pp_active = bool(active_pp_indices)
    delay = 0.0
    if battle_pp_active:
        delay = BATTLE_SETUP_ENGAGE_DELAY_WITH_PP
        _step(state, "commandEngage", "-[BattleSetupController disableUserInteraction]")
        _step(state, "commandEngage", "-[BattleSetupController updateBattleStatus]")
        _step(state, "commandEngage", "-[Pilot notifyBattleAbilityUsed]")
        state.scene_events.append({
            "type": "native_battle_ability_notification",
            "method": "-[Pilot notifyBattleAbilityUsed]",
            "pilot": pilot_name,
            "ability_indices": list(active_pp_indices),
            "sound_id": SOUND_ID_BATTLE_ABILITY_USED,
            "wait_argument": 0,
            "wait_simulated": False,
        })
        state.scene_events.append({
            "type": "native_delayed_selector_requested",
            "method": "-[BattleSetupController performSelector:withObject:afterDelay:]",
            "selector": "enableUserInteraction",
            "object": None,
            "delay_seconds": 1.0,
            "callback_executed": False,
        })
        _step(state, "commandEngage", "-[BattleSetupController performSelector:withObject:afterDelay:]", selector="enableUserInteraction", delay_seconds=1.0)
    selectors.append("-[BattleSetupController performSelector:withObject:afterDelay:]")
    state.scene_events.append({
        "type": "native_delayed_selector_requested",
        "method": "-[BattleSetupController performSelector:withObject:afterDelay:]",
        "selector": "engageBattle",
        "object": None,
        "delay_seconds": delay,
        "callback_executed": False,
    })
    state.scene_events.append({
        "type": "native_player_battle_engage_scheduled",
        "active_unit": active_name,
        "ally_unit": ally_name,
        "enemy_unit": enemy_name,
        "ally_weapon_index": ally_weapon,
        "enemy_weapon_index": enemy_weapon,
        "psychic_delay_seconds": delay,
        "battle_pp_active": battle_pp_active,
        "active_battle_pp_indices": list(active_pp_indices),
        "engage_battle_executed": False,
    })
    return PlayerBattleEngageReport(
        active_unit=active_name,
        ally_unit=ally_name,
        enemy_unit=enemy_name,
        ally_weapon_index=ally_weapon,
        enemy_weapon_index=enemy_weapon,
        cleared_temporary_pp_indices=cancelled_indices,
        psychic_reports=tuple(psychic_reports),
        active_battle_pp_indices=active_pp_indices,
        battle_pp_active=battle_pp_active,
        psychic_delay_seconds=delay,
        engage_battle_scheduled=True,
        requested_selectors=tuple(selectors),
    )


def execute_battle_setup_engage_battle(
    state: RuntimeState,
) -> PlayerBattleEngageContinuationReport:
    """Mirror the delayed BattleSetupController.engageBattle callback.

    This closes the setup panels and schedules GameStage.maybeDoBattle after
    the native 0.2-second transition. It intentionally does not create Battle.
    """
    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    scheduled = next((
        event for event in reversed(state.scene_events)
        if event.get("type") == "native_player_battle_engage_scheduled"
    ), None)
    if scheduled is None:
        raise ValueError("engageBattle has no preceding commandEngage schedule")
    if scheduled.get("engage_battle_executed") is True:
        raise ValueError("engageBattle callback was already executed")
    if (
        scheduled.get("active_unit") != state.stage.active_unit
        or scheduled.get("enemy_unit") != state.stage.opponent_unit
    ):
        raise ValueError("engageBattle schedule no longer matches active/opponent Unit")
    if state.stage.battle is not None:
        raise ValueError("engageBattle cannot replace an existing Battle")

    selectors = (
        "-[BattleSetupController finishBattleSetup]",
        "-[BattleSetupController unloadViews]",
        "-[FieldMapScreen showActiveUnitInfo]",
        "-[FieldMapScreen updateBasicInfoPanels]",
        "-[GameStage performSelector:withObject:afterDelay:]",
    )
    _step(state, "engageBattle", selectors[0])
    _step(state, "engageBattle", selectors[1])
    _step(state, "engageBattle", selectors[2], rendered=False)
    _step(state, "engageBattle", selectors[3], rendered=False)
    state.scene_events.append({
        "type": "native_delayed_selector_requested",
        "method": selectors[4],
        "selector": "maybeDoBattle",
        "object": None,
        "delay_seconds": BATTLE_SETUP_MAYBE_DO_BATTLE_DELAY,
        "callback_executed": False,
    })
    state.scene_events.append({
        "type": "native_player_engage_battle_callback_completed",
        "active_unit": state.stage.active_unit,
        "opponent_unit": state.stage.opponent_unit,
        "maybe_do_battle_scheduled": True,
        "delay_seconds": BATTLE_SETUP_MAYBE_DO_BATTLE_DELAY,
        "battle_created": False,
    })
    scheduled["engage_battle_executed"] = True
    return PlayerBattleEngageContinuationReport(
        active_unit=str(state.stage.active_unit),
        opponent_unit=str(state.stage.opponent_unit),
        finish_setup_requested=True,
        maybe_do_battle_delay_seconds=BATTLE_SETUP_MAYBE_DO_BATTLE_DELAY,
        maybe_do_battle_scheduled=True,
        requested_selectors=selectors,
    )


def execute_player_maybe_do_battle(state: RuntimeState) -> PlayerMaybeDoBattleReport:
    """Mirror GameStage.maybeDoBattle after the BattleSetup engage delay."""
    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    scheduled = next((
        event for event in reversed(state.scene_events)
        if event.get("type") == "native_player_engage_battle_callback_completed"
    ), None)
    if scheduled is None or scheduled.get("maybe_do_battle_scheduled") is not True:
        raise ValueError("maybeDoBattle has no preceding engageBattle callback")
    if scheduled.get("maybe_do_battle_executed") is True:
        raise ValueError("maybeDoBattle callback was already executed")
    if state.stage.battle is not None:
        raise ValueError("maybeDoBattle must run before finishedProvoking creates Battle")

    active_name, _active = _active_unit(state)
    opponent_name = state.stage.opponent_unit
    if opponent_name is not None and opponent_name not in state.units:
        raise ValueError(f"GameStage.opponentUnit {opponent_name!r} is not loaded")
    scheduled["maybe_do_battle_executed"] = True
    selectors = ["-[FieldMapScreen endUserTurn]"]
    _step(state, "maybeDoBattle", selectors[-1])
    did_attack_before = state.stage.did_attack
    if opponent_name is not None:
        selectors.extend((
            "-[GameStage setDidAttack:]",
            "-[GameStage removeFlag:]",
            "-[NSObject performSelectorInBackground:withObject:]",
        ))
        state.stage.did_attack = False
        _step(
            state, "maybeDoBattle", selectors[-3],
            native_effect_applied=True,
            before=did_attack_before,
            value=False,
        )
        flag_removed = "sys_battledisagreed"
        state.flags.discard(flag_removed)
        _step(
            state, "maybeDoBattle", selectors[-2],
            native_effect_applied=True,
            flag=flag_removed,
        )
        state.scene_events.append({
            "type": "native_background_selector_requested",
            "method": selectors[-1],
            "selector": "processProvoking",
            "object": None,
            "source": "GameStage.maybeDoBattle",
            "thread_handoff_simulated": False,
        })
        state.scene_events.append({
            "type": "native_player_maybe_do_battle_completed",
            "active_unit": active_name,
            "opponent_unit": opponent_name,
            "did_attack_before": did_attack_before,
            "did_attack_after": False,
            "flag_removed": flag_removed,
            "process_provoking_scheduled": True,
            "turn_finished_condition_signaled": False,
        })
        return PlayerMaybeDoBattleReport(
            active_unit=active_name,
            opponent_unit=opponent_name,
            did_attack_before=did_attack_before,
            did_attack_after=False,
            flag_removed=flag_removed,
            process_provoking_scheduled=True,
            turn_finished_condition_signaled=False,
            requested_selectors=tuple(selectors),
        )

    if state.stage.turn_finished_condition_signaled:
        raise ValueError("turnFinishedCondition is already signaled")
    state.stage.turn_finished_condition_signaled = True
    state.scene_events.append({
        "type": "native_condition_signaled",
        "method": "signalTurnFinished",
        "condition": "turnFinishedCondition",
        "source": "GameStage.maybeDoBattle",
        "predicate": True,
    })
    state.scene_events.append({
        "type": "native_player_maybe_do_battle_completed",
        "active_unit": active_name,
        "opponent_unit": None,
        "did_attack_before": did_attack_before,
        "did_attack_after": state.stage.did_attack,
        "flag_removed": None,
        "process_provoking_scheduled": False,
        "turn_finished_condition_signaled": True,
    })
    return PlayerMaybeDoBattleReport(
        active_unit=active_name,
        opponent_unit=None,
        did_attack_before=did_attack_before,
        did_attack_after=state.stage.did_attack,
        flag_removed=None,
        process_provoking_scheduled=False,
        turn_finished_condition_signaled=True,
        requested_selectors=tuple(selectors + ["-[GameStage signalTurnFinished]"]),
    )
