"""Native attack-range union used by Unit.attackRangeAfterMove:."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence


@dataclass(frozen=True)
class NativeAttackRange:
    """Foundation NSRange value (location, length), inclusive at both ends."""

    location: int
    length: int

    def __post_init__(self) -> None:
        if isinstance(self.location, bool) or not isinstance(self.location, int):
            raise ValueError("range location must be an integer")
        if isinstance(self.length, bool) or not isinstance(self.length, int) or self.length < 0:
            raise ValueError("range length must be a non-negative integer")
        if not -(1 << 31) <= self.location <= (1 << 31) - 1:
            raise ValueError("range location must fit a signed 32-bit integer")
        if self.length > (1 << 31) - 1:
            raise ValueError("range length must fit a signed 32-bit integer")

    @property
    def is_empty(self) -> bool:
        return self.length == 0

    @property
    def max_inclusive(self) -> int | None:
        return None if self.is_empty else self.location + self.length - 1

    def contains(self, distance: int) -> bool:
        if isinstance(distance, bool) or not isinstance(distance, int):
            raise ValueError("distance must be an integer")
        return not self.is_empty and self.location <= distance < self.location + self.length


def attack_range_after_move(
    weapon_values: Sequence[Sequence[int]],
    available_after_move: Sequence[bool],
) -> NativeAttackRange:
    """Mirror Unit.attackRangeAfterMove: (ARMv7 0x1112c) for known WeaponInfo.

    The native method scans every weapon slot, keeps only slots accepted by
    isWeaponAvailable:moved:, skips entries whose WeaponInfo +0x08 minimum
    range is zero (the native area-weapon marker), and converts each ordinary
    inclusive [min,max] interval to NSRange(location=min, length=max-min+1).
    It folds those ranges with Foundation NSUnionRange, which forms the
    smallest enclosing interval; gaps between weapon ranges are therefore
    included in the returned range.

    Availability is deliberately supplied by the caller: this leaf does not
    recreate ammo, EN, PP, or moved-weapon eligibility checks.
    """
    if len(weapon_values) != len(available_after_move):
        raise ValueError("availability flags must match the weapon slot count")

    result_location = 0
    result_end = 0
    have_range = False

    for index, (values, available) in enumerate(zip(weapon_values, available_after_move)):
        if not isinstance(available, bool):
            raise ValueError(f"availability flag for weapon {index} must be bool")
        if not available:
            continue
        if len(values) < 3:
            raise ValueError(f"weapon {index} must contain WeaponInfo values through +0x0c")
        minimum = values[1]
        maximum = values[2]
        for field_name, value in (("minimum range", minimum), ("maximum range", maximum)):
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"weapon {index} {field_name} must be an integer")
            if not -(1 << 31) <= value <= (1 << 31) - 1:
                raise ValueError(f"weapon {index} {field_name} must fit a signed 32-bit integer")

        # Native area weapons have minRange == 0 and are not unioned here.
        if minimum == 0:
            continue
        if minimum < 0 or maximum < minimum:
            raise ValueError(f"weapon {index} has an invalid ordinary attack range")

        candidate_end = maximum + 1
        if not have_range:
            result_location = minimum
            result_end = candidate_end
            have_range = True
        else:
            result_location = min(result_location, minimum)
            result_end = max(result_end, candidate_end)

    if not have_range:
        return NativeAttackRange(0, 0)
    return NativeAttackRange(result_location, result_end - result_location)
