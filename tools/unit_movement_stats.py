"""Derived Unit.mobility and Unit.movementType getters from ARMv7 code."""
from __future__ import annotations

from tools.item_info import find_item_id, item_increment_for_ability
from tools.pilot_info import find_pilot_info, resolve_pilot_info
from tools.runtime_state import RuntimeState, UnitState
from tools.unit_info import UnitInfo, find_unit_info_for_instance_name
from tools.weapon_info import native_weapon_table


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


def resolve_unit_info(
    unit: UnitState,
    *,
    refresh_base_stats: bool = False,
) -> UnitInfo:
    """Attach a native UnitInfo record and initialize its base/upgrade state.

    ``refresh_base_stats`` is used when a native upgrade advances the UnitInfo
    pointer to the next 0x30-byte record. It refreshes model-derived base values
    while preserving the six UnitUpgrade fields.
    """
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
    # Unit.initWithIndex: (IMP 0x1013d) explicitly stores zero in minHP at
    # ivar offset 0x30; a later scenario #attr minhp may overwrite it. The
    # other per-scenario AI ivars are untouched by Unit.initWithName: and
    # therefore retain Objective-C alloc's zero-initialized scalar values.
    for field_name in (
        "min_hp", "attack_type", "attack_preference", "move_pattern", "repair_module",
    ):
        if getattr(unit, field_name) is None:
            setattr(unit, field_name, 0)
    # Unit.initWeaponInfo: slices the global 0x40-byte WeaponInfo array by
    # UnitInfo.unitId, initializes numWeapons, then copies each +0x24 word
    # into the parallel ammo array. Preserve already-mutated ammo on repeat
    # resolution; rebuild only when the resolved native unitId changes.
    table_id = info.unit_id
    table_tag = "tianerx_optimus" if table_id == 1 else f"native_unit_id_{table_id}"
    existing_tag = unit.weapon_info_set
    if existing_tag != table_tag:
        unit.weapon_info_set = table_tag
        weapon_table = native_weapon_table(table_id)
        unit.num_weapons = len(weapon_table)
        unit.ammo = tuple(weapon.ammo_capacity for weapon in weapon_table)
    else:
        weapon_table = native_weapon_table(table_id)
        if unit.num_weapons is None:
            unit.num_weapons = len(weapon_table)
        if unit.ammo is None:
            unit.ammo = tuple(weapon.ammo_capacity for weapon in weapon_table)

    if refresh_base_stats or unit.base_stats.max_hp is None:
        unit.base_stats.max_hp = info.max_hp
    if refresh_base_stats or unit.base_stats.max_energy is None:
        unit.base_stats.max_energy = info.max_energy
    if refresh_base_stats or unit.base_stats.armor is None:
        unit.base_stats.armor = info.armor
    if refresh_base_stats or unit.base_stats.barrier is None:
        unit.base_stats.barrier = info.barrier
    if refresh_base_stats or unit.base_stats.power is None:
        unit.base_stats.power = info.power
    if refresh_base_stats or unit.base_stats.mobility is None:
        unit.base_stats.mobility = info.mobility
    if refresh_base_stats or unit.base_movement_type is None:
        unit.base_movement_type = info.movement_type
    if unit.power_up is None:
        unit.power_up = 0

    # Unit.initWithIndex: zeroes the complete six-int UnitUpgrade struct
    # before loading other fields. Preserve explicit values supplied by a
    # recovered save/fixture; initialize every still-unknown slot to native 0.
    for field_name in ("max_hp", "max_energy", "armor", "barrier", "power", "mobility"):
        if getattr(unit.upgrades, field_name) is None:
            setattr(unit.upgrades, field_name, 0)
    return info


def _equipped_item_id(unit: UnitState) -> int | None:
    item_id = unit.equipped_item_id
    name_id = find_item_id(unit.equipped_item) if unit.equipped_item is not None else None
    if item_id is not None:
        if isinstance(item_id, bool) or not isinstance(item_id, int) or not 0 <= item_id <= 29:
            raise ValueError(f"unit {unit.name!r} equipped_item_id must be in the native 0..29 range")
        if unit.equipped_item is not None and name_id != item_id:
            raise ValueError(
                f"unit {unit.name!r} equipped item name/id disagree: "
                f"{unit.equipped_item!r} vs {item_id}"
            )
        return item_id
    if unit.equipped_item is None:
        return None
    if name_id is None:
        raise ValueError(
            f"unit {unit.name!r} equipped item {unit.equipped_item!r} "
            "does not match the decoded native item table"
        )
    # Do not cache a name-derived ID: an equipment swap may change the name.
    return name_id


def _equipment_increment(unit: UnitState, ability_id: int) -> int:
    item_id = _equipped_item_id(unit)
    if item_id is None:
        return 0
    return item_increment_for_ability(item_id, ability_id)


def _unit_for_stat(
    state: RuntimeState,
    unit_name: str,
    stat_name: str,
) -> tuple[UnitState, UnitInfo | None, int, int]:
    """Resolve the base stat and UnitUpgrade slot used by a native getter."""
    unit = state.units.get(unit_name)
    if unit is None:
        raise ValueError(f"unit {unit_name!r} is not loaded")
    info = find_unit_info_for_instance_name(unit.unit_info_name or unit.name)
    if info is not None:
        info = resolve_unit_info(unit)
    else:
        for field_name in ("max_hp", "max_energy", "armor", "barrier", "power", "mobility"):
            if getattr(unit.upgrades, field_name) is None:
                setattr(unit.upgrades, field_name, 0)
    base = getattr(unit.base_stats, stat_name)
    upgrade = getattr(unit.upgrades, stat_name)
    if base is None:
        raise ValueError(
            f"unit {unit_name!r} has no resolved base {stat_name}; "
            "native UnitInfo or an explicit fixture value is required"
        )
    return unit, info, base, 0 if upgrade is None else upgrade


def _pilot_level_for_unit(state: RuntimeState, unit: UnitState) -> int:
    """Return Pilot.level; Objective-C nil messaging contributes zero."""
    if unit.pilot_name is None:
        return 0
    pilot = state.pilots.get(unit.pilot_name)
    if pilot is None:
        raise ValueError(f"unit {unit.name!r} references unloaded pilot {unit.pilot_name!r}")
    if pilot.level is None and find_pilot_info(pilot.template_name or pilot.name) is not None:
        resolve_pilot_info(pilot)
    if pilot.level is None:
        return 0
    if isinstance(pilot.level, bool) or not isinstance(pilot.level, int):
        raise ValueError(f"pilot {pilot.name!r} level must be an integer")
    return pilot.level


def is_mechanical_unit(state: RuntimeState, unit_name: str) -> bool:
    """Mirror Unit.isMechanicalUnit: UnitInfo.unitId == 15 or > 28."""
    unit = state.units.get(unit_name)
    if unit is None:
        raise ValueError(f"unit {unit_name!r} is not loaded")
    info = find_unit_info_for_instance_name(unit.unit_info_name or unit.name)
    if info is None:
        return False
    info = resolve_unit_info(unit)
    return info.unit_id == 15 or info.unit_id > 28


def calculate_max_hp(state: RuntimeState, unit_name: str) -> int:
    """Mirror Unit.maxHP, including native pilot-level and equipment bonuses."""
    unit, info, base, upgrade = _unit_for_stat(state, unit_name, "max_hp")
    level = _pilot_level_for_unit(state, unit)
    mechanical = info is not None and (info.unit_id == 15 or info.unit_id > 28)
    return base + upgrade + level * (30 if mechanical else 10) + _equipment_increment(unit, 5)


def calculate_max_energy(state: RuntimeState, unit_name: str) -> int:
    """Mirror Unit.maxEnergy: base + upgrade + pilot level + item ability 6."""
    unit, _info, base, upgrade = _unit_for_stat(state, unit_name, "max_energy")
    return base + upgrade + _pilot_level_for_unit(state, unit) + _equipment_increment(unit, 6)


def calculate_armor(state: RuntimeState, unit_name: str) -> int:
    """Mirror Unit.armor, including the mechanical-only pilot-level bonus."""
    unit, info, base, upgrade = _unit_for_stat(state, unit_name, "armor")
    level = _pilot_level_for_unit(state, unit)
    mechanical = info is not None and (info.unit_id == 15 or info.unit_id > 28)
    return base + upgrade + _equipment_increment(unit, 0) + (level * 10 if mechanical else 0)


def calculate_barrier(state: RuntimeState, unit_name: str) -> int:
    """Mirror Unit.barrier, including the non-mechanical pilot-level bonus."""
    unit, info, base, upgrade = _unit_for_stat(state, unit_name, "barrier")
    level = _pilot_level_for_unit(state, unit)
    mechanical = info is not None and (info.unit_id == 15 or info.unit_id > 28)
    return base + upgrade + _equipment_increment(unit, 1) + (level * 5 if not mechanical else 0)


def calculate_power(state: RuntimeState, unit_name: str) -> int:
    """Mirror Unit.power, including non-mechanical ceil(pilot.level / 4)."""
    unit, info, base, upgrade = _unit_for_stat(state, unit_name, "power")
    level = _pilot_level_for_unit(state, unit)
    mechanical = info is not None and (info.unit_id == 15 or info.unit_id > 28)
    pilot_bonus = 0 if mechanical else (level + 3) // 4
    return base + upgrade + _equipment_increment(unit, 2) + pilot_bonus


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
