"""Native candidate selection for Map.moveUnitForEventAttackBy:opponent:weapon:."""

from __future__ import annotations

from dataclasses import dataclass

from tools.mobility_map import MobilityMap
from tools.runtime_state import Position


@dataclass(frozen=True)
class EventAttackCellSelection:
    """Result of the native event-attack destination search."""

    destination: Position
    already_in_range: bool
    found_candidate: bool
    remaining_mobility: int
    scanned_candidates: int


def select_event_attack_cell(
    attacker_position: Position,
    opponent_position: Position,
    minimum_range: int,
    maximum_range: int,
    mobility_map: MobilityMap,
    unit_placed: bytes | bytearray | tuple[int, ...] | list[int],
) -> EventAttackCellSelection:
    """Mirror the candidate scan in Map.moveUnitForEventAttackBy:opponent:weapon:.

    This method uses only the selected weapon's own WeaponInfo minimum and
    maximum range. It does not call Unit.attackRangeAfterMove: (the separate
    all-weapons NSUnionRange selector).

    If the attacker is already within the selected weapon's inclusive range,
    native code returns without repositioning. Otherwise it scans Manhattan
    rings around the opponent, from minimum_range through maximum_range.
    Each ring is visited in four edge segments, in this exact order:
      1. top edge:    (cx + offset, cy - radius + offset), left to right
      2. right edge:  (cx + radius - offset, cy + offset), top to bottom
      3. bottom edge: (cx - offset, cy + radius - offset), right to left
      4. left edge:   (cx - radius + offset, cy - offset), bottom to top

    Every segment includes both endpoints, so its corners are visited twice.
    The native comparison replaces the current best only for a strictly
    greater cellMobility value. Thus the first candidate wins ties. Only
    in-bounds, unoccupied cells with positive remaining mobility qualify.

    The native method initializes its output point to the attacker's current
    position. If the scan finds no positive-mobility candidate, it reports
    failure and retains that original point; this result exposes that state
    without pretending a destination was found.
    """
    for label, point in (
        ("attacker_position", attacker_position),
        ("opponent_position", opponent_position),
    ):
        if not isinstance(point, Position):
            raise ValueError(f"{label} must be a Position")
        if (
            isinstance(point.x, bool) or isinstance(point.y, bool)
            or not isinstance(point.x, int) or not isinstance(point.y, int)
        ):
            raise ValueError(f"{label} must contain integer coordinates")

    for label, value in (("minimum_range", minimum_range), ("maximum_range", maximum_range)):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{label} must be an integer")
        if not 0 <= value <= 0x7FFFFFFF:
            raise ValueError(f"{label} must be a non-negative signed 32-bit integer")
    if minimum_range == 0:
        raise ValueError("minimum_range zero is the native area-weapon path, not an ordinary event attack")
    if maximum_range < minimum_range:
        raise ValueError("maximum_range must be greater than or equal to minimum_range")

    if not isinstance(mobility_map, MobilityMap):
        raise ValueError("mobility_map must be a MobilityMap")
    if mobility_map.start != attacker_position:
        raise ValueError("mobility map start must match the attacker's current cell")
    if len(mobility_map.cell_mobility) != mobility_map.width * mobility_map.height:
        raise ValueError("mobility map cell_mobility grid has an invalid size")
    if len(unit_placed) != mobility_map.width * mobility_map.height:
        raise ValueError("unit_placed grid size must match the mobility map")

    distance = abs(attacker_position.x - opponent_position.x) + abs(
        attacker_position.y - opponent_position.y
    )
    if minimum_range <= distance <= maximum_range:
        return EventAttackCellSelection(
            destination=attacker_position,
            already_in_range=True,
            found_candidate=False,
            remaining_mobility=mobility_map.remaining_at(attacker_position),
            scanned_candidates=0,
        )

    width = mobility_map.width
    height = mobility_map.height
    best_position = attacker_position
    best_mobility = 0
    scanned = 0

    def consider(x: int, y: int) -> None:
        nonlocal best_position, best_mobility, scanned
        scanned += 1
        if not (0 <= x < width and 0 <= y < height):
            return
        index = y * width + x
        if unit_placed[index] != 0:
            return
        remaining = mobility_map.cell_mobility[index]
        if isinstance(remaining, bool) or not isinstance(remaining, int):
            raise ValueError(f"cell_mobility at index {index} must be an integer")
        if remaining > best_mobility:
            best_mobility = remaining
            best_position = Position(x, y)

    cx = opponent_position.x
    cy = opponent_position.y
    for radius in range(minimum_range, maximum_range + 1):
        for offset in range(radius + 1):
            consider(cx + offset, cy - radius + offset)
            consider(cx + radius - offset, cy + offset)
            consider(cx - offset, cy + radius - offset)
            consider(cx - radius + offset, cy - offset)

    return EventAttackCellSelection(
        destination=best_position,
        already_in_range=False,
        found_candidate=best_mobility > 0,
        remaining_mobility=best_mobility,
        scanned_candidates=scanned,
    )



@dataclass(frozen=True)
class EventAttackMovementExecution:
    """Headless result after applying the selected Map.moveUnit:toCell: route."""

    selection: EventAttackCellSelection
    waypoints: tuple[Position, ...]
    movement_applied: bool
    failure_reason: str | None = None
