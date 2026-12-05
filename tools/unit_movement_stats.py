"""Derived Unit.mobility and Unit.movementType getters from ARMv7 code."""
from __future__ import annotations

from tools.runtime_state import RuntimeState, UnitState
from tools.unit_info import UnitInfo, find_unit_info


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
    info = find_unit_info(key)
    if info is None:
        raise ValueError(
            f"unit {unit.name!r} has no exact native UnitInfo match; "
            "set unit_info_name only when its definition is known"
        )

    unit.unit_info_name = info.name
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

    # Unit.initWithIndex: zeroes the six-int UnitUpgrade struct before loading
    # other fields. Preserve an explicitly supplied upgrade, otherwise seed 0.
    if unit.upgrades.mobility is None:
        unit.upgrades.mobility = 0
    return info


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

        if unit.equipped_item is None:
            equipment_increment = 0
        elif unit.equipped_item_mobility_increment is None:
            raise ValueError(
                f"unit {unit.name!r} has equipped item {unit.equipped_item!r}, "
                "but Item.incrementForAbility:3 is not decoded"
            )
        else:
            equipment_increment = unit.equipped_item_mobility_increment

        pilot_increment = 0
        if unit.pilot_name is not None:
            pilot_increment = active_pp_level(state, unit.pilot_name, 10)

        return base + upgrade + equipment_increment + pilot_increment
    finally:
        visiting.remove(unit.name)


def calculate_mobility(state: RuntimeState, unit_name: str) -> int:
    """Mirror Unit.mobility, including boss delegation and additive bonuses."""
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
    if unit.pilot_name is None:
        return base_type

    pilot_increment = active_pp_level(state, unit.pilot_name, 4)
    return 2 if pilot_increment > base_type else base_type


def calculate_unit_movement_stats(state: RuntimeState, unit_name: str) -> tuple[int, int]:
    """Return (mobility, movementType) using the native Unit getters."""
    return (
        calculate_mobility(state, unit_name),
        calculate_movement_type(state, unit_name),
    )
