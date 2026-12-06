"""Verified Unit.usedWeapon: resource accounting for every extracted Unit table.

All 43 static native WeaponInfo tables are sliced by UnitInfo.unitId from the
original executable. Unknown/uninitialized tables still fail closed.
"""
from __future__ import annotations

from dataclasses import dataclass

from tools.runtime_state import RuntimeState
from tools.unit_movement_stats import active_pp_level, calculate_max_energy
from tools.weapon_info import native_weapon_table_for_unit


@dataclass(frozen=True)
class WeaponResourceUse:
    unit_name: str
    weapon_index: int
    weapon_name: str
    ammo_before: int
    ammo_after: int
    energy_cost: int
    energy_before: int
    energy_after: int
    will_power_change_delta: int
    will_power_change_after: int | None


@dataclass(frozen=True)
class NativeAreaWeaponSelection:
    """The two getters used by GameStage.areaAttack for its active Unit."""

    unit_name: str
    weapon_index: int
    area_weapon_id: int
    weapon_name: str | None
    native_area_marker: int | None


@dataclass(frozen=True)
class AreaWeaponClassification:
    unit_name: str
    weapon_index: int
    weapon_name: str
    native_area_marker: int
    is_area_weapon: bool


def unit_area_weapon_selection(
    state: RuntimeState,
    unit_name: str,
) -> NativeAreaWeaponSelection:
    """Mirror Unit.areaWeaponIndex / areaWeaponId (ARMv7 0xdfb0 / 0xdfd8).

    Both native getters inspect only the final WeaponInfo record:
    - when its signed +0x08 area marker is nonzero, both return -1;
    - when the marker is zero, areaWeaponIndex returns numWeapons - 1
      and areaWeaponId returns the signed +0x0c word.

    The only fully extracted table is Tianerx Optimus, so unknown tables and
    incomplete native weapon counts fail closed instead of borrowing its tail.
    """
    unit = state.units.get(unit_name)
    if unit is None:
        raise ValueError(f"unit {unit_name!r} is not loaded")
    try:
        table = native_weapon_table_for_unit(unit, require_exact_count=False)
    except ValueError as exc:
        raise ValueError(
            f"unit {unit_name!r} has no reconstructed weapon table for areaWeaponIndex"
        ) from exc

    last_index = unit.num_weapons - 1
    weapon = table[last_index]
    marker = weapon.area_attack_marker
    if marker != 0:
        return NativeAreaWeaponSelection(
            unit_name=unit_name,
            weapon_index=-1,
            area_weapon_id=-1,
            weapon_name=None,
            native_area_marker=marker,
        )
    return NativeAreaWeaponSelection(
        unit_name=unit_name,
        weapon_index=last_index,
        area_weapon_id=weapon.values[2],
        weapon_name=weapon.name,
        native_area_marker=marker,
    )


def unit_is_area_weapon(
    state: RuntimeState,
    unit_name: str,
    weapon_index: int,
) -> AreaWeaponClassification:
    """Mirror Unit.isAreaWeapon: by testing WeaponInfo's signed +0x08 marker.

    The native method returns true exactly when the selected record's marker
    is zero; the resulting areaWeaponId comes from the same record's +0x0c.
    """

    if isinstance(weapon_index, bool) or not isinstance(weapon_index, int):
        raise ValueError("weapon index must be an integer")
    unit = state.units.get(unit_name)
    if unit is None:
        raise ValueError(f"unit {unit_name!r} is not loaded")
    try:
        table = native_weapon_table_for_unit(unit)
    except ValueError as exc:
        raise ValueError(
            f"unit {unit_name!r} has no reconstructed weapon table for isAreaWeapon:"
        ) from exc
    if not 0 <= weapon_index < unit.num_weapons:
        raise ValueError(
            f"weapon index {weapon_index} is outside native range 0..{unit.num_weapons - 1}"
        )

    weapon = table[weapon_index]
    return AreaWeaponClassification(
        unit_name=unit_name,
        weapon_index=weapon_index,
        weapon_name=weapon.name,
        native_area_marker=weapon.area_attack_marker,
        is_area_weapon=weapon.is_area_weapon,
    )


def use_weapon_resources(
    state: RuntimeState,
    unit_name: str,
    weapon_index: int,
) -> WeaponResourceUse:
    """Mirror Unit.usedWeapon: resource effects for any extracted Unit table.

    Native behavior:
    - positive ammo is decremented; zero and negative values stay unchanged;
    - energy cost is WeaponInfo +0x1c, except activePPLevel:14 makes it zero
      when the WeaponInfo +0x08 marker is nonzero;
    - the Pilot accumulates the negated WeaponInfo +0x20 value;
    - Unit.adjustEnergy: clamps current energy to [0, maxEnergy].

    This does not resolve any attack result, hit chance, or damage.
    """
    if isinstance(weapon_index, bool) or not isinstance(weapon_index, int):
        raise ValueError("weapon index must be an integer")
    unit = state.units.get(unit_name)
    if unit is None:
        raise ValueError(f"unit {unit_name!r} is not loaded")
    try:
        table = native_weapon_table_for_unit(unit)
    except ValueError as exc:
        raise ValueError(
            f"unit {unit_name!r} has no reconstructed native weapon table"
        ) from exc
    if not 0 <= weapon_index < unit.num_weapons:
        raise ValueError(
            f"weapon index {weapon_index} is outside native range 0..{unit.num_weapons - 1}"
        )
    if unit.ammo is None or len(unit.ammo) < unit.num_weapons:
        raise ValueError(f"unit {unit_name!r} has incomplete ammo state")
    if unit.current_energy is None:
        raise ValueError(f"unit {unit_name!r} current energy is unknown")
    if isinstance(unit.current_energy, bool) or not isinstance(unit.current_energy, int):
        raise ValueError(f"unit {unit_name!r} current energy must be an integer")

    weapon = table[weapon_index]
    pilot = None
    pp14 = 0
    if unit.pilot_name is not None:
        pilot = state.pilots.get(unit.pilot_name)
        if pilot is None:
            raise ValueError(
                f"unit {unit_name!r} references unloaded pilot {unit.pilot_name!r}"
            )
        pp14 = active_pp_level(state, unit.pilot_name, 14)

    energy_cost = weapon.energy_consumption
    if pp14 != 0 and weapon.pp14_energy_discount_marker != 0:
        energy_cost = 0

    max_energy = calculate_max_energy(state, unit_name)
    if isinstance(max_energy, bool) or not isinstance(max_energy, int):
        raise ValueError(f"unit {unit_name!r} max energy is not an integer")

    ammo_before = unit.ammo[weapon_index]
    if isinstance(ammo_before, bool) or not isinstance(ammo_before, int):
        raise ValueError(f"unit {unit_name!r} ammo[{weapon_index}] must be an integer")
    energy_before = unit.current_energy
    ammo_after = ammo_before - 1 if ammo_before > 0 else ammo_before
    energy_after = min(max_energy, max(0, energy_before - energy_cost))

    will_delta = -weapon.will_power_change
    will_after = None
    if pilot is not None:
        current_will_change = pilot.will_power_change
        if isinstance(current_will_change, bool) or not isinstance(current_will_change, int):
            raise ValueError(f"pilot {pilot.name!r} will-power accumulator must be an integer")
        will_after = current_will_change + will_delta

    new_ammo = list(unit.ammo)
    new_ammo[weapon_index] = ammo_after

    # Commit only after every required input has been validated.
    unit.ammo = tuple(new_ammo)
    unit.current_energy = energy_after
    if pilot is not None:
        pilot.will_power_change = will_after

    return WeaponResourceUse(
        unit_name=unit_name,
        weapon_index=weapon_index,
        weapon_name=weapon.name,
        ammo_before=ammo_before,
        ammo_after=ammo_after,
        energy_cost=energy_cost,
        energy_before=energy_before,
        energy_after=energy_after,
        will_power_change_delta=will_delta,
        will_power_change_after=will_after,
    )
