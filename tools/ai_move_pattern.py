"""Native Map.moveAsMovePattern: target selection and approach routing (IMP 0xabed)."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Literal

from tools.ai_expectation import native_unit_is_enemy
from tools.mobility_map import (
    MobilityMap, build_mobility_map, build_unit_placement_grid,
    empty_cell_near_cell,
)
from tools.movement_path import reconstruct_backpointer_path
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
    field_types: tuple[int, ...]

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
        field_types=tuple(field_grid.field_types),
    )


@dataclass(frozen=True)
class NativeAIMovePatternRoute:
    """Second native phase: occupied-cell queue, approach point and move path."""

    unit_name: str
    target_position: Position
    unit_placed_after_place_all: bytes
    queue_positions: tuple[Position, ...]
    selected_approach_position: Position | None
    move_unit_requested_position: Position | None
    resolved_destination: Position | None
    movement_waypoints: tuple[Position, ...]


def route_native_ai_move_pattern(
    state: RuntimeState,
    selection: NativeAIMovePatternSelection,
) -> NativeAIMovePatternRoute:
    """Reconstruct the second phase of Map.moveAsMovePattern: from ARMv7.

    Native order:
    1. Build a temporary backpointer map rooted at the selected target with
       the fixed 0x26ac mobility argument and Unit.movementType. Keep its
       cellMobility array for candidate scoring and its scratchPad for routing;
       restore the first actor-rooted cellMobility array on Map.
    2. Call Map.placeAllUnits, clear the actor's original cell, and seed
       PointQueue with that original CGPoint.
    3. FIFO expansion checks right, down, left, up. It enqueues only occupied
       neighbours whose actor-rooted cellMobility is strictly greater than
       0x2710, clearing unitPlaced as each is enqueued.
    4. Every popped cell with unitPlaced == 0 competes by descending
       target-rooted cellMobility. Equal mobility is resolved by the smaller
       abs(abs(dx) - abs(dy)) relative to the actor's original cell. Strict
       comparisons retain the first full tie.
    5. The selected point is passed to Map.moveUnit:toCell:. That method uses
       placeEnemiesOfUnit: / emptyCellNearCell: and the retained scratchPad
       backpointers to resolve the final empty destination and movement path.
    """
    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    if not isinstance(selection, NativeAIMovePatternSelection):
        raise ValueError("selection must be a NativeAIMovePatternSelection")
    active_name = state.stage.active_unit
    if active_name != selection.unit_name:
        raise ValueError("selection does not match GameStage.activeUnit")
    active = state.units.get(active_name)
    if active is None or active.cell_position != selection.origin:
        raise ValueError("active Unit position changed after target selection")
    target = selection.selected_position
    first_map = selection.mobility_map
    area = first_map.width * first_map.height
    if target is None:
        return NativeAIMovePatternRoute(
            active_name, selection.origin, bytes(area), (), None, None, None, ()
        )
    first_map.index(target)

    movement_type = calculate_movement_type(state, active_name)

    # Native code temporarily builds a target-rooted backpointer map with the
    # fixed 0x26ac budget, then restores the original actor-rooted cellMobility
    # array while retaining the target-rooted scratchPad/backpointers.
    target_path_map = build_mobility_map(
        # The FieldTypeGrid is retained with the target-selection result so
        # this temporary backpointer map uses the original terrain.
        selection.field_types,
        first_map.width,
        first_map.height,
        target,
        0x26AC,
        movement_type,
        unit_placed=bytes(area),
    )
    approach_map = MobilityMap(
        width=target_path_map.width,
        height=target_path_map.height,
        cell_mobility=first_map.cell_mobility,
        backpointers=target_path_map.backpointers,
        start=target,
    )

    # Map.placeAllUnits is a distinct step after the target-rooted map build.
    mapped_positions: list[Position] = []
    for mapped_name in state.stage.map_units:
        if not isinstance(mapped_name, str) or not mapped_name:
            raise ValueError("Map.unitList contains an invalid Unit reference")
        mapped = state.units.get(mapped_name)
        if mapped is None or not isinstance(mapped.cell_position, Position):
            raise ValueError(f"Map.unitList Unit {mapped_name!r} has no resolved cellPosition")
        mapped_positions.append(mapped.cell_position)
    placed = bytearray(build_unit_placement_grid(
        approach_map.width, approach_map.height, mapped_positions
    ))
    placed[approach_map.index(selection.origin)] = 0

    # PointQueue.addPoint: is tail insertion; removePoint pops the head.
    # The native seed is the actor's saved original CGPoint, not the target.
    queue: deque[Position] = deque((selection.origin,))
    queue_positions: list[Position] = []
    best_position: Position | None = None
    best_remaining = 0
    best_axis_delta = 0x270F
    directions = ((1, 0), (0, 1), (-1, 0), (0, -1))

    while queue:
        current = queue.popleft()
        queue_positions.append(current)
        current_index = approach_map.index(current)
        # The second, target-rooted map is temporarily kept in scratch storage
        # for candidate scoring; the first actor-rooted cellMobility buffer is
        # restored on Map and is used only for the neighbour reachability gate.
        current_remaining = target_path_map.cell_mobility[current_index]

        if placed[current_index] == 0:
            dx = abs(current.x - selection.origin.x)
            dy = abs(current.y - selection.origin.y)
            axis_delta = abs(dx - dy)
            if (
                current_remaining > best_remaining
                or (
                    current_remaining == best_remaining
                    and axis_delta < best_axis_delta
                )
            ):
                best_position = current
                best_remaining = current_remaining
                best_axis_delta = axis_delta

        for dx, dy in directions:
            x, y = current.x + dx, current.y + dy
            if not (0 <= x < approach_map.width and 0 <= y < approach_map.height):
                continue
            index = y * approach_map.width + x
            if first_map.cell_mobility[index] <= 0x2710 or placed[index] == 0:
                continue
            queue.append(Position(x, y))
            placed[index] = 0

    if best_position is None:
        return NativeAIMovePatternRoute(
            active_name, target, bytes(placed), tuple(queue_positions),
            None, None, None, ()
        )

    # Native caller compares the chosen point with the original CGPoint.
    # When equal it returns without wait, hideFocus or Map.moveUnit:toCell:.
    if best_position == selection.origin:
        return NativeAIMovePatternRoute(
            unit_name=active_name,
            target_position=target,
            unit_placed_after_place_all=bytes(placed),
            queue_positions=tuple(queue_positions),
            selected_approach_position=best_position,
            move_unit_requested_position=None,
            resolved_destination=None,
            movement_waypoints=(),
        )

    # Map.moveUnit:toCell: repopulates unitPlaced with enemies only, then
    # resolves a non-enemy cell around the requested point. This does not
    # mutate Map.unitList occupancy used by placeAllUnits above.
    enemy_positions: list[Position] = []
    for mapped_name in state.stage.map_units:
        if mapped_name == active_name:
            continue
        if native_unit_is_enemy(state, active_name, mapped_name):
            enemy = state.units[mapped_name]
            if not isinstance(enemy.cell_position, Position):
                raise ValueError(f"enemy Unit {mapped_name!r} cellPosition is unresolved")
            enemy_positions.append(enemy.cell_position)
    enemy_placed = build_unit_placement_grid(
        approach_map.width, approach_map.height, enemy_positions
    )
    destination = empty_cell_near_cell(
        enemy_placed, approach_map.width, approach_map.height, best_position
    )
    # constructBackPath traces destination -> target. The forward movement
    # sequence used by Map.moveUnit is the reverse of that backpointer walk.
    path_from_focus = reconstruct_backpointer_path(
        approach_map.backpointers,
        approach_map.width,
        approach_map.height,
        target,
        destination,
    )
    waypoints = tuple(path_from_focus)
    return NativeAIMovePatternRoute(
        unit_name=active_name,
        target_position=target,
        unit_placed_after_place_all=bytes(placed),
        queue_positions=tuple(queue_positions),
        selected_approach_position=best_position,
        move_unit_requested_position=best_position,
        resolved_destination=destination,
        movement_waypoints=waypoints,
    )
