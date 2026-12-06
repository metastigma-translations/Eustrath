"""Evidence-backed Map.buildMobilityMap / visitCell reconstruction."""
from __future__ import annotations

from dataclasses import dataclass
import heapq
from collections.abc import Mapping, Sequence

from tools.runtime_state import Position
from tools.field_info import FIELD_MOVEMENT_COSTS, MOVEMENT_TYPES


@dataclass(frozen=True)
class MobilityMap:
    width: int
    height: int
    cell_mobility: tuple[int, ...]
    backpointers: bytes
    start: Position

    def index(self, cell: Position | tuple[int, int]) -> int:
        if isinstance(cell, Position):
            x, y = cell.x, cell.y
        elif isinstance(cell, tuple) and len(cell) == 2:
            x, y = cell
        else:
            raise ValueError("cell must be Position or an (x, y) tuple")
        if (
            isinstance(x, bool) or isinstance(y, bool)
            or not isinstance(x, int) or not isinstance(y, int)
            or not (0 <= x < self.width and 0 <= y < self.height)
        ):
            raise ValueError(f"cell {cell!r} is outside the {self.width}x{self.height} map")
        return y * self.width + x

    def remaining_at(self, cell: Position | tuple[int, int]) -> int:
        return self.cell_mobility[self.index(cell)]

    def can_reach(self, cell: Position | tuple[int, int]) -> bool:
        return self.remaining_at(cell) > 0


def _position(value: Position | tuple[int, int], label: str) -> Position:
    if isinstance(value, Position):
        result = value
    elif isinstance(value, tuple) and len(value) == 2:
        x, y = value
        if (
            isinstance(x, bool) or isinstance(y, bool)
            or not isinstance(x, int) or not isinstance(y, int)
        ):
            raise ValueError(f"{label} must contain two integer coordinates")
        result = Position(x, y)
    else:
        raise ValueError(f"{label} must be Position or an (x, y) tuple")
    return result


def build_mobility_map(
    terrain_types: Sequence[int],
    width: int,
    height: int,
    start: Position | tuple[int, int],
    mobility: int,
    movement_type: int,
    terrain_costs: Mapping[int, Sequence[int]] | None = None,
    unit_placed: Sequence[int] | bytes | bytearray | None = None,
    *,
    occupied_cell_cost: int = 36,
) -> MobilityMap:
    """Reconstruct Map.buildMobilityMap:mobility:movement: with native costs.

    The default terrain table is decoded from the binary's DLFieldInfoTable.
    Its first three signed-short values are the Walk, Hover, and Fly costs.
    The original lookup uses a 16-short stride between field records, while
    valid Unit.movementType values are 0..2; the other record values are field
    combat modifiers and string pointers, not additional movement modes.
    Callers may provide a replacement map of fieldType -> three costs.

    Occupied cells use the fixed cost 0x24 (36). Remaining mobility is
    initialized at the origin to unit.mobility + 1; a candidate is accepted
    only when its remaining value is strictly greater than the existing cell
    value. The native point expansion uses four cardinal neighbours and its
    order is selected from the current scratchPad direction.

    PointQueue.addPoint:priority: inserts in ascending priority order and
    inserts newer equal-priority nodes before older ones; removePoint pops the
    first node. A queued point is expanded using its current cellMobility
    value, as the native loop does, rather than a stale queued priority.
    """
    if isinstance(width, bool) or not isinstance(width, int) or width <= 0:
        raise ValueError("width must be a positive integer")
    if isinstance(height, bool) or not isinstance(height, int) or height <= 0:
        raise ValueError("height must be a positive integer")
    area = width * height
    if len(terrain_types) != area:
        raise ValueError(f"terrain grid has {len(terrain_types)} cells; expected {area}")
    if isinstance(mobility, bool) or not isinstance(mobility, int) or mobility < 0:
        raise ValueError("mobility must be a non-negative integer")
    if mobility + 1 > 0x7FFFFFFF:
        raise ValueError("mobility exceeds the native signed 32-bit cellMobility range")
    if isinstance(movement_type, bool) or not isinstance(movement_type, int) or not 0 <= movement_type < len(MOVEMENT_TYPES):
        raise ValueError(f"movement_type must be one of 0..{len(MOVEMENT_TYPES) - 1} ({', '.join(MOVEMENT_TYPES)})")
    if terrain_costs is None:
        terrain_costs = FIELD_MOVEMENT_COSTS
    if isinstance(occupied_cell_cost, bool) or not isinstance(occupied_cell_cost, int) or not 0 <= occupied_cell_cost <= 0x7FFF:
        raise ValueError("occupied_cell_cost must be a non-negative signed 16-bit value")
    if unit_placed is not None and len(unit_placed) != area:
        raise ValueError(f"unit_placed grid has {len(unit_placed)} cells; expected {area}")

    origin = _position(start, "start")
    if not (0 <= origin.x < width and 0 <= origin.y < height):
        raise ValueError(f"start cell ({origin.x}, {origin.y}) is outside the {width}x{height} map")

    for index, terrain in enumerate(terrain_types):
        if isinstance(terrain, bool) or not isinstance(terrain, int) or not 0 <= terrain <= 0xFFFF:
            raise ValueError(f"terrain type at index {index} must be an unsigned 16-bit integer")

    remaining = [0] * area
    backpointers = bytearray(area)
    start_index = origin.y * width + origin.x
    start_remaining = mobility + 1
    remaining[start_index] = start_remaining
    backpointers[start_index] = 1

    # Native visit directions are codes 2=right, 3=down, 4=left, 5=up.
    # constructBackPath walks in the inverse direction for each stored code.
    neighbours_by_backpointer = {
        1: ((1, 0, 2), (0, 1, 3), (-1, 0, 4), (0, -1, 5)),
        2: ((1, 0, 2), (0, 1, 3), (-1, 0, 4), (0, -1, 5)),
        3: ((0, 1, 3), (1, 0, 2), (-1, 0, 4), (0, -1, 5)),
        4: ((-1, 0, 4), (1, 0, 2), (0, 1, 3), (0, -1, 5)),
        5: ((0, -1, 5), (1, 0, 2), (0, 1, 3), (-1, 0, 4)),
    }

    # PointQueue uses ascending priorities and LIFO insertion for equal scores.
    queue: list[tuple[int, int, int]] = []
    sequence = 0

    def enqueue(cell_index: int, priority: int) -> None:
        nonlocal sequence
        heapq.heappush(queue, (priority, -sequence, cell_index))
        sequence += 1

    enqueue(start_index, start_remaining)

    while queue:
        _queued_priority, _tie_order, current_index = heapq.heappop(queue)
        current_remaining = remaining[current_index]
        if current_remaining <= 0:
            continue

        x = current_index % width
        y = current_index // width

        parent_code = backpointers[current_index]
        neighbours = neighbours_by_backpointer.get(
            parent_code, neighbours_by_backpointer[1]
        )

        for dx, dy, direction_code in neighbours:
            nx, ny = x + dx, y + dy
            if not (0 <= nx < width and 0 <= ny < height):
                continue

            next_index = ny * width + nx
            if unit_placed is not None and unit_placed[next_index] != 0:
                step_cost = occupied_cell_cost
            else:
                terrain = terrain_types[next_index]
                row = terrain_costs.get(terrain)
                if row is None:
                    raise ValueError(f"missing terrain cost row for field type {terrain}")
                if len(row) != len(MOVEMENT_TYPES):
                    raise ValueError(
                        f"terrain cost row {terrain} has {len(row)} entries; expected {len(MOVEMENT_TYPES)}"
                    )
                step_cost = row[movement_type]
                if (
                    isinstance(step_cost, bool) or not isinstance(step_cost, int)
                    or not -0x8000 <= step_cost <= 0x7FFF
                ):
                    raise ValueError(
                        f"terrain cost for field type {terrain}, movement type {movement_type} "
                        "must be a signed 16-bit integer"
                    )
                if step_cost < 0:
                    raise ValueError(
                        f"negative movement cost for field type {terrain} is unsupported"
                    )

            candidate = current_remaining - step_cost
            if candidate > remaining[next_index]:
                remaining[next_index] = candidate
                backpointers[next_index] = direction_code
                enqueue(next_index, candidate)

    return MobilityMap(width, height, tuple(remaining), bytes(backpointers), origin)


def build_unit_placement_grid(
    width: int,
    height: int,
    unit_positions: Sequence[Position | tuple[int, int]],
) -> bytes:
    """Mirror Map.clearUnitPlacement + Map.placeAllUnits.

    Native Map.placeAllUnits enumerates Map.unitList and marks each Unit's
    current cell in the byte unitPlaced grid. Missing positions and off-map
    coordinates fail closed instead of silently omitting an occupant.
    """
    if isinstance(width, bool) or not isinstance(width, int) or width <= 0:
        raise ValueError("width must be a positive integer")
    if isinstance(height, bool) or not isinstance(height, int) or height <= 0:
        raise ValueError("height must be a positive integer")

    placed = bytearray(width * height)
    for index, value in enumerate(unit_positions):
        if isinstance(value, Position):
            cell = value
        elif isinstance(value, tuple) and len(value) == 2:
            x, y = value
            if (
                isinstance(x, bool) or isinstance(y, bool)
                or not isinstance(x, int) or not isinstance(y, int)
            ):
                raise ValueError(f"Map.unitList position {index} must contain integer coordinates")
            cell = Position(x, y)
        else:
            raise ValueError(f"Map.unitList position {index} is missing or malformed")

        if not (0 <= cell.x < width and 0 <= cell.y < height):
            raise ValueError(
                f"Map.unitList position {index} ({cell.x}, {cell.y}) is outside the {width}x{height} map"
            )
        placed[cell.y * width + cell.x] = 1

    return bytes(placed)


def empty_cell_near_cell(
    unit_placed: Sequence[int] | bytes | bytearray,
    width: int,
    height: int,
    target: Position | tuple[int, int],
    *,
    max_radius: int = 99,
) -> Position:
    """Mirror Map.emptyCellNearCell: using its native Manhattan-ring scan.

    The native method first returns the requested cell when its unitPlaced
    byte is zero. Otherwise it scans radius 1..99, checking each diamond ring
    in the original four-edge order (top, right, bottom, left). Each edge is
    visited from its corner toward the next edge. The first in-bounds empty
    cell wins; no Euclidean-nearest or row-major fallback is substituted.
    """
    if isinstance(width, bool) or not isinstance(width, int) or width <= 0:
        raise ValueError("width must be a positive integer")
    if isinstance(height, bool) or not isinstance(height, int) or height <= 0:
        raise ValueError("height must be a positive integer")
    if len(unit_placed) != width * height:
        raise ValueError(
            f"unit_placed grid has {len(unit_placed)} cells; expected {width * height}"
        )
    if isinstance(max_radius, bool) or not isinstance(max_radius, int) or not 1 <= max_radius <= 99:
        raise ValueError("max_radius must be an integer in the native 1..99 search range")

    point = _position(target, "target")
    if not (0 <= point.x < width and 0 <= point.y < height):
        raise ValueError(
            f"target cell ({point.x}, {point.y}) is outside the {width}x{height} map"
        )

    def is_empty(x: int, y: int) -> bool:
        return 0 <= x < width and 0 <= y < height and unit_placed[y * width + x] == 0

    if is_empty(point.x, point.y):
        return point

    for radius in range(1, max_radius + 1):
        for offset in range(radius):
            # These four expressions reproduce the native ARMv7 loop order.
            candidates = (
                (point.x + offset, point.y + offset - radius),
                (point.x + radius - offset, point.y + offset),
                (point.x - offset, point.y + radius - offset),
                (point.x + offset - radius, point.y - offset),
            )
            for x, y in candidates:
                if is_empty(x, y):
                    return Position(x, y)

    raise ValueError(
        f"no empty map cell found within the native radius-{max_radius} search"
    )
