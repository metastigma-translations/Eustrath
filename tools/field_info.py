"""Native field terrain definitions recovered from the original ARMv7 binary.

DLFieldInfoTable contains 37 records of 0x20 bytes. Each record stores a
two-character field code, three movement costs, seven other signed field
properties, and two NSString pointers (resource/display names). Map.visitCell
indexes the first three values using Unit.movementType (Walk/Hover/Fly).
"""
from __future__ import annotations

from dataclasses import dataclass


MOVEMENT_TYPES: tuple[str, ...] = ("Walk", "Hover", "Fly")


@dataclass(frozen=True)
class FieldInfo:
    type_id: int
    short_name: str
    resource_name: str
    display_name: str
    raw_values: tuple[int, ...]
    
    @property
    def movement_costs(self) -> tuple[int, int, int]:
        return self.raw_values[0], self.raw_values[1], self.raw_values[2]


# The table order is the native fieldType integer, as returned by
# FieldInfoController.cellTypeOfShortName:. Values are signed 16-bit integers.
_FIELD_ROWS = (
    ("nl", "Null", "Null", (255, 255, 255, 0, 0, 0, 0, 0, 0, 0)),
    ("pl", "Plain", "Plain", (1, 1, 1, 0, 0, 1, 0, 0, 0, 0)),
    ("hl", "Hill", "Hill", (2, 1, 1, 0, 1, 1, 1, 0, 0, 5)),
    ("wo", "Wood", "Wood", (2, 1, 1, 0, 1, 1, 0, 0, 10, 5)),
    ("fr", "Forest", "Forest", (2, 2, 1, 1, 0, 0, 1, 0, 15, 10)),
    ("wd", "Wilderness", "Wilderness", (1, 1, 1, -2, -1, 2, 1, 0, 0, 5)),
    ("pt", "Pit", "Pit", (3, 2, 1, 1, 0, 0, 0, 0, 30, 20)),
    ("l1", "LakeShallow", "Lake, shallow", (2, 1, 1, 1, 0, -1, -1, 0, 5, 0)),
    ("l2", "LakeMid", "Lake, middle", (3, 2, 1, 2, 0, -1, -1, 0, 10, 5)),
    ("l3", "LakeDeep", "Lake, deep", (4, 2, 1, 2, 1, -1, -2, 0, 10, 10)),
    ("r1", "RiverShallow", "River, shallow", (3, 2, 1, 1, 1, -1, -1, 0, 0, 0)),
    ("r2", "RiverDeep", "River, deep", (4, 2, 1, 2, 1, -2, -2, 0, 10, 5)),
    ("ws", "Waterside", "Waterside", (1, 1, 1, 1, 1, 0, 0, 0, 0, 0)),
    ("rk", "Rock", "Rock", (3, 2, 1, -1, 0, 2, -1, 0, 10, 20)),
    ("bd", "Building", "Building", (2, 1, 1, 0, -1, 1, 1, 0, 20, 15)),
    ("fm", "Farm", "Farm", (2, 1, 1, 1, 0, 2, 1, 0, 5, 10)),
    ("fa", "Fortress", "Fortress Area", (1, 1, 1, -1, -1, 1, 1, 0, 15, 10)),
    ("rp", "Rampart", "Rampart", (2, 2, 1, -2, -2, 2, 0, 0, 20, 30)),
    ("ob", "Object", "Object", (4, 3, 1, 0, -1, 0, 0, 0, 15, 25)),
    ("rd", "Road", "Road", (1, 1, 1, -1, 1, 1, 0, 0, 0, 0)),
    ("v1", "SnowMountLow", "Snow Mtn., low", (2, 2, 1, 0, 0, 1, 1, 0, 15, 10)),
    ("v2", "SnowMountHigh", "Snow Mtn., high", (3, 3, 1, -1, 1, 2, 0, 0, 20, 15)),
    ("cr", "Crater", "Crater", (5, 3, 1, -2, -1, 2, 2, 0, 30, 30)),
    ("m1", "MountLow", "Mountain, low", (2, 2, 1, -1, 0, 1, 1, 0, 15, 15)),
    ("m2", "MountHigh", "Mountain, high", (3, 3, 1, -2, 1, 2, 1, 0, 20, 20)),
    ("fg", "Fog", "Plain, Fog", (2, 1, 1, 1, -1, -1, -2, 0, 30, 0)),
    ("s1", "SnowLow", "Snow, low", (1, 1, 1, 1, 0, 0, -1, 0, 10, 5)),
    ("s2", "SnowHigh", "Snow, high", (2, 1, 1, 2, 0, -1, -1, 0, 15, 10)),
    ("ic", "Ice", "Ice", (2, 1, 1, 2, 1, 0, -2, 0, 0, 0)),
    ("cf", "Cliff", "Cliff", (128, 128, 1, -1, 2, 0, 0, 0, 25, 15)),
    ("sp", "Slope", "Slope", (2, 2, 1, 0, 1, 0, 0, 0, 20, 5)),
    ("w1", "SwampShallow", "Swamp, shallow", (4, 2, 1, 1, 0, 1, 0, 0, 10, 20)),
    ("w2", "SwampDeep", "Swamp, deep", (128, 3, 1, 2, -1, 0, -1, 0, 20, 30)),
    ("ff", "ForestFog", "Forest, fog", (2, 2, 1, 2, 0, -1, -1, 0, 30, 10)),
    ("ds", "Desert", "Desert", (2, 2, 1, -2, 1, 2, 2, 0, 0, 10)),
    ("op", "OuterPlane", "Outer Plane", (1, 1, 1, 2, 2, 2, 2, 0, 0, 0)),
    ("--", "Enemy", "Enemy Place", (255, 255, 255, 0, 0, 0, 0, 0, 0, 0)),
)

FIELD_TYPES: tuple[FieldInfo, ...] = tuple(
    FieldInfo(i, short, resource, display, values)
    for i, (short, resource, display, values) in enumerate(_FIELD_ROWS)
)
FIELD_TYPE_BY_SHORT_NAME: dict[str, int] = {
    field.short_name: field.type_id for field in FIELD_TYPES
}
FIELD_MOVEMENT_COSTS: dict[int, tuple[int, int, int]] = {
    field.type_id: field.movement_costs for field in FIELD_TYPES
}


def field_type_id(short_name: str) -> int:
    """Resolve the original two-character field code to native fieldType."""
    try:
        return FIELD_TYPE_BY_SHORT_NAME[short_name]
    except KeyError as exc:
        raise ValueError(f"unknown native field short name {short_name!r}") from exc
