"""Verified non-player-turn PP activation prefix from the ARMv7 GameStage AI path.

This module deliberately stops before repair selection, movement, target choice,
or the actual runNonPlayerTurn callback's attack/action dispatch.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass

try:
    from tools.pilot_info import (
        PilotPPActivationReport,
        activate_pilot_pp,
        pilot_ability_cost,
        pilot_can_use_pp,
    )
    from tools.runtime_state import RuntimeState
    from tools.unit_movement_stats import calculate_max_hp
except ModuleNotFoundError:  # pragma: no cover - direct script execution
    from pilot_info import (
        PilotPPActivationReport,
        activate_pilot_pp,
        pilot_ability_cost,
        pilot_can_use_pp,
    )
    from runtime_state import RuntimeState
    from unit_movement_stats import calculate_max_hp


@dataclass(frozen=True)
class NonPlayerTurnPPReport:
    """The deterministic Pilot.activatePP: prefix of GameStage.runNonPlayerTurn."""

    active_unit_name: str
    pilot_name: str | None
    activated_indices: tuple[int, ...]
    activations: tuple[PilotPPActivationReport, ...]
    random_nibbles_consumed: tuple[int, ...]
    initial_will_power: int
    final_will_power: int
    initial_hp: int | None
    final_hp: int | None
    pp7_healing_loop_count: int
    offensive_pp_gate_open: bool


def _prepare_non_player_turn_pp_inplace(
    state: RuntimeState,
    random_nibbles: tuple[int, ...],
) -> NonPlayerTurnPPReport:
    stage = state.stage
    active_name = stage.active_unit
    if not isinstance(active_name, str) or not active_name:
        raise ValueError("GameStage.activeUnit is unknown during runNonPlayerTurn")
    unit = state.units.get(active_name)
    if unit is None:
        raise ValueError(f"active Unit {active_name!r} is not loaded")

    pilot_name = unit.pilot_name
    if pilot_name is None:
        # Objective-C nil-message behavior: canUsePP / willPower checks return
        # zero/false, so this PP activation prefix performs no Pilot mutation.
        return NonPlayerTurnPPReport(
            active_unit_name=active_name,
            pilot_name=None,
            activated_indices=(),
            activations=(),
            random_nibbles_consumed=(),
            initial_will_power=0,
            final_will_power=0,
            initial_hp=unit.current_hp,
            final_hp=unit.current_hp,
            pp7_healing_loop_count=0,
            offensive_pp_gate_open=False,
        )

    pilot = state.pilots.get(pilot_name)
    if pilot is None:
        raise ValueError(
            f"active Unit {active_name!r} references unloaded Pilot {pilot_name!r}"
        )
    if pilot.unit_name not in (None, active_name):
        raise ValueError(
            f"Pilot {pilot_name!r}.unit_name disagrees with active Unit {active_name!r}"
        )
    if isinstance(pilot.will_power, bool) or not isinstance(pilot.will_power, int):
        raise ValueError(f"Pilot {pilot_name!r} Will power is unknown")
    if unit.attack_type is None or isinstance(unit.attack_type, bool) or not isinstance(unit.attack_type, int):
        raise ValueError(f"active Unit {active_name!r} attackType is unresolved")
    if unit.move_pattern is None or isinstance(unit.move_pattern, bool) or not isinstance(unit.move_pattern, int):
        raise ValueError(f"active Unit {active_name!r} movePattern is unresolved")

    initial_will = pilot.will_power
    initial_hp = unit.current_hp
    activations: list[PilotPPActivationReport] = []
    consumed: list[int] = []

    # Native 0x1dc7c..0x1dcbc loop:
    # while canUsePP:7 && willPower > 110 && HP < ceil(maxHP / 2),
    # repeatedly call Pilot.activatePP:7 (which restores by PP level and pays
    # the native ability cost without setting ppFlag[7]).
    while pilot_can_use_pp(state, pilot_name, 7) and pilot.will_power > 110:
        if unit.current_hp is None:
            raise ValueError(f"active Unit {active_name!r} HP is unknown for AI PP7")
        maximum_hp = calculate_max_hp(state, active_name)
        half_hp_ceil = (maximum_hp + 1) // 2
        if unit.current_hp >= half_hp_ceil:
            break
        if len(activations) >= 64:
            raise ValueError("native AI PP7 healing loop exceeded its monotonic safety bound")
        activations.append(activate_pilot_pp(state, pilot_name, 7))

    # Native offensive PP activation gate (0x1dcc4..0x1dd50):
    # only Units with attackType > 1 and movePattern != 5 try PP13 / PP8.
    offensive_gate = unit.attack_type > 1 and unit.move_pattern != 5
    dice_cursor = 0

    def next_nibble(label: str) -> int:
        nonlocal dice_cursor
        if dice_cursor >= len(random_nibbles):
            raise ValueError(
                f"deterministic {label} random nibble is missing for the native AI PP branch"
            )
        value = random_nibbles[dice_cursor]
        dice_cursor += 1
        return value

    if offensive_gate:
        # PP13: Will > 130, canUsePP:13, then (arc4random() & 0x0f) == 0.
        if pilot.will_power > 130 and pilot_can_use_pp(state, pilot_name, 13):
            if next_nibble("PP13") == 0:
                activations.append(activate_pilot_pp(state, pilot_name, 13))

        # PP8: Will > 120; read ppLevel[8], require canUsePP:8, then
        # (arc4random() & 0x0f) < ppLevel[8].
        if pilot.will_power > 120:
            levels = pilot.pp_levels
            if levels is None or len(levels) != 15:
                raise ValueError(f"Pilot {pilot_name!r} PP level table is unresolved")
            pp8_level = levels[8]
            if isinstance(pp8_level, bool) or not isinstance(pp8_level, int) or not 0 <= pp8_level <= 127:
                raise ValueError(f"Pilot {pilot_name!r} ppLevel[8] is invalid")
            if pilot_can_use_pp(state, pilot_name, 8):
                if next_nibble("PP8") < pp8_level:
                    activations.append(activate_pilot_pp(state, pilot_name, 8))

    if dice_cursor != len(random_nibbles):
        raise ValueError(
            f"received {len(random_nibbles) - dice_cursor} unused AI PP random nibble(s)"
        )

    return NonPlayerTurnPPReport(
        active_unit_name=active_name,
        pilot_name=pilot_name,
        activated_indices=tuple(item.ability_index for item in activations),
        activations=tuple(activations),
        random_nibbles_consumed=tuple(random_nibbles),
        initial_will_power=initial_will,
        final_will_power=pilot.will_power,
        initial_hp=initial_hp,
        final_hp=unit.current_hp,
        pp7_healing_loop_count=sum(item.ability_index == 7 for item in activations),
        offensive_pp_gate_open=offensive_gate,
    )


def prepare_non_player_turn_pp_activations(
    state: RuntimeState,
    *,
    random_nibbles: tuple[int, ...] = (),
) -> NonPlayerTurnPPReport:
    """Atomically reconstruct the verified PP-activation prefix of runNonPlayerTurn.

    Each supplied nibble represents one native (arc4random() & 0x0f) result.
    Nibbles are consumed only when the corresponding PP branch reaches its
    random call. This is not the complete AI callback and does not choose
    repairs, movement, targets, weapons, or whether to attack.
    """
    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    if not isinstance(random_nibbles, tuple):
        raise ValueError("random_nibbles must be a tuple of 4-bit values")
    for index, value in enumerate(random_nibbles):
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 15:
            raise ValueError(f"random_nibbles[{index}] must be an integer in 0..15")

    shadow = deepcopy(state)
    report = _prepare_non_player_turn_pp_inplace(shadow, random_nibbles)

    # Commit only after every required native input and deterministic roll
    # has been validated. Preserve references held by callers.
    for unit_name, shadow_unit in shadow.units.items():
        original = state.units.get(unit_name)
        if original is None:
            state.units[unit_name] = deepcopy(shadow_unit)
        else:
            for field_name, value in vars(shadow_unit).items():
                setattr(original, field_name, deepcopy(value))
    for pilot_name, shadow_pilot in shadow.pilots.items():
        original = state.pilots.get(pilot_name)
        if original is None:
            state.pilots[pilot_name] = deepcopy(shadow_pilot)
        else:
            for field_name, value in vars(shadow_pilot).items():
                setattr(original, field_name, deepcopy(value))
    state.scene_events.extend(
        deepcopy(shadow.scene_events[len(state.scene_events):])
    )
    return report
