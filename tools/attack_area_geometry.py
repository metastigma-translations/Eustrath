"""Binary-confirmed geometry for Unit.massAttackAreaWithAimPoint:.

This module models only the native AttackArea cell-membership predicates and
area-ID to class switch. It does not choose aim points, calculate area reach,
enumerate live Units, or apply event damage.
"""
from __future__ import annotations

import math
import struct
from dataclasses import dataclass

from tools.runtime_state import AttackAreaState, Position, RuntimeState


@dataclass(frozen=True)
class NativeAreaShape:
    area_weapon_id: int
    class_name: str


# From the ARMv7 TBB at Unit.massAttackAreaWithAimPoint: (0xe8f1).
# ID 0 is CircularAttackArea but GameStage.aimAreaAttackBy:target: rejects it;
# it belongs to the dedicated Arch Thunder path.
_AREA_SHAPES = {
    0: "CircularAttackArea",
    1: "BlazeSpoutAttackArea",
    2: "LinearAttackArea",
    3: "CircularAttackArea",
    4: "BigBangAttackArea",
    5: "CircularAttackArea",
    6: "CircularAttackArea",
}


def _int32(value: object, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{label} must be a signed 32-bit integer")
    if not -(1 << 31) <= value <= (1 << 31) - 1:
        raise ValueError(f"{label} must fit a signed 32-bit integer")
    return value


def _position(value: object, label: str) -> Position:
    if not isinstance(value, Position):
        raise ValueError(f"{label} must be a Position")
    _int32(value.x, f"{label}.x")
    _int32(value.y, f"{label}.y")
    return value


def _f32(value: float) -> float:
    return struct.unpack("<f", struct.pack("<f", value))[0]


def _roundf(value: float) -> int:
    """C roundf: nearest integer, halfway cases away from zero."""
    return math.floor(value + 0.5) if value >= 0.0 else math.ceil(value - 0.5)


def resolve_mass_attack_area_shape(area_weapon_id: int) -> NativeAreaShape:
    """Resolve the native area class for IDs 0..6; ID 7 / larger returns nil.

    The ID-to-class mapping is taken from Unit.massAttackAreaWithAimPoint:'s
    ARMv7 TBB and its four Objective-C class references at 0x7b2f0..0x7b2fc.
    """
    area_weapon_id = _int32(area_weapon_id, "area_weapon_id")
    class_name = _AREA_SHAPES.get(area_weapon_id)
    if class_name is None:
        raise ValueError(f"native mass attack area is nil for areaWeaponId {area_weapon_id}")
    return NativeAreaShape(area_weapon_id, class_name)


def _distance(first: Position, second: Position) -> int:
    return abs(first.x - second.x) + abs(first.y - second.y)


def _linear_contains(origin: Position, aim: Position, reach: int, cell: Position) -> bool:
    dx = cell.x - origin.x
    dy = cell.y - origin.y
    aim_dx = aim.x - origin.x
    aim_dy = aim.y - origin.y

    distance = abs(dx) + abs(dy)
    if distance == 0 or distance > reach:
        return False

    # Native axis-aligned special cases also enforce the forward half-line.
    if aim_dx == 0:
        return dx == 0 and dy * aim_dy > 0
    if aim_dy == 0:
        return dy == 0 and dx * aim_dx > 0

    # Reject cells behind the aim vector before rasterizing the finite-width
    # one-cell line. The ARM code uses signed products for these two gates.
    if dx * aim_dx < 0 or dy * aim_dy < 0:
        return False

    abs_dx = abs(dx)
    abs_dy = abs(dy)
    if abs_dx >= abs_dy:
        # Thumb VFP sequence: single-precision division, double-precision
        # (major +/- 0.5) multiplication, conversion to float, then roundf.
        ratio = _f32(aim_dy / aim_dx)
        sign = 1 if aim_dx > 0 else -1
        lower = _roundf(_f32((abs_dx - 0.5) * ratio * sign))
        upper = _roundf(_f32((abs_dx + 0.5) * ratio * sign))
        return min(lower, upper) <= dy <= max(lower, upper)

    ratio = _f32(aim_dx / aim_dy)
    sign = 1 if aim_dy > 0 else -1
    lower = _roundf(_f32((abs_dy - 0.5) * ratio * sign))
    upper = _roundf(_f32((abs_dy + 0.5) * ratio * sign))
    return min(lower, upper) <= dx <= max(lower, upper)


def _blaze_spout_contains(origin: Position, aim: Position, reach: int, cell: Position) -> bool:
    dx = cell.x - origin.x
    dy = cell.y - origin.y
    distance = abs(dx) + abs(dy)
    if distance == 0 or distance > reach:
        return False

    # calcBounds stores atan2(aimY-originY, aimX-originX) and derives
    # spread = 25 degrees - abs(fmod(angle + 2pi, pi/2) - pi/4) / 8.
    # Constants below are the exact ARMv7 single-precision literals.
    angle = _f32(math.atan2(aim.y - origin.y, aim.x - origin.x))
    two_pi = _f32(6.2831854820251465)
    half_pi = _f32(1.5707963267948966)
    quarter_pi = _f32(0.7853981852531433)
    base_spread = _f32(0.4363323152065277)
    shifted = _f32(angle + two_pi)
    quadrant = _f32(math.fmod(shifted, half_pi))
    spread = _f32(base_spread - abs(_f32(quadrant - quarter_pi)) * 0.125)

    cell_angle = _f32(math.atan2(dy, dx))
    delta = cell_angle - angle
    while delta > math.pi:
        delta -= 2.0 * math.pi
    while delta < -math.pi:
        delta += 2.0 * math.pi
    return abs(delta) <= spread


def can_attack_cell(
    area_weapon_id: int,
    attack_position: Position,
    aim_point: Position,
    reach: int,
    cell: Position,
) -> bool:
    """Mirror the concrete AttackArea.canAttackCell: predicate for a cell.

    Circular reach is Manhattan distance <= reach. Linear uses the native
    signed-forward test and half-cell raster bounds. BigBang is the union of
    two three-cell-wide cardinal arms, clipped by reach. BlazeSpout uses the
    native direction angle, direction-dependent angular spread and Manhattan
    reach. The bounding rectangles computed by the native classes are only a
    broad-phase filter and are not needed to decide membership once these
    exact predicates are applied.
    """
    shape = resolve_mass_attack_area_shape(area_weapon_id)
    origin = _position(attack_position, "attack_position")
    aim = _position(aim_point, "aim_point")
    target = _position(cell, "cell")
    reach = _int32(reach, "reach")
    if reach < 0:
        raise ValueError("reach must be non-negative")

    if shape.class_name == "CircularAttackArea":
        return _distance(origin, target) <= reach
    if shape.class_name == "LinearAttackArea":
        return _linear_contains(origin, aim, reach, target)
    if shape.class_name == "BigBangAttackArea":
        dx = target.x - origin.x
        dy = target.y - origin.y
        if dx == 0 and dy == 0:
            return False
        return (
            (-1 <= dx <= 1 and -reach <= dy <= reach)
            or (-1 <= dy <= 1 and -reach <= dx <= reach)
        )
    if shape.class_name == "BlazeSpoutAttackArea":
        return _blaze_spout_contains(origin, aim, reach, target)
    raise AssertionError(f"unhandled native area class {shape.class_name}")



@dataclass(frozen=True)
class EventAreaTargetSelection:
    """Target order selected by genericAreaAttackByUnit:isEvent:damage:."""

    attacker_unit_name: str
    opponent_aim_unit_name: str
    area_weapon_id: int
    area_class_name: str
    attack_position: Position
    aim_point: Position
    reach: int
    target_unit_names: tuple[str, ...]


def select_event_area_attack_targets(
    state,
    attacker_unit_name: str,
    opponent_aim_unit_name: str,
    area_weapon_id: int,
    reach: int,
) -> EventAreaTargetSelection:
    """Select direct event-area victims in native GameStage.liveUnits order.

    This is the scenario-target (non-nil opponent) path through
    GameStage.aimAreaAttackBy:target: and genericAreaAttackByUnit:weapon:isEvent:damage:.
    It rejects Arch Thunder ID 0, requires more than three live Units, creates
    the shape at attacker's cellPosition, and directs Linear / BlazeSpout at
    the supplied opponent's cellPosition. It then snapshots liveUnits, skips
    the attacker, and includes every remaining Unit whose cell passes the
    native shape predicate. It does not roll damage, mutate HP, apply kill
    events, or consume weapon resources.
    """
    from tools.runtime_state import RuntimeState

    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    if not isinstance(attacker_unit_name, str) or not attacker_unit_name:
        raise ValueError("attacker_unit_name must be non-empty")
    if not isinstance(opponent_aim_unit_name, str) or not opponent_aim_unit_name:
        raise ValueError("opponent_aim_unit_name must be non-empty")
    area_weapon_id = _int32(area_weapon_id, "area_weapon_id")
    reach = _int32(reach, "reach")
    shape = resolve_mass_attack_area_shape(area_weapon_id)
    if area_weapon_id == 0:
        raise ValueError(
            "aimAreaAttackBy:target: rejects areaWeaponId 0; Arch Thunder is separate"
        )
    if reach < 0:
        raise ValueError("reach must be non-negative")

    live_units = tuple(state.stage.live_units)
    if len(live_units) <= 3:
        raise ValueError("aimAreaAttackBy:target: requires more than three live Units")
    if attacker_unit_name not in live_units:
        raise ValueError("attacker must be present in GameStage.liveUnits")
    if opponent_aim_unit_name not in live_units:
        raise ValueError("opponent aim Unit must be present in GameStage.liveUnits")

    attacker = state.units.get(attacker_unit_name)
    opponent = state.units.get(opponent_aim_unit_name)
    if attacker is None or attacker.cell_position is None:
        raise ValueError("attacker cellPosition is unresolved")
    if opponent is None or opponent.cell_position is None:
        raise ValueError("opponent aim cellPosition is unresolved")
    origin = _position(attacker.cell_position, "attacker.cellPosition")
    aim = _position(opponent.cell_position, "opponent.cellPosition")

    targets: list[str] = []
    # Native generic enumerator snapshots liveUnits and preserves its order.
    # The attacker is explicitly excluded; there is no faction filter here.
    for unit_name in live_units:
        if unit_name == attacker_unit_name:
            continue
        unit = state.units.get(unit_name)
        if unit is None or unit.cell_position is None:
            raise ValueError(f"live Unit {unit_name!r} has unresolved cellPosition")
        cell = _position(unit.cell_position, f"{unit_name}.cellPosition")
        if can_attack_cell(area_weapon_id, origin, aim, reach, cell):
            targets.append(unit_name)

    return EventAreaTargetSelection(
        attacker_unit_name=attacker_unit_name,
        opponent_aim_unit_name=opponent_aim_unit_name,
        area_weapon_id=area_weapon_id,
        area_class_name=shape.class_name,
        attack_position=origin,
        aim_point=aim,
        reach=reach,
        target_unit_names=tuple(targets),
    )


@dataclass(frozen=True)
class NativeAIAreaAimSelection:
    """Result of aimAreaAttackByAI:target:nil's native candidate search."""

    attacker_unit_name: str
    area_weapon_id: int
    area_class_name: str
    attack_position: Position
    aim_point: Position
    reach: int
    gain: int
    selected: bool
    candidate_points_tested: int


def _native_unit_is_ally(state, unit, active_unit) -> bool:
    """Mirror Unit.isAllyUnit: -> Pilot.isAlly:; nil Pilot yields false."""
    first_name = getattr(unit, "pilot_name", None)
    second_name = getattr(active_unit, "pilot_name", None)
    if first_name is None or second_name is None:
        return False
    first = state.pilots.get(first_name)
    second = state.pilots.get(second_name)
    if first is None or second is None:
        raise ValueError("AI area gain requires each non-nil mounted Pilot to be loaded")
    first_faction = getattr(first, "faction", None)
    second_faction = getattr(second, "faction", None)
    if first_faction not in (0, 1) or second_faction not in (0, 1):
        raise ValueError("AI area gain cannot classify an unresolved Pilot faction")
    return first_faction == second_faction


def native_area_attack_gain_score(
    state,
    attacker_unit_name: str,
    area_weapon_id: int,
    attack_position: Position,
    aim_point: Position,
    reach: int,
) -> int:
    """Mirror GameStage.gainOfAreaAttack: (Thumb 0x1d168).

    Walk GameStage.liveUnits in its current order, skip GameStage.activeUnit,
    and count Units whose cellPosition is inside the current AttackArea.
    Unit.isAllyUnit: classifies each included target relative to activeUnit;
    missing Pilot on either side follows native nil-message behavior (false).
    The result is enemy_count - ally_count only when enemy_count > 2;
    otherwise the native method returns zero.
    """
    from tools.runtime_state import RuntimeState

    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    if state.stage.active_unit != attacker_unit_name:
        raise ValueError("gainOfAreaAttack: requires attacker to be GameStage.activeUnit")
    attacker = state.units.get(attacker_unit_name)
    if attacker is None:
        raise ValueError(f"active Unit {attacker_unit_name!r} is not loaded")
    origin = _position(attack_position, "attack_position")
    aim = _position(aim_point, "aim_point")
    reach = _int32(reach, "reach")
    if reach < 0:
        raise ValueError("reach must be non-negative")
    resolve_mass_attack_area_shape(area_weapon_id)

    ally_count = 0
    enemy_count = 0
    for unit_name in tuple(state.stage.live_units):
        if unit_name == attacker_unit_name:
            continue
        unit = state.units.get(unit_name)
        if unit is None or unit.cell_position is None:
            raise ValueError(f"live Unit {unit_name!r} has unresolved cellPosition")
        position = _position(unit.cell_position, f"{unit_name}.cellPosition")
        if not can_attack_cell(area_weapon_id, origin, aim, reach, position):
            continue
        if _native_unit_is_ally(state, unit, attacker):
            ally_count += 1
        else:
            enemy_count += 1

    return enemy_count - ally_count if enemy_count > 2 else 0


def select_ai_area_attack_aim_point(
    state,
    attacker_unit_name: str,
    area_weapon_id: int,
    *,
    field_grid,
) -> NativeAIAreaAimSelection:
    """Mirror the nil-target AI search in GameStage.aimAreaAttackByAI:target:.

    The native method requires more than three live Units and rejects ID0.
    Circular and BigBang shapes do not need a directional scan: they score
    their initial area centered at the attacker's cellPosition. Linear and
    BlazeSpout scan only the perimeter of the map-clamped square extending
    ten cells from the attacker. The native order is, for each x from minX to
    maxX, test (x,minY) then (x,maxY); then for each y from minY to maxY,
    test (minX,y) then (maxX,y). A candidate replaces the current best only
    on a strictly greater gain, preserving the first candidate on ties.
    The area is selected only when the best gain exceeds one.
    """
    from tools.combat_calculation import area_weapon_range
    from tools.runtime_state import RuntimeState

    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    if not isinstance(attacker_unit_name, str) or not attacker_unit_name:
        raise ValueError("attacker_unit_name must be non-empty")
    attacker = state.units.get(attacker_unit_name)
    if attacker is None or attacker.cell_position is None:
        raise ValueError("AI area attacker or its cellPosition is unresolved")
    if state.stage.active_unit != attacker_unit_name:
        raise ValueError("AI area search requires attacker to be GameStage.activeUnit")
    origin = _position(attacker.cell_position, "attacker.cellPosition")
    shape = resolve_mass_attack_area_shape(area_weapon_id)
    live_count = len(state.stage.live_units)
    if live_count <= 3:
        return NativeAIAreaAimSelection(
            attacker_unit_name, area_weapon_id, shape.class_name,
            origin, origin, 0, 0, False, 0,
        )
    if area_weapon_id == 0:
        raise ValueError("AI generic area search rejects Arch Thunder ID0")
    reach = area_weapon_range(state, attacker_unit_name)

    width = getattr(field_grid, "width", None)
    height = getattr(field_grid, "height", None)
    if (
        isinstance(width, bool) or not isinstance(width, int) or width <= 0
        or isinstance(height, bool) or not isinstance(height, int) or height <= 0
    ):
        raise ValueError("AI area search requires a valid native map size")
    if len(getattr(field_grid, "field_types", ())) != width * height:
        raise ValueError("AI area search field grid dimensions and data disagree")

    # Circular / BigBang / whole-area classes are tested by isKindOfClass:
    # in the native method and do not enter the directional perimeter scan.
    if shape.class_name in ("CircularAttackArea", "BigBangAttackArea"):
        gain = native_area_attack_gain_score(
            state, attacker_unit_name, area_weapon_id, origin, origin, reach
        )
        return NativeAIAreaAimSelection(
            attacker_unit_name, area_weapon_id, shape.class_name,
            origin, origin, reach, gain, gain > 1, 1,
        )

    min_x = max(0, origin.x - 10)
    max_x = min(width - 1, origin.x + 10)
    min_y = max(0, origin.y - 10)
    max_y = min(height - 1, origin.y + 10)
    best_gain = 0
    best_point = origin
    tested = 0

    def consider(point: Position) -> None:
        nonlocal best_gain, best_point, tested
        tested += 1
        gain = native_area_attack_gain_score(
            state, attacker_unit_name, area_weapon_id, origin, point, reach
        )
        if gain > best_gain:
            best_gain = gain
            best_point = point

    # Thumb uses two ordered edge passes rather than all cells in the square.
    for x in range(min_x, max_x + 1):
        consider(Position(x, min_y))
        consider(Position(x, max_y))
    for y in range(min_y, max_y + 1):
        consider(Position(min_x, y))
        consider(Position(max_x, y))

    return NativeAIAreaAimSelection(
        attacker_unit_name=attacker_unit_name,
        area_weapon_id=area_weapon_id,
        area_class_name=shape.class_name,
        attack_position=origin,
        aim_point=best_point,
        reach=reach,
        gain=best_gain,
        selected=best_gain > 1,
        candidate_points_tested=tested,
    )


@dataclass(frozen=True)
class NativeAIAreaAttackTarget:
    """One live Unit included by the native non-event generic area enumerator."""

    unit_name: str
    distance_from_attacker: int


@dataclass(frozen=True)
class NativeAIAreaAttackTargetSelection:
    """Ordered victims from genericAreaAttackByUnit:isEvent:NO."""

    attacker_unit_name: str
    area_weapon_id: int
    area_class_name: str
    attack_position: Position
    aim_point: Position
    reach: int
    targets: tuple[NativeAIAreaAttackTarget, ...]


def select_ai_area_attack_targets(
    state,
    aim_selection: NativeAIAreaAimSelection,
) -> NativeAIAreaAttackTargetSelection:
    """Select non-event generic area victims after the nil-target AI aim search.

    Mirror genericAreaAttackByUnit:weapon:isEvent:damage: target enumeration:
    snapshot GameStage.liveUnits, skip active Unit, test each remaining
    cellPosition against the current AttackArea, and preserve the original
    array order. No faction filter is applied. If the AI aim method did not
    select a shape (best gain <= 1 or the liveUnits guard), the target list is
    empty, but the outer area caller still performs its one resource step.
    """
    from tools.runtime_state import RuntimeState

    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    if not isinstance(aim_selection, NativeAIAreaAimSelection):
        raise ValueError("aim_selection must be a NativeAIAreaAimSelection")
    attacker_name = aim_selection.attacker_unit_name
    if state.stage.active_unit != attacker_name:
        raise ValueError("generic AI area target scan requires attacker to be activeUnit")
    attacker = state.units.get(attacker_name)
    if attacker is None:
        raise ValueError(f"active Unit {attacker_name!r} is not loaded")
    origin = _position(aim_selection.attack_position, "attack_position")
    aim = _position(aim_selection.aim_point, "aim_point")
    reach = _int32(aim_selection.reach, "reach")
    shape = resolve_mass_attack_area_shape(aim_selection.area_weapon_id)
    if shape.class_name != aim_selection.area_class_name:
        raise ValueError("AI area aim selection class does not match native areaWeaponId")
    if not aim_selection.selected:
        return NativeAIAreaAttackTargetSelection(
            attacker_name,
            aim_selection.area_weapon_id,
            shape.class_name,
            origin,
            aim,
            reach,
            (),
        )
    live_units = tuple(state.stage.live_units)
    if len(live_units) <= 3:
        raise ValueError("selected AI area attack violates the native liveUnits.count > 3 guard")
    if attacker_name not in live_units:
        raise ValueError("active Unit is missing from GameStage.liveUnits")

    targets: list[NativeAIAreaAttackTarget] = []
    for unit_name in live_units:
        if unit_name == attacker_name:
            continue
        unit = state.units.get(unit_name)
        if unit is None or unit.cell_position is None:
            raise ValueError(f"live Unit {unit_name!r} has unresolved cellPosition")
        position = _position(unit.cell_position, f"{unit_name}.cellPosition")
        if can_attack_cell(
            aim_selection.area_weapon_id,
            origin,
            aim,
            reach,
            position,
        ):
            targets.append(NativeAIAreaAttackTarget(
                unit_name=unit_name,
                distance_from_attacker=_distance(origin, position),
            ))

    return NativeAIAreaAttackTargetSelection(
        attacker_unit_name=attacker_name,
        area_weapon_id=aim_selection.area_weapon_id,
        area_class_name=shape.class_name,
        attack_position=origin,
        aim_point=aim,
        reach=reach,
        targets=tuple(targets),
    )



@dataclass(frozen=True)
class NativePlayerAreaTargetSelection:
    """Ordered live targets covered by the player's selected AttackArea object."""

    attacker_unit_name: str
    weapon_index: int
    area_weapon_id: int
    area_class_name: str
    attack_position: Position
    aim_point: Position
    reach: int
    target_unit_names: tuple[str, ...]


def select_player_area_attack_targets(
    state: RuntimeState,
    attack_area: AttackAreaState,
) -> NativePlayerAreaTargetSelection:
    """Mirror genericAreaAttackByUnit's liveUnits scan using the player's AttackArea.

    Unlike aimAreaAttackByAI:target:nil, this consumes the already-selected
    MapEffectView.massAttackArea.attackArea value. There is no gain scoring,
    candidate scan, enemy-count threshold or liveUnits.count > 3 guard.
    """
    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    if not isinstance(attack_area, AttackAreaState):
        raise ValueError("player generic area attack requires a selected AttackAreaState")
    if not isinstance(attack_area.attacker_unit_name, str) or not attack_area.attacker_unit_name:
        raise ValueError("selected AttackArea attacker must be a non-empty Unit name")
    attacker_name = attack_area.attacker_unit_name
    if state.stage.active_unit != attacker_name:
        raise ValueError("selected AttackArea attacker is not GameStage.activeUnit")
    attacker = state.units.get(attacker_name)
    if attacker is None or attacker.cell_position is None:
        raise ValueError("selected AttackArea attacker or cellPosition is unresolved")
    origin = _position(attack_area.attack_position, "selected AttackArea attack_position")
    aim = _position(attack_area.aim_point, "selected AttackArea aim_point")
    reach = _int32(attack_area.reach, "selected AttackArea reach")
    if reach < 0:
        raise ValueError("selected AttackArea reach must be non-negative")
    weapon_index = _int32(attack_area.weapon_index, "selected AttackArea weapon_index")
    area_id = _int32(attack_area.area_weapon_id, "selected AttackArea area_weapon_id")
    shape = resolve_mass_attack_area_shape(area_id)
    if area_id == 0:
        raise ValueError("Arch Thunder uses the separate focus-cell path, not MassAttackArea")
    if not 1 <= area_id <= 6:
        raise ValueError(f"player selected generic area attack does not support areaWeaponId {area_id}")
    if shape.class_name != attack_area.area_class_name:
        raise ValueError("selected AttackArea class does not match native areaWeaponId")
    if origin != attacker.cell_position:
        raise ValueError("selected AttackArea origin is stale for the active Unit")

    live_units = tuple(state.stage.live_units)
    if attacker_name not in live_units:
        raise ValueError("active Unit is missing from GameStage.liveUnits")
    targets: list[str] = []
    for unit_name in live_units:
        if unit_name == attacker_name:
            continue
        unit = state.units.get(unit_name)
        if unit is None or unit.cell_position is None:
            raise ValueError(f"live Unit {unit_name!r} has unresolved cellPosition")
        cell = _position(unit.cell_position, f"{unit_name}.cellPosition")
        if can_attack_cell(area_id, origin, aim, reach, cell):
            targets.append(unit_name)

    return NativePlayerAreaTargetSelection(
        attacker_unit_name=attacker_name,
        weapon_index=weapon_index,
        area_weapon_id=area_id,
        area_class_name=shape.class_name,
        attack_position=origin,
        aim_point=aim,
        reach=reach,
        target_unit_names=tuple(targets),
    )
