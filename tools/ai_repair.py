"""Native Map.repairByAI: candidate and repair-position selection.

Recovered from the original ARMv7 Eustrath executable:
Map.repairByAI: (Thumb 0xa24c), Unit.aiMobility (0xe5a8),
Unit.isAllyUnit: (0xe47c), and Unit.health (0xf5d8).

This module reconstructs the decision/selection half only. It does not move
the actor or invoke GameStage.repairUnit:; those are separate native side
effects and remain explicit caller responsibilities.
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
from tools.unit_movement_stats import (
    calculate_max_hp,
    calculate_mobility,
    calculate_movement_type,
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


def _pilot_faction(state: RuntimeState, unit: UnitState, *, nil_is_zero: bool) -> int:
    if unit.pilot_name is None:
        if nil_is_zero:
            # Objective-C nil messaging for -faction returns integer zero.
            return 0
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
    # Unit.isAllyUnit: first checks that the receiver (candidate) has a Pilot.
    if candidate.pilot_name is None:
        return False
    candidate_faction = _pilot_faction(state, candidate, nil_is_zero=False)
    active_faction = _pilot_faction(state, active_unit, nil_is_zero=True)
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


def prepare_ai_repair_selection(
    state: RuntimeState,
    terrain_types: Sequence[int],
    width: int,
    height: int,
    *,
    terrain_costs: Mapping[int, Sequence[int]] | None = None,
) -> AIRepairSelection | None:
    """Build the native AI movement map, then run Map.repairByAI: selection.

    The AI mobility getter returns zero for movePattern == 5 and otherwise
    delegates to Unit.mobility. The movement map is built with Map.unitList
    occupancy and native Unit.movementType; Map.repairByAI: then refreshes
    placement and clears the active Unit's cell before selecting a destination.

    The result is a decision only: movement execution and the stage repair
    callback are intentionally not performed here.
    """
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
    if active_unit.move_pattern is None:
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
    ai_mobility = 0 if active_unit.move_pattern == 5 else calculate_mobility(state, active_name)
    movement_type = calculate_movement_type(state, active_name)
    movement_map = build_mobility_map(
        terrain_types,
        width,
        height,
        active_unit.cell_position,
        ai_mobility,
        movement_type,
        terrain_costs=terrain_costs,
        unit_placed=placement,
    )
    return select_ai_repair_action(state, movement_map, placement)
