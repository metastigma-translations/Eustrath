"""Native Unit item application, equipment swapping, and item-bag consumption."""
from __future__ import annotations

try:
    from tools.item_info import (
        find_item_id,
        is_consumable_item,
        is_equipment_item,
        item_increment_for_ability,
        item_name_for_id,
    )
    from tools.runtime_state import RuntimeState, UnitState, UnitStats
    from tools.unit_movement_stats import calculate_max_energy, calculate_max_hp
    from tools.unit_upgrade_limits import unit_upgrade_limit, upgrade_status_with_consumable
except ModuleNotFoundError:  # pragma: no cover - direct script execution
    from item_info import (
        find_item_id,
        is_consumable_item,
        is_equipment_item,
        item_increment_for_ability,
        item_name_for_id,
    )
    from runtime_state import RuntimeState, UnitState, UnitStats
    from unit_movement_stats import calculate_max_energy, calculate_max_hp
    from unit_upgrade_limits import unit_upgrade_limit, upgrade_status_with_consumable


_UPGRADE_FIELDS = (
    ("max_hp", 5),
    ("max_energy", 6),
    ("armor", 0),
    ("barrier", 1),
    ("power", 2),
    ("mobility", 3),
)


def _unit(state: RuntimeState, unit_name: str) -> UnitState:
    unit = state.units.get(unit_name)
    if unit is None:
        raise ValueError(f"unit {unit_name!r} is not loaded")
    return unit


def _current_upgrade_values(unit: UnitState) -> dict[str, int]:
    result: dict[str, int] = {}
    for field_name, _ability_id in _UPGRADE_FIELDS:
        value = getattr(unit.upgrades, field_name)
        if value is None:
            value = 0
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(
                f"unit {unit.name!r} upgrade {field_name} must be an integer"
            )
        result[field_name] = value
    return result


def _equipped_id(unit: UnitState) -> int | None:
    if unit.equipped_item_id is not None:
        value = unit.equipped_item_id
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 29:
            raise ValueError(f"unit {unit.name!r} equipped item ID must be in 0..29")
        if unit.equipped_item is not None and find_item_id(unit.equipped_item) != value:
            raise ValueError(
                f"unit {unit.name!r} equipped item name/id disagree: "
                f"{unit.equipped_item!r} vs {value}"
            )
        return value
    if unit.equipped_item is None:
        return None
    value = find_item_id(unit.equipped_item)
    if value is None:
        raise ValueError(
            f"unit {unit.name!r} equipped item {unit.equipped_item!r} "
            "does not match the native item-name table"
        )
    return value


def unit_status_with_item(
    state: RuntimeState,
    unit_name: str,
    item_id: int | None,
) -> UnitStats:
    """Mirror Unit.unitStatusWithItem: for an item preview.

    Consumable IDs use the native status-limit vector. Equipment previews
    subtract the current equipped item's six increments and add the candidate
    equipment's six increments. A nil item returns current UnitUpgrade values.
    """
    unit = _unit(state, unit_name)
    current = _current_upgrade_values(unit)

    if item_id is None:
        return UnitStats(**current)

    item_name = item_name_for_id(item_id)
    if is_consumable_item(item_id):
        limits = unit_upgrade_limit(state, unit_name)
        return UnitStats(**{
            field_name: limit
            for (field_name, _ability_id), limit in zip(_UPGRADE_FIELDS, limits)
        })

    if not is_equipment_item(item_id):
        raise ValueError(f"item {item_name!r} has no native Unit.unitStatusWithItem: path")

    old_item_id = _equipped_id(unit)
    result: dict[str, int] = {}
    for field_name, ability_id in _UPGRADE_FIELDS:
        old_increment = (
            item_increment_for_ability(old_item_id, ability_id)
            if old_item_id is not None else 0
        )
        new_increment = item_increment_for_ability(item_id, ability_id)
        result[field_name] = current[field_name] - old_increment + new_increment
    return UnitStats(**result)


def is_useful_item(state: RuntimeState, unit_name: str, item_id: int) -> bool:
    """Mirror Unit.isUsefulItem:: consumables pass; gear must improve one stat."""
    unit = _unit(state, unit_name)
    if is_consumable_item(item_id):
        return True
    preview = unit_status_with_item(state, unit_name, item_id)
    current = _current_upgrade_values(unit)
    return any(
        getattr(preview, field_name) > current[field_name]
        for field_name, _ability_id in _UPGRADE_FIELDS
    )


def equip_item(state: RuntimeState, unit_name: str, item_id: int) -> UnitStats:
    """Mirror Unit.equipItem: without implicitly consuming the bag entry.

    Consumables commit the capped UnitUpgrade preview and add their native HP/EN
    increments to current values. Equipment swaps the equipped-item pointer and
    refills current HP/EN from the getters after the swap. GameStage.consumeItem:
    is deliberately separate, as in the original call flow.
    """
    unit = _unit(state, unit_name)
    item_name = item_name_for_id(item_id)

    if is_consumable_item(item_id):
        if unit.current_hp is None or unit.current_energy is None:
            raise ValueError(
                f"unit {unit_name!r} current HP/EN must be initialized before using a consumable"
            )
        preview = upgrade_status_with_consumable(state, unit_name, item_id)
        next_hp = unit.current_hp + item_increment_for_ability(item_id, 5)
        next_energy = unit.current_energy + item_increment_for_ability(item_id, 6)
        for field_name, _ability_id in _UPGRADE_FIELDS:
            setattr(unit.upgrades, field_name, getattr(preview, field_name))
        unit.current_hp = next_hp
        unit.current_energy = next_energy
        state.scene_events.append({
            "type": "unit_consumable_applied",
            "unit": unit_name,
            "item": item_name,
            "item_id": item_id,
            "current_hp": unit.current_hp,
            "current_energy": unit.current_energy,
        })
        return preview

    if not is_equipment_item(item_id):
        raise ValueError(f"item {item_name!r} has no native Unit.equipItem: path")

    old_name = unit.equipped_item
    old_id = unit.equipped_item_id
    unit.equipped_item = item_name
    unit.equipped_item_id = item_id
    try:
        # Native equipItem: writes the equipment pointer first, then refills
        # through maxHP/maxEnergy using the new equipment contribution.
        next_hp = calculate_max_hp(state, unit_name)
        next_energy = calculate_max_energy(state, unit_name)
    except (ValueError, KeyError):
        unit.equipped_item = old_name
        unit.equipped_item_id = old_id
        raise

    unit.current_hp = next_hp
    unit.current_energy = next_energy
    result = UnitStats(**_current_upgrade_values(unit))
    state.scene_events.append({
        "type": "unit_equipment_changed",
        "unit": unit_name,
        "from_item": old_name,
        "to_item": item_name,
        "from_item_id": old_id,
        "to_item_id": item_id,
        "current_hp": unit.current_hp,
        "current_energy": unit.current_energy,
    })
    return result


def unequip_item(state: RuntimeState, unit_name: str) -> UnitStats:
    """Mirror Unit.equipItem:nil: clear gear ownership and refill HP/EN.

    The native nil-item branch clears the old Item.unit link, writes a nil
    equippedItem pointer, and refills current HP/EN from the getters. The
    Item object itself is not separately represented in RuntimeState.
    """
    unit = _unit(state, unit_name)
    old_name = unit.equipped_item
    old_id = unit.equipped_item_id

    # Calculate with the gear pointer cleared, but restore it if a definition
    # needed by the native getters is unavailable in this headless fixture.
    unit.equipped_item = None
    unit.equipped_item_id = None
    try:
        next_hp = calculate_max_hp(state, unit_name)
        next_energy = calculate_max_energy(state, unit_name)
    except (ValueError, KeyError):
        unit.equipped_item = old_name
        unit.equipped_item_id = old_id
        raise

    unit.current_hp = next_hp
    unit.current_energy = next_energy
    state.scene_events.append({
        "type": "unit_equipment_removed",
        "unit": unit_name,
        "from_item": old_name,
        "from_item_id": old_id,
        "current_hp": unit.current_hp,
        "current_energy": unit.current_energy,
    })
    return UnitStats(**_current_upgrade_values(unit))


def restore_equipped_item(
    state: RuntimeState,
    unit_name: str,
    item_id: int | None,
) -> None:
    """Mirror Unit.restoreItem:: restore the equipped link without HP/EN refill."""
    unit = _unit(state, unit_name)
    if item_id is None:
        unit.equipped_item = None
        unit.equipped_item_id = None
        return
    if not is_equipment_item(item_id):
        raise ValueError(f"item {item_name_for_id(item_id)!r} is not native equipment")
    unit.equipped_item = item_name_for_id(item_id)
    unit.equipped_item_id = item_id


def consume_item(state: RuntimeState, item_id: int) -> bool:
    """Mirror GameStage.consumeItem:: remove one count only for IDs 0..14."""
    if not is_consumable_item(item_id):
        return False
    item_name = item_name_for_id(item_id)
    try:
        state.stage.item_bag.remove(item_name)
    except ValueError:
        return False
    state.scene_events.append({
        "type": "item_consumed",
        "item": item_name,
        "item_id": item_id,
    })
    return True
