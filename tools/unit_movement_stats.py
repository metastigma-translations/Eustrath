"""Derived Unit.mobility and Unit.movementType getters from ARMv7 code."""
from __future__ import annotations

from tools.item_info import find_item_info, item_increment_for_ability
from tools.runtime_state import RuntimeState, UnitState
from tools.unit_info import UnitInfo, find_unit_info_for_instance_name


def active_pp_level(state: RuntimeState, pilot_name: str, index: int) -> int:
    """Mirror Pilot.activePPLevel: (ppLevel[index] * ppFlag[index])."""
    if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < 15:
        raise ValueError("PP ability index must be in the native 0..14 range")
    pilot = state.pilots.get(pilot_name)
    if pilot is None:
        raise ValueError(f"pilot {pilot_name!r} is not loaded")
    if pilot.all_pp_used is True:
        return 0
    if pilot.pp_levels is None or pilot.pp_flags is None:
        raise ValueError(
            f"pilot {pilot_name!r} has no decoded PP level/flag arrays; "
            f"cannot resolve activePPLevel:{index}"
        )
    if len(pilot.pp_levels) != 15 or len(pilot.pp_flags) != 15:
        raise ValueError(f"pilot {pilot_name!r} PP arrays must each contain 15 values")
    level = pilot.pp_levels[index]
    flag = pilot.pp_flags[index]
    if isinstance(level, bool) or not isinstance(level, int) or not -128 <= level <= 127:
        raise ValueError(f"pilot {pilot_name!r} PP level {index} is not a signed byte")
    if isinstance(flag, bool) or not isinstance(flag, int) or not 0 <= flag <= 255:
        raise ValueError(f"pilot {pilot_name!r} PP flag {index} is not an unsigned byte")
    return level * flag


def resolve_unit_info(unit: UnitState) -> UnitInfo:
    """Attach an exact static UnitInfo definition and seed verified base fields."""
    key = unit.unit_info_name or unit.name
    info = find_unit_info_for_instance_name(key)
    if info is None:
        raise ValueError(
            f"unit {unit.name!r} has no exact native UnitInfo match; "
            "set unit_info_name only when its definition is known"
        )

    unit.is_placeholder = False
    unit.unit_info_name = info.model_name
    unit.model_name = info.model_name
    unit.unit_info_index = info.index
    if unit.base_stats.max_hp is None:
        unit.base_stats.max_hp = info.max_hp
    if unit.base_stats.max_energy is None:
        unit.base_stats.max_energy = info.max_energy
    if unit.base_stats.armor is None:
        unit.base_stats.armor = info.armor
    if unit.base_stats.barrier is None:
        unit.base_stats.barrier = info.barrier
    if unit.base_stats.power is None:
        unit.base_stats.power = info.power
    if unit.base_stats.mobility is None:
        unit.base_stats.mobility = info.mobility
    if unit.base_movement_type is None:
        unit.base_movement_type = info.movement_type

    # Unit.initWithIndex: zeroes the complete six-int UnitUpgrade struct
    # before loading other fields. Preserve explicit values supplied by a
    # recovered save/fixture; initialize every still-unknown slot to native 0.
    for field_name in ("max_hp", "max_energy", "armor", "barrier", "power", "mobility"):
        if getattr(unit.upgrades, field_name) is None:
            setattr(unit.upgrades, field_name, 0)
    return info


def _equipped_item_id(unit: UnitState) -> int | None:
    item_id = unit.equipped_item_id
    info = find_item_info(unit.equipped_item) if unit.equipped_item is not None else None
    if item_id is not None:
        if isinstance(item_id, bool) or not isinstance(item_id, int) or item_id < 0:
            raise ValueError(f"unit {unit.name!r} equipped_item_id must be a non-negative integer")
        if info is not None and info.item_id != item_id:
            raise ValueError(
                f"unit {unit.name!r} equipped item name/id disagree: "
                f"{unit.equipped_item!r} vs {item_id}"
            )
        if unit.equipped_item is not None and info is None and item_id != 29:
            raise ValueError(
                f"unit {unit.name!r} equipped item {unit.equipped_item!r} "
                "does not match the decoded native item table"
            )
        return item_id
    if unit.equipped_item is None:
        return None
    if info is None:
        raise ValueError(
            f"unit {unit.name!r} equipped item {unit.equipped_item!r} "
            "does not match the decoded native item table"
        )
    # Do not cache a name-derived ID in UnitState: if the equipped item name
    # changes later, a cached inferred ID would become stale. Explicit IDs are
    # still cross-checked against the name above.
    return info.item_id


def _equipment_increment(unit: UnitState, ability_id: int) -> int:
    item_id = _equipped_item_id(unit)
    if item_id is None:
        return 0
    return item_increment_for_ability(item_id, ability_id)


def _calculate_mobility(
    state: RuntimeState,
    unit: UnitState,
    visiting: set[str],
) -> int:
    if unit.name in visiting:
        raise ValueError(f"bossUnit mobility cycle detected at {unit.name!r}")
    visiting.add(unit.name)
    try:
        if unit.boss_unit_name:
            boss = state.units.get(unit.boss_unit_name)
            if boss is None:
                raise ValueError(
                    f"unit {unit.name!r} references unloaded bossUnit {unit.boss_unit_name!r}"
                )
            return _calculate_mobility(state, boss, visiting)

        resolve_unit_info(unit)
        base = unit.base_stats.mobility
        upgrade = unit.upgrades.mobility
        if base is None or upgrade is None:
            raise ValueError(f"unit {unit.name!r} mobility inputs are incomplete")

        if unit.equipped_item is None and unit.equipped_item_id is None:
            equipment_increment = 0
        else:
            try:
                equipment_increment = _equipment_increment(unit, 3)
            except ValueError:
                if unit.equipped_item_mobility_increment is None:
                    raise
                equipment_increment = unit.equipped_item_mobility_increment

        pilot_increment = 0
        if unit.pilot_name is not None:
            pilot_increment = active_pp_level(state, unit.pilot_name, 10)

        return base + upgrade + equipment_increment + pilot_increment
    finally:
        visiting.remove(unit.name)


def calculate_mobility(state: RuntimeState, unit_name: str) -> int:
    """Mirror Unit.mobility: boss delegation, upgrade, item ability 3, pilot PP 10."""
    unit = state.units.get(unit_name)
    if unit is None:
        raise ValueError(f"unit {unit_name!r} is not loaded")
    return _calculate_mobility(state, unit, set())


def calculate_movement_type(state: RuntimeState, unit_name: str) -> int:
    """Mirror Unit.movementType / movementTypeWithEquipment:."""
    unit = state.units.get(unit_name)
    if unit is None:
        raise ValueError(f"unit {unit_name!r} is not loaded")

    if unit.movement_type_as_boss is not None and unit.movement_type_as_boss != -1:
        movement_type = unit.movement_type_as_boss
        if isinstance(movement_type, bool) or not isinstance(movement_type, int) or movement_type not in (0, 1, 2):
            raise ValueError(f"unit {unit_name!r} movementTypeAsBoss must be -1, 0, 1, or 2")
        return movement_type

    info = resolve_unit_info(unit)
    base_type = info.movement_type
    equipment_increment = _equipment_increment(unit, 4)
    return equipment_increment if equipment_increment > base_type else base_type


def calculate_unit_movement_stats(state: RuntimeState, unit_name: str) -> tuple[int, int]:
    """Return (mobility, movementType) using the native Unit getters."""
    return (
        calculate_mobility(state, unit_name),
        calculate_movement_type(state, unit_name),
    )
