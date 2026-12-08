"""Headless reconstruction of the native Map.repairByAI: operation.

Recovered from the original ARMv7 Eustrath executable:
Map.repairByAI: (IMP 0xa24d / Thumb 0xa24c), Unit.aiMobility (0xe5a9 /
0xe5a8), Unit.isAllyUnit: (0xe47d / 0xe47c), Unit.health (0xf5d9 /
0xf5d8), and GameStage.repairUnit: (0x1d7e1).

This module builds the native mobility/occupancy inputs, selects the repair
target and approach cell, and models the action's conditional movement and
repair side effects. The surrounding GameStage.runNonPlayerTurn canRepair
gate and early signalTurnFinished branch are composed by HeadlessScenarioRuntime.
Rendering, audio playback and blocking UI waits remain external requests.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import struct

from tools.mobility_map import (
    MobilityMap,
    build_mobility_map,
    build_unit_placement_grid,
)
from tools.runtime_state import Position, RuntimeState, UnitState
from tools.attack_result import (
    PilotExperienceApplication,
    adjusted_hp,
    commit_pilot_experience_gain,
    prepare_pilot_experience_gain,
)
from tools.pilot_info import (
    PILOT_REPAIR_PP_USED_INDICES,
    pilot_repair_pp_used,
)
from tools.unit_movement_stats import (
    calculate_max_hp,
    calculate_mobility,
    calculate_movement_type,
    resolve_unit_info,
)


@dataclass(frozen=True)
class AIRepairSelection:
    """The ally and adjacent destination chosen by native Map.repairByAI:."""

    active_unit_name: str
    repair_unit_name: str
    active_start: Position
    destination: Position
    target_health: float
    destination_mobility: int

    @property
    def move_required(self) -> bool:
        """Native Map.repairByAI: skips Map.moveUnit:toCell: at the origin."""
        return self.destination != self.active_start


def _float32(value: float) -> float:
    """Round a Python ratio to the IEEE-754 single precision used by ARM."""
    return struct.unpack("<f", struct.pack("<f", value))[0]


def _pilot_faction(state: RuntimeState, unit: UnitState) -> int:
    if unit.pilot_name is None:
        raise ValueError(f"Unit {unit.name!r} has no Pilot")
    pilot = state.pilots.get(unit.pilot_name)
    if pilot is None:
        raise ValueError(
            f"Unit {unit.name!r} references unloaded Pilot {unit.pilot_name!r}"
        )
    faction = pilot.faction
    if isinstance(faction, bool) or not isinstance(faction, int):
        raise ValueError(f"Pilot {pilot.name!r} faction is unresolved")
    return faction


def _is_native_ally(
    state: RuntimeState,
    candidate: UnitState,
    active_unit: UnitState,
) -> bool:
    # Unit.isAllyUnit: rejects a nil receiver Pilot. Pilot.isAlly: also returns
    # NO when the other Unit has no Pilot; only two Pilots reach faction compare.
    if candidate.pilot_name is None or active_unit.pilot_name is None:
        return False
    candidate_faction = _pilot_faction(state, candidate)
    active_faction = _pilot_faction(state, active_unit)
    return candidate_faction == active_faction


def _native_health(state: RuntimeState, unit: UnitState) -> float:
    # Unit.health is a float32 division: currentHP / maxHP.
    current_hp = unit.current_hp
    if isinstance(current_hp, bool) or not isinstance(current_hp, int):
        raise ValueError(f"Unit {unit.name!r} currentHP is unresolved")
    maximum_hp = calculate_max_hp(state, unit.name)
    if isinstance(maximum_hp, bool) or not isinstance(maximum_hp, int) or maximum_hp <= 0:
        raise ValueError(f"Unit {unit.name!r} maxHP must be a positive integer")
    return _float32(current_hp / maximum_hp)


def select_ai_repair_action(
    state: RuntimeState,
    mobility_map: MobilityMap,
    unit_placed: Sequence[int] | bytes | bytearray,
) -> AIRepairSelection | None:
    """Select the most damaged eligible ally and its best adjacent free cell.

    unit_placed must represent Map.placeAllUnits after the mobility map was
    built. This method clears the active Unit's own cell in a private copy,
    matching Map.repairByAI: before testing candidate repair positions.

    Native ordering and comparisons:
    - Walk Map.unitList in its existing order.
    - Exclude the active Unit; require Unit.isAllyUnit:.
    - Require Unit.health < 0.5, then retain only strictly lower health than
      the best ally already found (first candidate wins equal-health ties).
    - Skip a candidate only when its own cellMobility value is negative.
    - Test adjacent cells left, right, up, down. A cell is eligible when its
      cellMobility is nonzero and its unitPlaced byte is zero.
    - Pick the eligible adjacent cell with the greatest cellMobility. Strict
      comparison preserves the first cell in native order on equal scores.
    - A candidate becomes the new global best only if it has an eligible
      adjacent cell; an injured ally with no free reachable neighbour does
      not block a later candidate.
    """
    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    if not isinstance(mobility_map, MobilityMap):
        raise ValueError("mobility_map must be a MobilityMap")

    active_name = state.stage.active_unit
    if not isinstance(active_name, str) or not active_name:
        raise ValueError("GameStage.activeUnit is unresolved")
    active_unit = state.units.get(active_name)
    if active_unit is None:
        raise ValueError(f"active Unit {active_name!r} is not loaded")
    origin = active_unit.cell_position
    if not isinstance(origin, Position):
        raise ValueError(f"active Unit {active_name!r} cellPosition is unresolved")
    if origin != mobility_map.start:
        raise ValueError("mobility map origin does not match active Unit cellPosition")

    area = mobility_map.width * mobility_map.height
    if len(mobility_map.cell_mobility) != area:
        raise ValueError("mobility map cellMobility array has an invalid size")
    if len(unit_placed) != area:
        raise ValueError(f"unitPlaced has {len(unit_placed)} cells; expected {area}")
    placed = bytearray(area)
    for index, value in enumerate(unit_placed):
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 255:
            raise ValueError(f"unitPlaced[{index}] must be an unsigned byte")
        placed[index] = value

    for index, value in enumerate(mobility_map.cell_mobility):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"cellMobility[{index}] must be an integer")

    # Native repairByAI: calls placeAllUnits, then clears the actor's current
    # cell so that it may be selected as the repair approach position.
    origin_index = mobility_map.index(origin)
    placed[origin_index] = 0

    unit_order = state.stage.map_units
    if not isinstance(unit_order, (list, tuple)):
        raise ValueError("Map.unitList order is unresolved")

    best_health = 0.5
    best_selection: AIRepairSelection | None = None

    for candidate_name in unit_order:
        if not isinstance(candidate_name, str) or not candidate_name:
            raise ValueError("Map.unitList contains an invalid Unit reference")
        if candidate_name == active_name:
            continue
        candidate = state.units.get(candidate_name)
        if candidate is None:
            raise ValueError(f"Map.unitList Unit {candidate_name!r} is not loaded")
        if not _is_native_ally(state, candidate, active_unit):
            continue

        candidate_position = candidate.cell_position
        if not isinstance(candidate_position, Position):
            raise ValueError(f"Unit {candidate_name!r} cellPosition is unresolved")
        candidate_index = mobility_map.index(candidate_position)
        if mobility_map.cell_mobility[candidate_index] < 0:
            continue

        health = _native_health(state, candidate)
        if not health < best_health:
            continue

        x, y = candidate_position.x, candidate_position.y
        # The order is taken directly from the ARM control flow:
        # x-1, x+1, y-1, y+1.
        neighbours: list[Position] = []
        if x > 0:
            neighbours.append(Position(x - 1, y))
        if x + 1 < mobility_map.width:
            neighbours.append(Position(x + 1, y))
        if y > 0:
            neighbours.append(Position(x, y - 1))
        if y + 1 < mobility_map.height:
            neighbours.append(Position(x, y + 1))

        candidate_destination: Position | None = None
        candidate_score = 0
        for position in neighbours:
            index = mobility_map.index(position)
            score = mobility_map.cell_mobility[index]
            if score == 0 or placed[index] != 0:
                continue
            if score > candidate_score:
                candidate_destination = position
                candidate_score = score

        if candidate_destination is not None:
            best_health = health
            best_selection = AIRepairSelection(
                active_unit_name=active_name,
                repair_unit_name=candidate_name,
                active_start=origin,
                destination=candidate_destination,
                target_health=health,
                destination_mobility=candidate_score,
            )

    return best_selection


@dataclass(frozen=True)
class AIRepairMapPreparation:
    mobility_map: MobilityMap
    unit_placed: bytes


@dataclass(frozen=True)
class GameStageRepairApplication:
    active_unit_name: str
    repair_unit_name: str
    active_pilot_name: str | None
    repair_amount: int
    advanced_repair_unit: bool
    hp_before: int
    hp_after: int
    hp_restored: int
    experience_base: int | None
    experience_gain: int | None
    experience_application: PilotExperienceApplication | None
    will_power_change_before: int | None
    will_power_change_after: int | None
    pp_used_indices: tuple[int, ...]
    did_repair: bool


@dataclass(frozen=True)
class AIRepairExecution:
    selection: AIRepairSelection | None
    movement_path: tuple[Position, ...]
    repair: GameStageRepairApplication | None

    @property
    def repaired(self) -> bool:
        return self.selection is not None and self.repair is not None


def prepare_ai_repair_map(
    state: RuntimeState,
    terrain_types: Sequence[int],
    width: int,
    height: int,
    *,
    terrain_costs: Mapping[int, Sequence[int]] | None = None,
) -> AIRepairMapPreparation:
    """Build the exact mobility/occupancy inputs consumed by Map.repairByAI:."""
    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    active_name = state.stage.active_unit
    if not isinstance(active_name, str) or not active_name:
        raise ValueError("GameStage.activeUnit is unresolved")
    active_unit = state.units.get(active_name)
    if active_unit is None:
        raise ValueError(f"active Unit {active_name!r} is not loaded")
    if not isinstance(active_unit.cell_position, Position):
        raise ValueError(f"active Unit {active_name!r} cellPosition is unresolved")
    if (
        isinstance(active_unit.move_pattern, bool)
        or not isinstance(active_unit.move_pattern, int)
    ):
        raise ValueError(f"active Unit {active_name!r} movePattern is unresolved")

    unit_order = state.stage.map_units
    if not isinstance(unit_order, (list, tuple)):
        raise ValueError("Map.unitList order is unresolved")
    positions: list[Position] = []
    for unit_name in unit_order:
        unit = state.units.get(unit_name)
        if unit is None:
            raise ValueError(f"Map.unitList Unit {unit_name!r} is not loaded")
        if not isinstance(unit.cell_position, Position):
            raise ValueError(f"Unit {unit_name!r} cellPosition is unresolved")
        positions.append(unit.cell_position)

    placement = build_unit_placement_grid(width, height, positions)
    ai_mobility = (
        0 if active_unit.move_pattern == 5
        else calculate_mobility(state, active_name)
    )
    movement_type = calculate_movement_type(state, active_name)
    mobility_map = build_mobility_map(
        terrain_types,
        width,
        height,
        active_unit.cell_position,
        ai_mobility,
        movement_type,
        terrain_costs=terrain_costs,
        unit_placed=placement,
    )
    return AIRepairMapPreparation(
        mobility_map=mobility_map,
        unit_placed=placement,
    )


def prepare_ai_repair_selection(
    state: RuntimeState,
    terrain_types: Sequence[int],
    width: int,
    height: int,
    *,
    terrain_costs: Mapping[int, Sequence[int]] | None = None,
) -> AIRepairSelection | None:
    """Build the native AI movement map, then select repair target/approach."""
    prepared = prepare_ai_repair_map(
        state, terrain_types, width, height, terrain_costs=terrain_costs
    )
    return select_ai_repair_action(
        state, prepared.mobility_map, prepared.unit_placed
    )


def _pilot_level(state: RuntimeState, unit: UnitState) -> int:
    if unit.pilot_name is None:
        return 0
    pilot = state.pilots.get(unit.pilot_name)
    if pilot is None:
        raise ValueError(
            f"Unit {unit.name!r} references unloaded Pilot {unit.pilot_name!r}"
        )
    if isinstance(pilot.level, bool) or not isinstance(pilot.level, int):
        raise ValueError(f"Pilot {pilot.name!r}.level is unresolved")
    return pilot.level


def _repair_experience_for_target(
    base_experience: int,
    active_level: int,
    target_level: int,
) -> int:
    """Mirror Pilot.experience:adjustedForTarget: (ARMv7 0xcc65)."""
    if (
        isinstance(base_experience, bool)
        or not isinstance(base_experience, int)
        or not -(1 << 15) <= base_experience < (1 << 15)
    ):
        raise ValueError("Pilot.experience:adjustedForTarget: base EXP must fit signed 16-bit")
    difference = target_level - active_level
    if difference >= 0:
        gain = base_experience * (difference + 1)
    else:
        divisor = 1 - difference
        gain = base_experience // divisor
    return max(10, gain)


def apply_game_stage_repair(
    state: RuntimeState,
    repair_unit_name: str,
) -> GameStageRepairApplication:
    """Mirror GameStage.repairUnit: and Unit.repair: after repair aiming.

    Native repair amount is active Pilot level * 40 + floor(target maxHP / 10).
    UnitInfo unitId 2 is the advanced repair model and receives the whole
    amount; all other repairers receive ceil(amount / 2).
    """
    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    active_name = state.stage.active_unit
    if not isinstance(active_name, str) or not active_name:
        raise ValueError("GameStage.activeUnit is unresolved")
    active_unit = state.units.get(active_name)
    target_unit = state.units.get(repair_unit_name)
    if active_unit is None:
        raise ValueError(f"active Unit {active_name!r} is not loaded")
    if target_unit is None:
        raise ValueError(f"repair target Unit {repair_unit_name!r} is not loaded")
    if target_unit.current_hp is None:
        raise ValueError(f"repair target Unit {repair_unit_name!r} currentHP is unresolved")

    active_pilot_name = active_unit.pilot_name
    active_pilot = None
    if active_pilot_name is not None:
        active_pilot = state.pilots.get(active_pilot_name)
        if active_pilot is None:
            raise ValueError(
                f"active Unit {active_name!r} references unloaded Pilot "
                f"{active_pilot_name!r}"
            )
    active_level = _pilot_level(state, active_unit)
    target_level = _pilot_level(state, target_unit)

    unit_info = resolve_unit_info(active_unit)
    advanced = unit_info.unit_id == 2
    target_max_hp = calculate_max_hp(state, repair_unit_name)
    base_amount = active_level * 40 + target_max_hp // 10
    repair_amount = base_amount if advanced else (base_amount + 1) // 2

    hp_before = target_unit.current_hp
    hp_after = adjusted_hp(state, repair_unit_name, repair_amount)
    hp_restored = hp_after - hp_before

    if active_pilot is not None and (
        isinstance(active_pilot.faction, bool)
        or not isinstance(active_pilot.faction, int)
    ):
        raise ValueError(
            f"Pilot {active_pilot_name!r}.faction is unresolved during repair"
        )
    is_ally = active_pilot is not None and active_pilot.faction == 0
    experience_base: int | None = None
    experience_gain: int | None = None
    experience_plan = None
    if is_ally and hp_restored > 0:
        experience_base = hp_restored // 5
        experience_gain = _repair_experience_for_target(
            experience_base, active_level, target_level
        )
        experience_plan = prepare_pilot_experience_gain(
            state, active_pilot_name, experience_gain
        )

    # All arithmetic and XP inputs are preflighted before mutating Unit HP.
    state.scene_events.append({
        "type": "repair_aiming_requested",
        "method": "FieldMapScreen.showRepairAimingFromCell:toCell:",
        "from_unit": active_name,
        "from": (
            {"x": active_unit.cell_position.x, "y": active_unit.cell_position.y}
            if isinstance(active_unit.cell_position, Position) else None
        ),
        "to_unit": repair_unit_name,
        "to": (
            {"x": target_unit.cell_position.x, "y": target_unit.cell_position.y}
            if isinstance(target_unit.cell_position, Position) else None
        ),
        "rendered": False,
    })
    target_unit.current_hp = hp_after
    if (
        repair_unit_name in state.stage.map_units
        and hp_restored > 0
    ):
        state.scene_events.append({
            "type": "unit_pp_repair_effect_requested",
            "method": "Map.addEffect:wait:",
            "unit": repair_unit_name,
            "effect": 11,
            "wait": True,
            "rendered": False,
        })
        state.scene_events.append({
            "type": "map_unit_hp_animation_requested",
            "method": "animateHPChangeForUnit:from:to:",
            "unit": repair_unit_name,
            "hp_before": hp_before,
            "hp_after": hp_after,
            "rendered": False,
        })

    state.stage.did_repair = True
    will_before = None
    will_after = None
    pp_used: tuple[int, ...] = ()
    experience_application = None
    if is_ally and hp_restored > 0:
        assert active_pilot is not None and active_pilot_name is not None
        will_before = active_pilot.will_power_change
        if (
            isinstance(will_before, bool)
            or not isinstance(will_before, int)
            or not -(1 << 31) <= will_before < (1 << 31)
        ):
            raise ValueError(
                f"Pilot {active_pilot_name!r}.willPowerChange is not signed 32-bit"
            )
        assert experience_plan is not None
        state.scene_events.append({
            "type": "repair_player_pilot_save_requested",
            "method": "FieldMapScreen.savePlayerPilot:",
            "pilot": active_pilot_name,
            "rendered": False,
        })
        experience_application = commit_pilot_experience_gain(
            state, experience_plan
        )
        state.scene_events.append({
            "type": "repair_experience_display_requested",
            "method": "FieldMapScreen.setExperience:",
            "pilot": active_pilot_name,
            "experience": experience_application.gain_after_pp6,
            "rendered": False,
        })
        if active_pilot.pilot_id == 11:
            active_pilot.will_power_change = (
                ((will_before + 2 + (1 << 31)) & 0xFFFFFFFF) - (1 << 31)
            )
        will_after = active_pilot.will_power_change
        state.scene_events.append({
            "type": "repair_will_triggered",
            "method": "Pilot.triggerWillPowerChangeByRepair",
            "pilot": active_pilot_name,
            "will_power_change_before": will_before,
            "will_power_change_after": will_after,
            "trigger_applied": active_pilot.pilot_id == 11,
        })
        pp_used = pilot_repair_pp_used(active_pilot)
        state.scene_events.append({
            "type": "repair_pp_used",
            "method": "Pilot.repairPPUsed",
            "pilot": active_pilot_name,
            "cleared_indices": list(pp_used),
        })

    state.scene_events.append({
        "type": "unit_status_changed",
        "method": "GameStage.unitStatusChanged:",
        "unit": repair_unit_name,
    })
    return GameStageRepairApplication(
        active_unit_name=active_name,
        repair_unit_name=repair_unit_name,
        active_pilot_name=active_pilot_name,
        repair_amount=repair_amount,
        advanced_repair_unit=advanced,
        hp_before=hp_before,
        hp_after=hp_after,
        hp_restored=hp_restored,
        experience_base=experience_base,
        experience_gain=experience_gain,
        experience_application=experience_application,
        will_power_change_before=will_before,
        will_power_change_after=will_after,
        pp_used_indices=pp_used,
        did_repair=True,
    )
