"""Native UnitUpgrade limits and consumable status previews."""
from __future__ import annotations

from tools.item_info import item_increment_for_ability
from tools.runtime_state import RuntimeState, UnitStats
from tools.unit_info import find_unit_info_for_instance_name
from tools.unit_movement_stats import resolve_unit_info

# Native six-int order: maxHP, maxEnergy, armor, barrier, power, mobility.
UNIT_UPGRADE_LIMITS: tuple[tuple[int, int, int, int, int, int], ...] = (
    (2500, 50, 100, 250, 25, 5),
    (3000, 100, 100, 300, 30, 5),
    (1000, 30, 50, 100, 10, 5),
    (3000, 100, 150, 300, 30, 5),
    (3000, 40, 250, 200, 15, 5),
    (2000, 60, 100, 200, 25, 5),
    (2000, 200, 400, 200, 20, 5),
    (2000, 200, 400, 200, 20, 5),
    (3000, 90, 150, 250, 20, 5),
    (2000, 200, 400, 200, 20, 5),
    (2000, 200, 400, 200, 20, 5),
    (2500, 60, 100, 300, 25, 5),
    (2000, 200, 400, 200, 20, 5),
    (2000, 200, 400, 200, 20, 5),
    (2000, 200, 400, 200, 20, 5),
    (2000, 200, 400, 200, 20, 5),
    (4000, 200, 0, 400, 40, 5),
    (2500, 40, 150, 250, 20, 5),
    (2000, 50, 100, 200, 25, 5),
    (2500, 40, 200, 250, 20, 5),
    (3000, 40, 150, 200, 20, 5),
    (3000, 50, 200, 250, 15, 5),
    (2000, 60, 400, 200, 20, 5),
    (2500, 70, 150, 200, 25, 5),
    (2000, 70, 100, 250, 25, 5),
    (2000, 200, 400, 200, 20, 5),
    (2000, 200, 400, 200, 20, 5),
    (2000, 200, 400, 200, 20, 5),
    (2000, 200, 400, 200, 20, 5),
    (2000, 200, 400, 200, 20, 5),
    (2000, 200, 400, 200, 20, 5),
    (2000, 200, 400, 200, 20, 5),
    (2000, 200, 400, 200, 20, 5),
    (2000, 200, 400, 200, 20, 5),
    (2000, 200, 400, 200, 20, 5),
    (2000, 200, 400, 200, 20, 5),
    (2000, 200, 400, 200, 20, 5),
    (2000, 200, 400, 200, 20, 5),
    (2000, 200, 400, 200, 20, 5),
    (2000, 200, 400, 200, 20, 5),
    (2000, 200, 400, 200, 20, 5),
    (2000, 200, 400, 200, 20, 5),
    (2000, 200, 400, 200, 20, 5),
)
# Unit.upgradeLimit uses this fixed row whenever powerUp == 3.
OPTIMUS_UNIT_UPGRADE_LIMIT = (3000, 100, 100, 300, 30, 5)

# (UnitUpgrade field, Item.incrementForAbility: index), native order.
_UPGRADE_FIELDS = (
    ("max_hp", 5), ("max_energy", 6), ("armor", 0),
    ("barrier", 1), ("power", 2), ("mobility", 3),
)


def unit_upgrade_limit(
    state: RuntimeState,
    unit_name: str,
) -> tuple[int, int, int, int, int, int]:
    """Mirror Unit.upgradeLimit, selecting by UnitInfo.unitId."""
    unit = state.units.get(unit_name)
    if unit is None:
        raise ValueError(f"unit {unit_name!r} is not loaded")
    if unit.power_up == 3:
        return OPTIMUS_UNIT_UPGRADE_LIMIT
    key = unit.unit_info_name or unit.name
    if find_unit_info_for_instance_name(key) is None:
        raise ValueError(f"unit {unit_name!r} has no native UnitInfo for Unit.upgradeLimit")
    info = resolve_unit_info(unit)
    if not 0 <= info.unit_id < len(UNIT_UPGRADE_LIMITS):
        raise ValueError(f"unit {unit_name!r} has no native upgrade-limit row for unitId {info.unit_id}")
    return UNIT_UPGRADE_LIMITS[info.unit_id]


def upgrade_status_with_consumable(
    state: RuntimeState,
    unit_name: str,
    item_id: int,
) -> UnitStats:
    """Preview Unit.upgradeStatusWithConsumable:; does not mutate UnitUpgrade."""
    unit = state.units.get(unit_name)
    if unit is None:
        raise ValueError(f"unit {unit_name!r} is not loaded")
    limits = unit_upgrade_limit(state, unit_name)
    values: dict[str, int] = {}
    for (field_name, ability_id), limit in zip(_UPGRADE_FIELDS, limits):
        current = getattr(unit.upgrades, field_name)
        if current is None:
            current = 0
        if isinstance(current, bool) or not isinstance(current, int):
            raise ValueError(f"unit {unit_name!r} upgrade {field_name} must be an integer")
        values[field_name] = min(
            current + item_increment_for_ability(item_id, ability_id),
            limit,
        )
    return UnitStats(**values)
