"""Back-pointer route reconstruction matching the original ARMv7 Map.

This module consumes a resolved predecessor grid. It does not construct the
movement/reachability map or infer terrain costs.
"""
from __future__ import annotations

from collections.abc import Sequence

try:
    from tools.runtime_state import Position
except ModuleNotFoundError:  # pragma: no cover - direct script execution
    from runtime_state import Position


def _cell(value: Position | tuple[int, int] | list[int], label: str) -> Position:
    if isinstance(value, Position):
        return value
    if isinstance(value, (tuple, list)) and len(value) == 2:
        x, y = value
        if (
            isinstance(x, bool) or isinstance(y, bool)
            or not isinstance(x, int) or not isinstance(y, int)
        ):
            raise ValueError(f"{label} must contain two integer coordinates")
        return Position(x, y)
    raise ValueError(f"{label} must be Position or a two-integer coordinate pair")


def reconstruct_backpointer_path(
    backpointers: Sequence[int],
    width: int,
    height: int,
    start: Position | tuple[int, int] | list[int],
    destination: Position | tuple[int, int] | list[int],
) -> list[Position]:
    """Return destination waypoints in start-to-destination order.

    Native Map.constructBackPath: reads one byte per cell. Value 1 marks the
    origin; values 2..5 point from the current cell to its predecessor:
    2 = x-1, 3 = x+1, 4 = y-1, 5 = y+1. The native method writes directions
    while tracing backward; Map.moveUnit:toCell: consumes them in reverse.
    This function returns the resulting forward waypoint list, excluding the
    starting cell and including the destination.
    """
    if isinstance(width, bool) or not isinstance(width, int) or width <= 0:
        raise ValueError("width must be a positive integer")
    if isinstance(height, bool) or not isinstance(height, int) or height <= 0:
        raise ValueError("height must be a positive integer")
    if len(backpointers) != width * height:
        raise ValueError(
            f"backpointer grid has {len(backpointers)} cells; expected {width * height}"
        )

    origin = _cell(start, "start")
    target = _cell(destination, "destination")

    def index(cell: Position) -> int:
        if not (0 <= cell.x < width and 0 <= cell.y < height):
            raise ValueError(f"cell ({cell.x}, {cell.y}) is outside the {width}x{height} map")
        return cell.y * width + cell.x

    origin_index = index(origin)
    current = target
    target_index = index(target)
    if backpointers[origin_index] != 1:
        raise ValueError("start cell does not contain the native origin marker (1)")
    if target_index == origin_index:
        return []

    reverse_waypoints: list[Position] = []
    visited = {target_index}
    predecessor_delta = {
        2: (-1, 0),  # predecessor is x-1
        3: (0, -1),  # predecessor is y-1
        4: (1, 0),   # predecessor is x+1
        5: (0, 1),   # predecessor is y+1
    }

    while current != origin:
        code = backpointers[index(current)]
        if isinstance(code, bool) or not isinstance(code, int):
            raise ValueError(f"backpointer at ({current.x}, {current.y}) is not an integer")
        if code == 0:
            raise ValueError(
                f"destination path is incomplete: no predecessor at ({current.x}, {current.y})"
            )
        if code == 1:
            raise ValueError(
                f"unexpected origin marker at ({current.x}, {current.y}); expected ({origin.x}, {origin.y})"
            )
        delta = predecessor_delta.get(code)
        if delta is None:
            raise ValueError(
                f"invalid native backpointer code {code} at ({current.x}, {current.y})"
            )

        reverse_waypoints.append(current)
        current = Position(current.x + delta[0], current.y + delta[1])
        current_index = index(current)
        if current_index in visited:
            raise ValueError("backpointer grid contains a cycle")
        visited.add(current_index)

    return list(reversed(reverse_waypoints))
