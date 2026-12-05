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
