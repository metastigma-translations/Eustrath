"""Static Tianerx Optimus WeaponInfo records extracted from the ARMv7 binary.

Each native record is 0x40 bytes:
NSString* name, fourteen signed 32-bit values, two byte flags, then padding.
Unit.optimusUnit copies the ninth integer (record offset +0x24) to ammo[i].
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class WeaponInfo:
    name: str
    values: tuple[int, ...]
    flags: tuple[int, int]

    @property
    def pp14_energy_discount_marker(self) -> int:
        """Native WeaponInfo field at +0x08 tested by Unit.energyConsumption:."""
        return self.values[1]

    @property
    def area_attack_marker(self) -> int:
        """Native WeaponInfo field at +0x08 tested by Unit.isAreaWeapon:."""
        return self.values[1]

    @property
    def is_area_weapon(self) -> bool:
        """Unit.isAreaWeapon: is true only when the native +0x08 marker is zero."""
        return self.area_attack_marker == 0

    @property
    def energy_consumption(self) -> int:
        """Native WeaponInfo field at +0x1c read by Unit.energyConsumption:."""
        return self.values[6]

    @property
    def will_power_change(self) -> int:
        """Native WeaponInfo field at +0x20 accumulated by Unit.usedWeapon:."""
        return self.values[7]

    @property
    def critical_modifier_at_0x14(self) -> int:
        """Raw signed field at WeaponInfo +0x14 used by criticalRatioWithWeapon:."""
        return self.values[4]

    @property
    def ammo_capacity(self) -> int:
        """Native field at WeaponInfo +0x24 copied by Unit.optimusUnit."""
        return self.values[8]


OPTIMUS_TIANERX_WEAPONS: tuple[WeaponInfo, ...] = (
    WeaponInfo("Thunder Pulse", (600, 1, 4, 10, 0, 0, 10, 0, -1, 0, 0, 1, -1, 0), (1, 0)),
    WeaponInfo("Rapier", (750, 1, 1, 10, 15, 0, 0, 0, -1, 0, 0, 0, 0, 0), (0, 1)),
    WeaponInfo("Lightning Blade", (1200, 1, 1, -10, 10, 105, 30, 0, -1, 0, 0, 1, 0, 0), (1, 1)),
    WeaponInfo("Lightning Vortex", (1550, 1, 6, 0, 5, 115, 60, 0, -1, 1, 0, 2, -1, 1), (1, 0)),
    WeaponInfo("Thunderbolt", (1900, 3, 8, -15, 15, 130, 100, 0, -1, 1, 1, 2, 0, 2), (1, 0)),
    WeaponInfo("Arch Thunder", (1200, 0, 0, -20, 5, 125, 150, 15, -1, 1, 0, 2, 0, 1), (1, 0)),
)
