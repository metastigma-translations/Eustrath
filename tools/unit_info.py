"""Static UnitInfo records extracted from the original ARMv7 executable.

Each 0x30-byte record is: modelName NSString*, unique elemental-type
NSString*, elementalType int, six UnitStats ints, movementType int, one
currently uninterpreted auxiliary int, and unitId int.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class UnitInfo:
    index: int
    model_name: str
    elemental_type_string: str | None
    elemental_type: int
    max_hp: int
    max_energy: int
    armor: int
    barrier: int
    power: int
    mobility: int
    movement_type: int
    auxiliary_0: int
    unit_id: int

    @property
    def unit_exp(self) -> int:
        """Native Unit.unitExp value stored at UnitInfo record offset +0x28."""
        return self.auxiliary_0


_ROWS = (
    ("Tianerx", "Thunder", 1, 2100, 150, 0, 150, 15, 7, 1, 250, 0),
    ("Super Tianerx", "Thunder", 1, 3200, 200, 50, 250, 25, 8, 2, 300, 1),
    ("Huben Draknir", "Dragon", 3, 2300, 140, 50, 150, 10, 6, 0, 265, 2),
    ("Super Huben Draknir", "Dragon", 3, 3800, 210, 100, 300, 25, 7, 1, 320, 3),
    ("Yughelle", "Earth", 2, 3100, 120, 250, 200, 10, 6, 0, 243, 4),
    ("Rhimstol", "Air", 1, 2400, 150, 0, 200, 15, 8, 2, 232, 5),
    ("Ignar Trakhis", "Heaven", 4, 5000, 190, 150, 500, 20, 7, 1, 284, 6),
    ("Ignar Trakhis Optimus", "Heaven", 4, 12000, 220, 300, 900, 40, 9, 2, 331, 7),
    ("Fraghion", "Flame", 3, 3000, 210, 100, 250, 25, 7, 2, 283, 8),
    ("Inishiard", "Ice", 0, 2800, 150, 100, 300, 20, 7, 1, 263, 9),
    ("Razhikale", "Iron", 2, 3900, 140, 250, 250, 15, 7, 0, 279, 10),
    ("Phalarinx", "Storm", 1, 2600, 190, 0, 200, 25, 9, 2, 274, 11),
    ("Legnus", "Doom", 4, 3500, 300, 100, 500, 15, 8, 2, 325, 12),
    ("Legnus Optimus", "Doom", 4, 30000, 350, 300, 1000, 50, 10, 2, 350, 13),
    ("Celtakroth", "Devil", 4, 20000, 230, 1000, 1000, 40, 8, 1, 337, 14),
    ("Hekanticlus", "Mechanical", 4, 30000, 240, 2500, 0, 45, 7, 1, 335, 15),
    ("Amorsyth", "Beauty", 4, 1200, 100, 0, 0, 10, 7, 2, 200, 16),
    ("Darmthir", "Blaze", 3, 2700, 170, 50, 100, 15, 6, 2, 228, 17),
    ("Wiveather", "Sky", 1, 2600, 180, 0, 250, 15, 7, 2, 238, 18),
    ("Yudenthile", "Wood", 2, 2500, 130, 100, 250, 10, 6, 0, 211, 19),
    ("Ghallianne", "Beast", 3, 2800, 160, 50, 200, 15, 8, 0, 241, 20),
    ("Zeeyown", "Gravity", 2, 4000, 210, 150, 150, 10, 7, 1, 249, 21),
    ("Juthersse", "Blood", 0, 2500, 150, 100, 200, 10, 7, 0, 223, 22),
    ("Devikher", "Sword", 4, 2600, 160, 50, 200, 25, 8, 0, 235, 23),
    ("Riebenhile", "Dream", 0, 2500, 170, 0, 250, 15, 6, 1, 227, 24),
    ("PyroKnight", "Fire", 3, 2300, 150, 100, 150, 15, 7, 1, 237, 25),
    ("HydroKnight", "Water", 0, 2000, 130, 150, 150, 15, 7, 0, 219, 26),
    ("AeroKnight", "Air", 1, 1900, 120, 50, 100, 20, 7, 2, 230, 27),
    ("GeoKnight", "Earth", 2, 2500, 140, 200, 200, 10, 6, 0, 236, 28),
    ("Centurion Altered", None, 4, 3500, 160, 600, 0, 25, 7, 1, 247, 29),
    ("Centurion", None, 4, 2500, 140, 500, 0, 20, 6, 1, 229, 30),
    ("Swordsman Altered", None, 4, 3200, 140, 500, 0, 15, 7, 0, 199, 31),
    ("Swordsman", None, 4, 2100, 120, 300, 0, 10, 6, 0, 169, 32),
    ("Defender Altered", None, 4, 3400, 130, 700, 0, 10, 6, 0, 195, 33),
    ("Defender", None, 4, 2600, 100, 400, 0, 5, 5, 0, 165, 34),
    ("Sniper Altered", None, 4, 2700, 120, 300, 0, 15, 6, 0, 187, 35),
    ("Sniper", None, 4, 1900, 100, 200, 0, 10, 5, 0, 157, 36),
    ("Cavalry Altered", None, 4, 3000, 130, 400, 0, 15, 7, 1, 191, 37),
    ("Cavalry", None, 4, 2200, 110, 250, 0, 10, 6, 1, 161, 38),
    ("Infantry Altered", None, 4, 2800, 140, 250, 0, 10, 6, 0, 174, 39),
    ("Infantry", None, 4, 2100, 120, 100, 0, 5, 5, 0, 144, 40),
    ("Scout Altered", None, 4, 2400, 120, 300, 0, 10, 7, 2, 176, 41),
    ("Scout", None, 4, 1400, 100, 150, 0, 5, 6, 2, 146, 42),
)

UNIT_INFOS: tuple[UnitInfo, ...] = tuple(
    UnitInfo(index, *row) for index, row in enumerate(_ROWS)
)
UNIT_INFO_BY_NAME: dict[str, UnitInfo] = {
    info.model_name: info for info in UNIT_INFOS
}

# Unit.optimusUnit: points Unit.unitInfo at this separate static 0x30-byte
# record. It is not part of Unit.modelNames/UNIT_INFOS, so keep its sentinel
# index outside the 43-entry sequential table.
OPTIMUS_UNIT_INFO = UnitInfo(
    index=len(UNIT_INFOS),
    model_name="Tianerx Optimus",
    elemental_type_string="Thunder",
    elemental_type=1,
    max_hp=7000,
    max_energy=300,
    armor=150,
    barrier=700,
    power=40,
    mobility=9,
    movement_type=2,
    auxiliary_0=300,
    unit_id=1,
)
SPECIAL_UNIT_INFOS_BY_NAME: dict[str, UnitInfo] = {
    OPTIMUS_UNIT_INFO.model_name: OPTIMUS_UNIT_INFO,
}


def find_unit_info(name: str) -> UnitInfo | None:
    """Find exact native UnitInfo data, including Unit.optimusUnit's special record."""
    return UNIT_INFO_BY_NAME.get(name) or SPECIAL_UNIT_INFOS_BY_NAME.get(name)


def find_unit_info_for_instance_name(name: str) -> UnitInfo | None:
    """Mirror Unit.initWithName: exact match, then modelName + hyphen prefix.

    The original scans Unit.modelNames in table order and accepts instance
    names beginning with a model name followed by a hyphen (for example
    Scout-1). It stores the complete supplied instance name on Unit.
    """
    exact = find_unit_info(name)
    if exact is not None:
        return exact
    for info in UNIT_INFOS:
        if name.startswith(info.model_name + "-"):
            return info
    for info in SPECIAL_UNIT_INFOS_BY_NAME.values():
        if name.startswith(info.model_name + "-"):
            return info
    return None
