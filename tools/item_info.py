"""Equipment ability increments decoded from Item.incrementForAbility:."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ItemInfo:
    item_id: int
    ability_id: int
    increment: int
    name: str
    description: str


_ROWS = (
    (5, 50, "Fire Ore", "Max HP +50"),
    (5, 150, "Fire Ingot", "Max HP +150"),
    (5, 500, "Fire Jewel", "Max HP +500"),
    (0, 5, "Earth Ore", "Armor +5"),
    (0, 15, "Earth Ingot", "Armor +15"),
    (0, 50, "Earth Jewel", "Armor +50"),
    (1, 10, "Air Ore", "Barrier +10"),
    (1, 30, "Air Ingot", "Barrier +30"),
    (1, 100, "Air Jewel", "Barrier +100"),
    (6, 2, "Water Ore", "Max Energy +2"),
    (6, 6, "Water Ingot", "Max Energy +6"),
    (6, 20, "Water Jewel", "Max Energy +20"),
    (2, 1, "Divine Ore", "Power +1"),
    (2, 5, "Divine Ingot", "Power +5"),
    (2, 10, "Divine Jewel", "Power +10"),
    (3, 1, "Celerity Drive", "Mobility +1"),
    (3, 2, "Lightning Drive", "Mobility +2"),
    (4, 1, "Celestial Feather", "Enables Hovering"),
    (4, 2, "Celestial Wing", "Enable Flying"),
    (5, 1000, "Silvern Amulet", "Max HP +1000"),
    (5, 2000, "Golden Amulet", "Max HP +2000"),
    (0, 100, "Solid Armor", "Armor +100"),
    (0, 300, "Adamantine Armor", "Armor +300"),
    (1, 150, "Elemental Barrier", "Barrier +150"),
    (1, 300, "Divine Barrier", "Barrier +300"),
    (6, 50, "Silvern Emblem", "Max Energy +50"),
    (6, 100, "Golden Emblem", "Max Energy +100"),
    (2, 10, "Knight's Ring", "Power +10"),
    (2, 20, "Lord's Ring", "Power +20"),
)

ITEM_INFOS: tuple[ItemInfo, ...] = tuple(
    ItemInfo(item_id, *row) for item_id, row in enumerate(_ROWS)
)
ITEM_INFO_BY_NAME: dict[str, ItemInfo] = {
    item.name: item for item in ITEM_INFOS
}

# Item ID 29 uses a separate native 32-entry ability-increment vector instead
# of the regular 16-byte item record. Values are signed 32-bit integers.
SPECIAL_ITEM_ABILITY_INCREMENTS: tuple[int, ...] = (
    250, 150, 10, 1, 0, 1000, 50, 0, 4, 10, 14, 20, 24, 27, 32, 38,
    42, 45, 49, 53, 59, 65, 70, 74, 79, 83, 86, 89, 92, 95, 98, 102,
)
SPECIAL_ITEM_ID = 29
SPECIAL_ITEM_NAME = "Divine Blessing"

ITEM_ID_BY_NAME: dict[str, int] = {
    **{item.name: item.item_id for item in ITEM_INFOS},
    SPECIAL_ITEM_NAME: SPECIAL_ITEM_ID,
}


def find_item_info(name: str) -> ItemInfo | None:
    """Find a regular 16-byte ItemInfo row; special item 29 has no such row."""
    return ITEM_INFO_BY_NAME.get(name)


def find_item_id(name: str) -> int | None:
    """Resolve all embedded Item names, including the special Divine Blessing."""
    return ITEM_ID_BY_NAME.get(name)


ITEM_NAME_BY_ID: dict[int, str] = {
    item_id: item_name for item_name, item_id in ITEM_ID_BY_NAME.items()
}


def item_name_for_id(item_id: int) -> str:
    """Return a known native Item name for IDs 0..29."""
    if isinstance(item_id, bool) or not isinstance(item_id, int) or item_id not in ITEM_NAME_BY_ID:
        raise ValueError("item_id must be in the native 0..29 range")
    return ITEM_NAME_BY_ID[item_id]


def is_consumable_item(item_id: int) -> bool:
    """Mirror Item.isConsumable: itemId <= 14."""
    if isinstance(item_id, bool) or not isinstance(item_id, int) or not 0 <= item_id <= 29:
        raise ValueError("item_id must be in the native 0..29 range")
    return item_id <= 14


def is_equipment_item(item_id: int) -> bool:
    """Mirror Item.isEquipment: IDs 15..29 inclusive, including Divine Blessing."""
    if isinstance(item_id, bool) or not isinstance(item_id, int) or not 0 <= item_id <= 29:
        raise ValueError("item_id must be in the native 0..29 range")
    return 15 <= item_id <= 29


def item_increment_for_ability(item_id: int, ability_id: int) -> int:
    """Mirror Item.incrementForAbility: for IDs 0..29."""
    if isinstance(item_id, bool) or not isinstance(item_id, int) or item_id < 0:
        raise ValueError("item_id must be a non-negative integer")
    if isinstance(ability_id, bool) or not isinstance(ability_id, int) or not 0 <= ability_id < 32:
        raise ValueError("ability_id must be in the native 0..31 range")
    if item_id <= 28:
        item = ITEM_INFOS[item_id]
        return item.increment if item.ability_id == ability_id else 0
    if item_id == SPECIAL_ITEM_ID:
        return SPECIAL_ITEM_ABILITY_INCREMENTS[ability_id]
    return 0
