"""Extracted native WeaponInfo tables for all 43 UnitInfo IDs.

The immutable payload contains the 44-entry UnitWeaponOffsets vector and all
151 0x40-byte WeaponInfo records decoded from the verified Mach-O. The native
loader is Unit.initWeaponInfo: (Thumb 0xdd04): it slices the global record
array at VA 0x6d7a0 using offsets at VA 0x6b344 and the UnitInfo.unitId.
The binary SHA-256 and decoding method are recorded in docs/SOURCE_MATERIALS.md.
"""
from __future__ import annotations

import base64
import json
import zlib
from dataclasses import dataclass


@dataclass(frozen=True)
class WeaponInfo:
    name: str
    values: tuple[int, ...]
    flags: tuple[int, int]

    @property
    def pp14_energy_discount_marker(self) -> int:
        return self.values[1]

    @property
    def area_attack_marker(self) -> int:
        return self.values[1]

    @property
    def is_area_weapon(self) -> bool:
        return self.area_attack_marker == 0

    @property
    def energy_consumption(self) -> int:
        return self.values[6]

    @property
    def will_power_change(self) -> int:
        return self.values[7]

    @property
    def critical_modifier_at_0x14(self) -> int:
        return self.values[4]

    @property
    def ammo_capacity(self) -> int:
        return self.values[8]


# zlib-compressed minified JSON: {table_offsets: [44 entries], records: [151 entries]}.
# The decoded rows are checked by tests against all 43 ID slices and known records.
_NATIVE_WEAPON_DATA_Z = (
    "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"
)
_NATIVE_WEAPON_DATA = json.loads(zlib.decompress(base64.b64decode(_NATIVE_WEAPON_DATA_Z)))

NATIVE_WEAPON_TABLE_OFFSETS: tuple[int, ...] = tuple(_NATIVE_WEAPON_DATA["table_offsets"])
NATIVE_WEAPON_RECORDS: tuple[WeaponInfo, ...] = tuple(
    WeaponInfo(row["name"], tuple(row["values"]), tuple(row["flags"]))
    for row in _NATIVE_WEAPON_DATA["records"]
)
NATIVE_WEAPON_TABLES: dict[int, tuple[WeaponInfo, ...]] = {
    unit_id: NATIVE_WEAPON_RECORDS[
        NATIVE_WEAPON_TABLE_OFFSETS[unit_id]:NATIVE_WEAPON_TABLE_OFFSETS[unit_id + 1]
    ]
    for unit_id in range(len(NATIVE_WEAPON_TABLE_OFFSETS) - 1)
}

# Preserve the public name used by the already reconstructed Optimus paths.
OPTIMUS_TIANERX_WEAPONS: tuple[WeaponInfo, ...] = NATIVE_WEAPON_TABLES[1]


def native_weapon_table(unit_id: int) -> tuple[WeaponInfo, ...]:
    """Return the static Unit.initWeaponInfo: table for native UnitInfo.unitId."""
    if isinstance(unit_id, bool) or not isinstance(unit_id, int):
        raise ValueError("native UnitInfo.unitId must be an integer")
    try:
        return NATIVE_WEAPON_TABLES[unit_id]
    except KeyError as exc:
        raise ValueError(f"native WeaponInfo table is unavailable for unitId {unit_id}") from exc


def native_weapon_table_for_unit(unit: object, *, require_exact_count: bool = True) -> tuple[WeaponInfo, ...]:
    """Resolve the loaded table tag on a UnitState and validate numWeapons.

    tianerx_optimus remains the compatibility tag for native UnitInfo ID 1.
    All other tables use native_unit_id_N. The caller chooses whether a
    shortened visible prefix is legal; Unit.areaWeaponIndex uses numWeapons-1
    directly, whereas resource use expects the complete initialized table.
    """
    table_tag = getattr(unit, "weapon_info_set", None)
    if table_tag is None:
        raise ValueError("Unit has no initialized native WeaponInfo table")
    if table_tag == "tianerx_optimus":
        unit_id = 1
    elif isinstance(table_tag, str) and table_tag.startswith("native_unit_id_"):
        suffix = table_tag.removeprefix("native_unit_id_")
        if not suffix.isdecimal():
            raise ValueError(f"invalid native WeaponInfo table tag {table_tag!r}")
        unit_id = int(suffix)
    else:
        raise ValueError(f"unknown native WeaponInfo table tag {table_tag!r}")

    table = native_weapon_table(unit_id)
    count = getattr(unit, "num_weapons", None)
    if isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= len(table):
        raise ValueError(f"Unit numWeapons is outside native table range 1..{len(table)}")
    if require_exact_count and count != len(table):
        raise ValueError(
            f"Unit numWeapons {count} disagrees with native unitId {unit_id} table count {len(table)}"
        )
    return table[:count]
