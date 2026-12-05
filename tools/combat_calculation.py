"""Verified native elemental WeaponInfo lookup for the extracted Optimus table.

The ARMv7 Unit.elementalAdjust:ofWeapon: method reads the signed integer
array at WeaponInfo +0x28 + elementalType * 4. Only Tianerx Optimus has a
fully extracted WeaponInfo table in this repository; other tables fail closed.
"""
from __future__ import annotations

from dataclasses import dataclass

from tools.runtime_state import RuntimeState
from tools.unit_movement_stats import active_pp_level
from tools.unit_info import find_unit_info_for_instance_name
from tools.pilot_info import find_pilot_info, resolve_pilot_info
from tools.weapon_info import OPTIMUS_TIANERX_WEAPONS


@dataclass(frozen=True)
class ElementalAdjustment:
    attacker_unit_name: str
    defender_unit_name: str
    weapon_index: int
    defender_elemental_type: int
    adjustment: int


def elemental_adjust_for_weapon(
    state: RuntimeState,
    attacker_unit_name: str,
    defender_unit_name: str,
    weapon_index: int,
) -> ElementalAdjustment:
    """Mirror Unit.elementalAdjust:ofWeapon: (ARMv7 0xdf64).

    The defender's Unit.elementalType getter reads UnitInfo.elementalType.
    The attacker's method then indexes its WeaponInfo record's five-element
    signed-int array at byte offset +0x28. For the extracted table this is
    values[9..13], selected by elemental type 0..4.

    This is a leaf lookup only: it does not calculate the attack's damage,
    hit chance, terrain modifiers, critical damage, or mutate runtime state.
    """
    if isinstance(weapon_index, bool) or not isinstance(weapon_index, int):
        raise ValueError("weapon index must be an integer")

    attacker = state.units.get(attacker_unit_name)
    if attacker is None:
        raise ValueError(f"attacker unit {attacker_unit_name!r} is not loaded")
    if attacker.weapon_info_set != "tianerx_optimus":
        raise ValueError(
            f"unit {attacker_unit_name!r} has no reconstructed weapon table; "
            "only tianerx_optimus is supported"
        )
    if attacker.num_weapons != len(OPTIMUS_TIANERX_WEAPONS):
        raise ValueError(
            f"unit {attacker_unit_name!r} weapon count disagrees with Optimus table"
        )
    if not 0 <= weapon_index < attacker.num_weapons:
        raise ValueError(
            f"weapon index {weapon_index} is outside native range "
            f"0..{attacker.num_weapons - 1}"
        )

    defender = state.units.get(defender_unit_name)
    if defender is None:
        raise ValueError(f"defender unit {defender_unit_name!r} is not loaded")
    info = find_unit_info_for_instance_name(defender.unit_info_name or defender.name)
    if info is None:
        raise ValueError(
            f"defender unit {defender_unit_name!r} has no resolved native UnitInfo"
        )
    elemental_type = info.elemental_type
    if (
        isinstance(elemental_type, bool)
        or not isinstance(elemental_type, int)
        or not 0 <= elemental_type < 5
    ):
        raise ValueError(
            f"defender unit {defender_unit_name!r} has an invalid native elemental type"
        )

    weapon = OPTIMUS_TIANERX_WEAPONS[weapon_index]
    if len(weapon.values) != 14:
        raise ValueError(
            f"weapon {weapon.name!r} does not contain all 14 native integer fields"
        )
    adjustment = weapon.values[9 + elemental_type]
    if isinstance(adjustment, bool) or not isinstance(adjustment, int):
        raise ValueError(
            f"weapon {weapon.name!r} elemental adjustment is not an integer"
        )
    if not -(1 << 31) <= adjustment <= (1 << 31) - 1:
        raise ValueError(
            f"weapon {weapon.name!r} elemental adjustment is not signed 32-bit"
        )

    return ElementalAdjustment(
        attacker_unit_name=attacker_unit_name,
        defender_unit_name=defender_unit_name,
        weapon_index=weapon_index,
        defender_elemental_type=elemental_type,
        adjustment=adjustment,
    )



def effective_pp_against_pilot(
    state: RuntimeState,
    pilot_name: str | None,
    opposing_pilot_name: str | None,
    index: int,
) -> int:
    """Mirror Pilot.effectivePP:againstPilot: (ARMv7 0xcc04).

    Native sequence:
      penalty = max(0, other.activePPLevel:4 - self.activePPLevel:4)
      result = max(0, self.activePPLevel:index + self.activePPLevel:5 - penalty)

    A nil receiver returns zero through Objective-C nil messaging. A nil
    opposing Pilot contributes zero to the opposing PP4 value. Named but
    unresolved Pilot references fail closed instead of being treated as nil.
    """
    if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < 15:
        raise ValueError("PP ability index must be an integer in the native 0..14 range")
    if pilot_name is None:
        return 0
    if pilot_name not in state.pilots:
        raise ValueError(f"pilot {pilot_name!r} is not loaded")

    own_pp4 = active_pp_level(state, pilot_name, 4)
    other_pp4 = (
        0
        if opposing_pilot_name is None
        else active_pp_level(state, opposing_pilot_name, 4)
    )
    pp4_penalty = max(0, other_pp4 - own_pp4)
    result = active_pp_level(state, pilot_name, index) + active_pp_level(
        state, pilot_name, 5
    ) - pp4_penalty
    return max(0, result)



def _signed_int32(value: int) -> int:
    value &= 0xFFFFFFFF
    return value - 0x100000000 if value & 0x80000000 else value


@dataclass(frozen=True)
class AdjustedWeaponInfo:
    """Per-call WeaponInfo copy returned by Unit.weaponInfo:againstUnit:."""

    attacker_unit_name: str
    defender_unit_name: str | None
    weapon_index: int
    name: str
    values: tuple[int, ...]
    flags: tuple[int, int]

    @property
    def attack_power(self) -> int:
        return self.values[0]

    @property
    def range_value(self) -> int:
        return self.values[2]

    @property
    def energy_consumption(self) -> int:
        return self.values[6]

    @property
    def current_ammo(self) -> int:
        return self.values[8]


def weapon_info_against_unit(
    state: RuntimeState,
    attacker_unit_name: str,
    defender_unit_name: str | None,
    weapon_index: int,
) -> AdjustedWeaponInfo:
    """Mirror the ordinary-weapon path of Unit.weaponInfo:againstUnit: (0x10ee4).

    The native method copies the 0x40-byte WeaponInfo record, then adjusts
    fields for the current Unit/Pilot state. For Tianerx Optimus weapons whose
    WeaponInfo +0x08 field is nonzero (the five ordinary entries), it:

    - sets +0x04 from base attack power + Unit.attackAdjust + 10 * Pilot.level;
      Tianerx Optimus has UnitInfo.unitId 1, so isMechanicalUnit is false;
    - adds activePPLevel:9 to the +0x0c word only when its original value > 1;
    - sets byte +0x3d when activePPLevel:12 is nonzero;
    - sets +0x1c to zero when activePPLevel:14 is nonzero;
    - replaces +0x24 with the Unit's current ammo count for this weapon index.

    The return is a fresh value copy; RuntimeState is not mutated. The
    defender reference is unused on this ordinary-weapon branch. Arch Thunder
    has +0x08 == 0 and takes a separate target-position / aim-point attenuation
    branch, so it is explicitly rejected here until that branch is recovered.
    """
    if isinstance(weapon_index, bool) or not isinstance(weapon_index, int):
        raise ValueError("weapon index must be an integer")

    attacker = state.units.get(attacker_unit_name)
    if attacker is None:
        raise ValueError(f"attacker unit {attacker_unit_name!r} is not loaded")
    if attacker.weapon_info_set != "tianerx_optimus":
        raise ValueError(
            f"unit {attacker_unit_name!r} has no reconstructed weapon table; "
            "only tianerx_optimus is supported"
        )
    if attacker.num_weapons != len(OPTIMUS_TIANERX_WEAPONS):
        raise ValueError(
            f"unit {attacker_unit_name!r} weapon count disagrees with Optimus table"
        )
    if not 0 <= weapon_index < attacker.num_weapons:
        raise ValueError(
            f"weapon index {weapon_index} is outside native range "
            f"0..{attacker.num_weapons - 1}"
        )

    unit_info = find_unit_info_for_instance_name(
        attacker.unit_info_name or attacker.name
    )
    if unit_info is None or unit_info.model_name != "Tianerx Optimus" or unit_info.unit_id != 1:
        raise ValueError(
            f"unit {attacker_unit_name!r} is not using the native Tianerx Optimus UnitInfo"
        )

    weapon = OPTIMUS_TIANERX_WEAPONS[weapon_index]
    if len(weapon.values) != 14 or len(weapon.flags) != 2:
        raise ValueError(f"weapon {weapon.name!r} has an incomplete native record")
    if any(
        isinstance(value, bool) or not isinstance(value, int)
        or not -(1 << 31) <= value <= (1 << 31) - 1
        for value in weapon.values
    ):
        raise ValueError(f"weapon {weapon.name!r} has invalid signed-int fields")
    if any(
        isinstance(flag, bool) or not isinstance(flag, int) or not 0 <= flag <= 255
        for flag in weapon.flags
    ):
        raise ValueError(f"weapon {weapon.name!r} has invalid byte flags")

    # A nonzero WeaponInfo +0x08 selects the ordinary branch. Arch Thunder's
    # zero marker takes a distinct distance/aim-point calculation.
    if weapon.values[1] == 0:
        raise ValueError(
            "Arch Thunder uses the target-dependent WeaponInfo branch, which is not yet reconstructed"
        )

    if attacker.ammo is None or len(attacker.ammo) < attacker.num_weapons:
        raise ValueError(f"unit {attacker_unit_name!r} has incomplete ammo state")
    ammo = attacker.ammo[weapon_index]
    if (
        isinstance(ammo, bool)
        or not isinstance(ammo, int)
        or not -(1 << 31) <= ammo <= (1 << 31) - 1
    ):
        raise ValueError(
            f"unit {attacker_unit_name!r} ammo[{weapon_index}] must be a signed 32-bit integer"
        )

    pilot_level = 0
    pp9 = 0
    pp12 = 0
    pp14 = 0
    if attacker.pilot_name is not None:
        pilot = state.pilots.get(attacker.pilot_name)
        if pilot is None:
            raise ValueError(
                f"unit {attacker_unit_name!r} references unloaded pilot "
                f"{attacker.pilot_name!r}"
            )
        if pilot.level is None:
            if find_pilot_info(pilot.template_name or pilot.name) is not None:
                resolve_pilot_info(pilot)
        if (
            isinstance(pilot.level, bool)
            or not isinstance(pilot.level, int)
            or not 0 <= pilot.level <= (1 << 31) - 1
        ):
            raise ValueError(f"pilot {pilot.name!r} has an unknown or invalid level")
        pilot_level = pilot.level
        pp9 = active_pp_level(state, pilot.name, 9)
        pp12 = active_pp_level(state, pilot.name, 12)
        pp14 = active_pp_level(state, pilot.name, 14)

    attack_adjust = attacker.attack_adjust
    # Unit.attackAdjust is an integer ivar and a newly allocated native Unit
    # starts with it zero-initialized; None in an otherwise resolved state
    # therefore represents that native default.
    if attack_adjust is None:
        attack_adjust = 0
    if (
        isinstance(attack_adjust, bool)
        or not isinstance(attack_adjust, int)
        or not -(1 << 31) <= attack_adjust <= (1 << 31) - 1
    ):
        raise ValueError(f"unit {attacker_unit_name!r} attackAdjust is invalid")

    attack_power = _signed_int32(
        _signed_int32(weapon.values[0] + attack_adjust)
        + _signed_int32(pilot_level * 10)
    )

    range_value = weapon.values[2]
    if range_value > 1:
        range_value = _signed_int32(range_value + pp9)

    energy_consumption = 0 if pp14 != 0 else weapon.values[6]
    flags = (
        weapon.flags[0],
        1 if pp12 != 0 else weapon.flags[1],
    )
    values = list(weapon.values)
    values[0] = attack_power
    values[2] = range_value
    values[6] = energy_consumption
    values[8] = ammo

    return AdjustedWeaponInfo(
        attacker_unit_name=attacker_unit_name,
        defender_unit_name=defender_unit_name,
        weapon_index=weapon_index,
        name=weapon.name,
        values=tuple(values),
        flags=flags,
    )
