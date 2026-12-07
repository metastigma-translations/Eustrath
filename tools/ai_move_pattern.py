"""Native Map.moveAsMovePattern: target selection (ARMv7 IMP 0xabed).

This module reconstructs the first half of the operation: Map's cleared
pathfinding buffers, the AI mobility map (+0x2710), and MovePattern target
selection. It deliberately does not claim the later placeAllUnits / queue /
approach-cell / moveUnit:toCell: path is complete.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from tools.ai_expectation import native_unit_is_enemy
from tools.mobility_map import MobilityMap, build_mobility_map
from tools.runtime_state import Position, Region, RuntimeState
from tools.unit_movement_stats import calculate_mobility, calculate_movement_type
from tools.validate_maps import FieldTypeGrid


@dataclass(frozen=True)
class NativeAIMovePatternSelection:
    """Target cell selected by the native MovePattern switch, before routing."""

    unit_name: str
    move_pattern: int
    origin: Position
    selection_kind: Literal[
        "nearest_enemy",
        "highest_enemy_mobility",
        "target_unit",
        "target_position",
        "target_region",
        "no_target",
    ]
    selected_position: Position | None
    selected_unit_name: str | None
    selection_score: int | None
    mobility_map: MobilityMap

    @property
    def selected(self) -> bool:
        return self.selected_position is not None


def build_native_ai_move_pattern_map(
    state: RuntimeState,
    field_grid: FieldTypeGrid,
) -> MobilityMap:
    """Mirror moveAsMovePattern:'s preparePathFinding + mobility setup.

    The native method calls preparePathFindingForUnit: (which clears the
    cellMobility and unitPlaced buffers), reads Unit.aiMobility and adds
    0x2710 (10000), then builds the map with Unit.movementType. This first
    mobility pass has no occupied-cell penalty: Map.placeAllUnits is a later,
    distinct phase after target selection.
    """
    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    if not isinstance(field_grid, FieldTypeGrid):
        raise ValueError("field_grid must be a FieldTypeGrid")
    active_name = state.stage.active_unit
    if not isinstance(active_name, str) or not active_name:
        raise ValueError("GameStage.activeUnit is unresolved")
    active = state.units.get(active_name)
    if active is None:
        raise ValueError(f"active Unit {active_name!r} is not loaded")
    origin = active.cell_position
    if not isinstance(origin, Position):
        raise ValueError(f"active Unit {active_name!r} cellPosition is unresolved")
    if (
        isinstance(active.move_pattern, bool)
        or not isinstance(active.move_pattern, int)
        or not 0 <= active.move_pattern <= 5
    ):
        raise ValueError(f"Unit {active_name!r} movePattern must be in native range 0..5")

    if field_grid.width <= 0 or field_grid.height <= 0:
        raise ValueError("field grid dimensions must be positive")
    area = field_grid.width * field_grid.height
    if len(field_grid.field_types) != area:
        raise ValueError("field grid dimensions do not match its field-type array")

    # Unit.aiMobility returns zero for MovePattern 5; otherwise it forwards
    # Unit.mobility. Keep the special case explicit rather than using the
    # generic Unit movement helper blindly.
    ai_mobility = (
        0 if active.move_pattern == 5
        else calculate_mobility(state, active_name)
    )
    movement_type = calculate_movement_type(state, active_name)
    return build_mobility_map(
        field_grid.field_types,
        field_grid.width,
        field_grid.height,
        origin,
        ai_mobility + 10000,
        movement_type,
        unit_placed=bytes(area),
    )


def select_native_ai_move_pattern_target(
    state: RuntimeState,
    field_grid: FieldTypeGrid,
    *,
    mobility_map: MobilityMap | None = None,
) -> NativeAIMovePatternSelection:
    """Mirror the MovePattern switch's target selection before approach routing.

    Native Map.unitList is scanned in order for patterns 0 and 1. Strict
    comparisons retain the first equal candidate. Pattern 4 scans the
    half-open targetRegion in X-major, then Y-major order, also using strict
    greater-than. Patterns 2/3 take targetUnit/targetPos directly. Pattern 5
    has no target and performs no selection.
    """
    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    if not isinstance(field_grid, FieldTypeGrid):
        raise ValueError("field_grid must be a FieldTypeGrid")
    active_name = state.stage.active_unit
    if not isinstance(active_name, str) or not active_name:
        raise ValueError("GameStage.activeUnit is unresolved")
    active = state.units.get(active_name)
    if active is None:
        raise ValueError(f"active Unit {active_name!r} is not loaded")
    origin = active.cell_position
    if not isinstance(origin, Position):
        raise ValueError(f"active Unit {active_name!r} cellPosition is unresolved")
    move_pattern = active.move_pattern
    if (
        isinstance(move_pattern, bool)
        or not isinstance(move_pattern, int)
        or not 0 <= move_pattern <= 5
    ):
        raise ValueError(f"Unit {active_name!r} movePattern must be in native range 0..5")

    if mobility_map is None:
        mobility_map = build_native_ai_move_pattern_map(state, field_grid)
    if not isinstance(mobility_map, MobilityMap):
        raise ValueError("mobility_map must be a MobilityMap")
    if mobility_map.width != field_grid.width or mobility_map.height != field_grid.height:
        raise ValueError("mobility map dimensions do not match the field grid")
    if mobility_map.start != origin:
        raise ValueError("mobility map origin does not match active Unit cellPosition")

    kind: Literal[
        "nearest_enemy",
        "highest_enemy_mobility",
        "target_unit",
        "target_position",
        "target_region",
        "no_target",
    ]
    selected_position: Position | None = None
    selected_unit_name: str | None = None
    score: int | None = None

    if move_pattern == 0:
        kind = "nearest_enemy"
        best_distance = 0x270F
        unit_order = state.stage.map_units
        if not isinstance(unit_order, (list, tuple)):
            raise ValueError("Map.unitList order is unresolved")
        for candidate_name in unit_order:
            if not isinstance(candidate_name, str) or not candidate_name:
                raise ValueError("Map.unitList contains an invalid Unit reference")
            if candidate_name == active_name:
                continue
            candidate = state.units.get(candidate_name)
            if candidate is None:
                raise ValueError(f"Map.unitList Unit {candidate_name!r} is not loaded")
            if not native_unit_is_enemy(state, active_name, candidate_name):
                continue
            position = candidate.cell_position
            if not isinstance(position, Position):
                raise ValueError(f"enemy Unit {candidate_name!r} cellPosition is unresolved")
            mobility_map.index(position)
            distance = abs(position.x - origin.x) + abs(position.y - origin.y)
            if distance < best_distance:
                best_distance = distance
                selected_position = position
                selected_unit_name = candidate_name
        if selected_position is not None:
            score = best_distance

    elif move_pattern == 1:
        kind = "highest_enemy_mobility"
        best_remaining = 0
        unit_order = state.stage.map_units
        if not isinstance(unit_order, (list, tuple)):
            raise ValueError("Map.unitList order is unresolved")
        for candidate_name in unit_order:
            if not isinstance(candidate_name, str) or not candidate_name:
                raise ValueError("Map.unitList contains an invalid Unit reference")
            if candidate_name == active_name:
                continue
            candidate = state.units.get(candidate_name)
            if candidate is None:
                raise ValueError(f"Map.unitList Unit {candidate_name!r} is not loaded")
            if not native_unit_is_enemy(state, active_name, candidate_name):
                continue
            position = candidate.cell_position
            if not isinstance(position, Position):
                raise ValueError(f"enemy Unit {candidate_name!r} cellPosition is unresolved")
            remaining = mobility_map.remaining_at(position)
            if remaining > best_remaining:
                best_remaining = remaining
                selected_position = position
                selected_unit_name = candidate_name
        if selected_position is not None:
            score = best_remaining

    elif move_pattern == 2:
        kind = "target_unit"
        target_name = active.target.unit_name
        if target_name is not None:
            target = state.units.get(target_name)
            if target is None:
                raise ValueError(f"Unit.targetUnit {target_name!r} is not loaded")
            if not isinstance(target.cell_position, Position):
                raise ValueError(f"Unit.targetUnit {target_name!r} cellPosition is unresolved")
            mobility_map.index(target.cell_position)
            selected_position = target.cell_position
            selected_unit_name = target_name

    elif move_pattern == 3:
        kind = "target_position"
        if active.target.position is not None:
            mobility_map.index(active.target.position)
            selected_position = active.target.position

    elif move_pattern == 4:
        kind = "target_region"
        region = active.target.region
        if region is not None:
            values = (region.x, region.y, region.width, region.height)
            if any(isinstance(v, bool) or not isinstance(v, int) for v in values):
                raise ValueError("Unit.targetRegion coordinates and size must be integers")
            if region.width > 0 and region.height > 0:
                x_start = max(0, region.x)
                y_start = max(0, region.y)
                x_end = min(field_grid.width, region.x + region.width)
                y_end = min(field_grid.height, region.y + region.height)
                best_remaining = 0
                # The native nested loops increment X in the outer loop, Y
                # in the inner loop. Strict > keeps the first equal cell.
                for x in range(x_start, x_end):
                    for y in range(y_start, y_end):
                        position = Position(x, y)
                        remaining = mobility_map.remaining_at(position)
                        if remaining > best_remaining:
                            best_remaining = remaining
                            selected_position = position
                if selected_position is not None:
                    score = best_remaining

    else:
        kind = "no_target"

    return NativeAIMovePatternSelection(
        unit_name=active_name,
        move_pattern=move_pattern,
        origin=origin,
        selection_kind=kind,
        selected_position=selected_position,
        selected_unit_name=selected_unit_name,
        selection_score=score,
        mobility_map=mobility_map,
    )
