"""Native WeaponInfo copies and combat calculations from ARMv7 evidence.

Static WeaponInfo records are extracted for all 43 UnitInfo IDs. Dynamic
weapon-copy behavior and full damage/result generation are being generalized
separately; unsupported call paths continue to fail closed.
"""
from __future__ import annotations

from dataclasses import dataclass

from tools.runtime_state import Position, RuntimeState
from tools.unit_movement_stats import active_pp_level, calculate_max_hp
from tools.unit_info import find_unit_info_for_instance_name
from tools.pilot_info import find_pilot_info, resolve_pilot_info
from tools.weapon_info import (
    OPTIMUS_TIANERX_WEAPONS,
    native_weapon_table_for_unit,
)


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
    try:
        weapons = native_weapon_table_for_unit(attacker, require_exact_count=False)
    except ValueError as exc:
        raise ValueError(
            f"unit {attacker_unit_name!r} has no reconstructed native WeaponInfo table"
        ) from exc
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

    weapon = weapons[weapon_index]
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
    *,
    aim_point: Position | None = None,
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

    The return is a fresh value copy; RuntimeState is not mutated. For
    Arch Thunder (+0x08 == 0, areaWeaponId +0x0c == 0), the native branch
    obtains Unit.archThunderAttackRange, reads the class-global
    +[Unit archThunderAimPoint], obtains the target Unit.cellPosition, and
    scales the adjusted attack power by
    (attackRange + 1 - ManhattanDistance(aimPoint, targetPosition)) /
    (attackRange + 1). The aim point may be supplied explicitly or through
    RuntimeState.arch_thunder_aim_point.
    """
    if isinstance(weapon_index, bool) or not isinstance(weapon_index, int):
        raise ValueError("weapon index must be an integer")

    attacker = state.units.get(attacker_unit_name)
    if attacker is None:
        raise ValueError(f"attacker unit {attacker_unit_name!r} is not loaded")
    try:
        weapons = native_weapon_table_for_unit(attacker, require_exact_count=False)
    except ValueError as exc:
        raise ValueError(
            f"unit {attacker_unit_name!r} has no reconstructed native WeaponInfo table"
        ) from exc
    if not 0 <= weapon_index < attacker.num_weapons:
        raise ValueError(
            f"weapon index {weapon_index} is outside native range "
            f"0..{attacker.num_weapons - 1}"
        )

    unit_info = find_unit_info_for_instance_name(
        attacker.unit_info_name or attacker.name
    )
    if unit_info is None:
        raise ValueError(
            f"unit {attacker_unit_name!r} has no resolved native UnitInfo"
        )
    expected_tag = (
        "tianerx_optimus" if unit_info.unit_id == 1
        else f"native_unit_id_{unit_info.unit_id}"
    )
    if attacker.weapon_info_set != expected_tag:
        raise ValueError(
            f"unit {attacker_unit_name!r} WeaponInfo table does not match native UnitInfo ID {unit_info.unit_id}"
        )

    weapon = weapons[weapon_index]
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

    # A zero WeaponInfo +0x08 marks an area weapon. The static records
    # identify areaWeaponId +0x0c values 0..7. The generic shape factory
    # rejects ID 7, but the WeaponInfo getter itself still has a defined copy.
    is_area_weapon = weapon.values[1] == 0
    area_weapon_id = _require_int32(weapon.values[2], "WeaponInfo areaWeaponId")
    if is_area_weapon and not 0 <= area_weapon_id <= 7:
        raise ValueError(
            f"unsupported native areaWeaponId {area_weapon_id} for {weapon.name!r}"
        )

    ammo = None
    if not is_area_weapon:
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
        if not is_area_weapon:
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

    # Unit.isMechanicalUnit is true for native UnitInfo ID 15 and IDs > 28.
    # weaponInfo:againstUnit: uses ten times half the Pilot level for those
    # mechanical Units; all other Units use ten times the full level.
    level_contribution = (
        (pilot_level // 2) * 10
        if unit_info.unit_id == 15 or unit_info.unit_id > 28
        else pilot_level * 10
    )
    attack_power = _signed_int32(
        _signed_int32(weapon.values[0] + attack_adjust)
        + _signed_int32(level_contribution)
    )

    if is_area_weapon:
        # Area WeaponInfo copies bypass ordinary PP9 / PP12 / PP14 and ammo
        # replacement. ID 0 uses the class-global aim point; generic IDs
        # 1..7 normally keep base power, except IDs 4 and 5, which scale by
        # Manhattan distance from the attacker's own cellPosition.
        values = list(weapon.values)
        if defender_unit_name is None:
            values[0] = attack_power
            return AdjustedWeaponInfo(
                attacker_unit_name=attacker_unit_name,
                defender_unit_name=None,
                weapon_index=weapon_index,
                name=weapon.name,
                values=tuple(values),
                flags=weapon.flags,
            )

        defender = state.units.get(defender_unit_name)
        if defender is None:
            raise ValueError(f"defender unit {defender_unit_name!r} is not loaded")

        if area_weapon_id == 0:
            if defender.cell_position is None:
                raise ValueError(
                    f"defender unit {defender_unit_name!r} has no resolved cell position"
                )
            resolved_aim_point = (
                aim_point if aim_point is not None else state.arch_thunder_aim_point
            )
            if not isinstance(resolved_aim_point, Position):
                raise ValueError(
                    "Arch Thunder requires the native class-global aim point from +[Unit archThunderAimPoint]"
                )
            ranges = arch_thunder_ranges(state, attacker_unit_name)
            distance = arch_thunder_manhattan_distance(
                resolved_aim_point, defender.cell_position
            )
            attack_power = arch_thunder_damage_power_for_distance(
                attack_power, distance, ranges.attack_range
            )
        elif AREA_WEAPON_DISTANCE_SCALING[area_weapon_id]:
            if attacker.cell_position is None:
                raise ValueError(
                    f"area attacker {attacker_unit_name!r} has no resolved cell position"
                )
            if defender.cell_position is None:
                raise ValueError(
                    f"defender unit {defender_unit_name!r} has no resolved cell position"
                )
            range_value = area_weapon_range(state, attacker_unit_name)
            denominator = _require_int32(
                range_value + 1, "generic areaWeaponRange + 1"
            )
            if denominator <= 0:
                raise ValueError("generic areaWeaponRange must be nonnegative")
            distance = arch_thunder_manhattan_distance(
                attacker.cell_position, defender.cell_position
            )
            numerator = _signed_int32(
                attack_power * _signed_int32(denominator - distance)
            )
            attack_power = _trunc_div(numerator, denominator)

        values[0] = attack_power
        return AdjustedWeaponInfo(
            attacker_unit_name=attacker_unit_name,
            defender_unit_name=defender_unit_name,
            weapon_index=weapon_index,
            name=weapon.name,
            values=tuple(values),
            flags=weapon.flags,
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


# Native Unit(Battle).calculationWithWeapon:againstUnit:counterWeapon:
# The method returns a seven-field, 0x1c-byte AttackCalculation value.
from tools.field_info import FIELD_TYPES
from tools.unit_movement_stats import (
    calculate_armor,
    calculate_barrier,
    calculate_power,
)
from tools.validate_maps import FieldTypeGrid


_INT32_MIN = -(1 << 31)
_INT32_MAX = (1 << 31) - 1


def _require_int32(value: int | None, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{label} must be a known integer")
    if not _INT32_MIN <= value <= _INT32_MAX:
        raise ValueError(f"{label} must fit a signed 32-bit native integer")
    return value


def _trunc_div(value: int, divisor: int) -> int:
    """Signed integer division rounded toward zero, matching the ARM code."""
    if divisor <= 0:
        raise ValueError("divisor must be positive")
    magnitude = abs(value) // divisor
    return -magnitude if value < 0 else magnitude


def _unit_info_and_element(state: RuntimeState, unit_name: str):
    unit = state.units.get(unit_name)
    if unit is None:
        raise ValueError(f"unit {unit_name!r} is not loaded")
    info = find_unit_info_for_instance_name(unit.unit_info_name or unit.name)
    if info is None:
        raise ValueError(f"unit {unit_name!r} has no resolved native UnitInfo")
    if (
        isinstance(info.elemental_type, bool)
        or not isinstance(info.elemental_type, int)
        or not 0 <= info.elemental_type < 5
    ):
        raise ValueError(f"unit {unit_name!r} has an invalid native elemental type")
    return unit, info, info.elemental_type


def _pilot_for_unit(state: RuntimeState, unit_name: str):
    unit = state.units.get(unit_name)
    if unit is None:
        raise ValueError(f"unit {unit_name!r} is not loaded")
    if unit.pilot_name is None:
        return None
    pilot = state.pilots.get(unit.pilot_name)
    if pilot is None:
        raise ValueError(
            f"unit {unit_name!r} references unloaded pilot {unit.pilot_name!r}"
        )
    return pilot


def _pilot_ability_value(state: RuntimeState, unit_name: str, field_name: str) -> int:
    pilot = _pilot_for_unit(state, unit_name)
    if pilot is None:
        return 0
    value = getattr(pilot.ability, field_name)
    return _require_int32(value, f"{pilot.name}.ability.{field_name}")


def _effective_will_power(state: RuntimeState, unit_name: str) -> int:
    pilot = _pilot_for_unit(state, unit_name)
    if pilot is None:
        return 0
    will_power = _require_int32(pilot.will_power, f"{pilot.name}.will_power")
    pending = _require_int32(
        pilot.will_power_change, f"{pilot.name}.will_power_change"
    )
    return _signed_int32(will_power + pending)


def _effective_wave_power(state: RuntimeState, unit_name: str) -> int:
    pilot = _pilot_for_unit(state, unit_name)
    if pilot is None:
        return 0
    wave_power = _require_int32(
        pilot.ability.wave_power, f"{pilot.name}.ability.wave_power"
    )
    will_power = _require_int32(pilot.will_power, f"{pilot.name}.will_power")
    return _signed_int32(wave_power + will_power)


def _effective_barrier(state: RuntimeState, defender_unit_name: str) -> int:
    """Mirror Unit.effectiveBarrier (ARMv7 0xf260)."""
    barrier = _require_int32(
        calculate_barrier(state, defender_unit_name),
        f"{defender_unit_name}.barrier",
    )
    if _pilot_for_unit(state, defender_unit_name) is None:
        return barrier
    wave = _effective_wave_power(state, defender_unit_name)
    return _trunc_div(_signed_int32(barrier * wave), 100)


def _field_type_at(
    field_grid: FieldTypeGrid,
    position,
    label: str,
) -> int:
    if position is None:
        raise ValueError(f"{label} cell position is unknown")
    x = position.x
    y = position.y
    if (
        isinstance(x, bool) or not isinstance(x, int)
        or isinstance(y, bool) or not isinstance(y, int)
    ):
        raise ValueError(f"{label} cell position must contain integer coordinates")
    if (
        isinstance(field_grid.width, bool)
        or not isinstance(field_grid.width, int)
        or field_grid.width <= 0
        or isinstance(field_grid.height, bool)
        or not isinstance(field_grid.height, int)
        or field_grid.height <= 0
        or len(field_grid.field_types) != field_grid.width * field_grid.height
    ):
        raise ValueError("field grid dimensions and cell data disagree")
    if x < 0 or y < 0 or x >= field_grid.width or y >= field_grid.height:
        raise ValueError(f"{label} position ({x}, {y}) is outside the native field map")
    field_type = field_grid.field_types[y * field_grid.width + x]
    if (
        isinstance(field_type, bool)
        or not isinstance(field_type, int)
        or not 0 <= field_type < len(FIELD_TYPES)
    ):
        raise ValueError(f"{label} position resolves to an unknown native field type")
    return field_type


@dataclass(frozen=True)
class AttackCalculation:
    """Seven native fields returned by calculationWithWeapon:... (0x28cf8).

    Field offsets are preserved by name:
      +0x00 normal damage after mitigation/terrain/counter adjustment
      +0x04 critical damage after mitigation/terrain/counter adjustment
      +0x08 hit chance
      +0x0c pre-mitigation normal damage word
      +0x10 pre-mitigation critical damage word
      +0x14 defender effectiveBarrier
      +0x18 WeaponInfo byte flag at +0x3c
    """

    attacker_unit_name: str
    defender_unit_name: str
    weapon_index: int
    counter_weapon: int
    normal_damage: int
    critical_damage: int
    hit_chance: int
    native_word_0x0c: int
    native_word_0x10: int
    effective_barrier: int
    weapon_flag_0x3c: int


def calculate_attack_with_weapon(
    state: RuntimeState,
    attacker_unit_name: str,
    defender_unit_name: str,
    weapon_index: int,
    field_grid: FieldTypeGrid,
    *,
    counter_weapon: int = -1,
    aim_point: Position | None = None,
) -> AttackCalculation:
    """Mirror Unit(Battle).calculationWithWeapon:againstUnit:counterWeapon:.

    Uses the static WeaponInfo table for the attacker's native UnitInfo ID.
    Dynamic ordinary and area WeaponInfo copies are handled by
    weapon_info_against_unit(...), including Arch Thunder's class-global aim
    point and the separate distance-scaling cases for generic area IDs 4/5.

    The returned record is a pure calculation result; this helper does not
    mutate Unit HP, ammunition, EN, Pilot will, battle state, or event queues.
    """
    counter = _require_int32(counter_weapon, "counter_weapon")
    if isinstance(weapon_index, bool) or not isinstance(weapon_index, int):
        raise ValueError("weapon index must be an integer")
    attacker_state = state.units.get(attacker_unit_name)
    if attacker_state is None:
        raise ValueError(f"attacker unit {attacker_unit_name!r} is not loaded")
    try:
        native_weapon_table_for_unit(
            attacker_state, require_exact_count=False
        )
    except ValueError as exc:
        raise ValueError(
            f"attacker unit {attacker_unit_name!r} has no initialized native WeaponInfo table"
        ) from exc
    if not 0 <= weapon_index < attacker_state.num_weapons:
        raise ValueError(
            f"weapon index {weapon_index} is outside native range "
            f"0..{attacker_state.num_weapons - 1}"
        )
    attacker, attacker_info, attacker_element = _unit_info_and_element(
        state, attacker_unit_name
    )
    defender, _defender_info, defender_element = _unit_info_and_element(
        state, defender_unit_name
    )

    attacker_field_type = _field_type_at(
        field_grid, attacker.cell_position, "attacker"
    )
    defender_field_type = _field_type_at(
        field_grid, defender.cell_position, "defender"
    )
    attacker_field = FIELD_TYPES[attacker_field_type]
    defender_field = FIELD_TYPES[defender_field_type]
    # The native routine reads signed short at FieldInfo +0x16, which is
    # raw_values[9] in the extracted 10-short FieldInfo record.
    defender_field_accuracy = _require_int32(
        defender_field.raw_values[9],
        f"{defender_field.display_name}.raw_values[9]",
    )

    weapon = weapon_info_against_unit(
        state,
        attacker_unit_name,
        defender_unit_name,
        weapon_index,
        aim_point=aim_point,
    )
    elemental = elemental_adjust_for_weapon(
        state, attacker_unit_name, defender_unit_name, weapon_index
    ).adjustment

    attacker_offense = _pilot_ability_value(
        state, attacker_unit_name, "offense_power"
    )
    attacker_accuracy = _pilot_ability_value(
        state, attacker_unit_name, "accuracy"
    )
    attacker_will = _effective_will_power(state, attacker_unit_name)
    attacker_wave = _effective_wave_power(state, attacker_unit_name)
    defender_defense = _pilot_ability_value(
        state, defender_unit_name, "defense_power"
    )
    defender_dexterity = _pilot_ability_value(
        state, defender_unit_name, "dexterity"
    )
    defender_will = _effective_will_power(state, defender_unit_name)
    defender_wave = _effective_wave_power(state, defender_unit_name)

    # Native damage base: (attacker offense + effective will
    # - defender field property + attacker effective wave
    # + 10 * elemental adjustment - defender defense
    # - defender effective will) * adjusted WeaponInfo power / 100.
    damage_term = _signed_int32(attacker_offense + attacker_will)
    damage_term = _signed_int32(damage_term - defender_field_accuracy)
    damage_term = _signed_int32(damage_term + attacker_wave)
    damage_term = _signed_int32(
        damage_term + _signed_int32(10 * elemental)
    )
    damage_term = _signed_int32(damage_term - defender_defense)
    damage_term = _signed_int32(damage_term - defender_will)
    base_damage = _trunc_div(
        _signed_int32(damage_term * weapon.attack_power), 100
    )

    attack_pp2 = effective_pp_against_pilot(
        state, attacker.pilot_name, defender.pilot_name, 2
    )
    defense_pp3 = effective_pp_against_pilot(
        state, defender.pilot_name, attacker.pilot_name, 3
    )
    damage_pp_delta = _signed_int32(attack_pp2 - defense_pp3)
    damage_factor = _signed_int32(
        100 + _signed_int32(20 * damage_pp_delta)
    )
    normal_pre = _trunc_div(
        _signed_int32(base_damage * damage_factor), 100
    )
    # Native ARM sequence computes signed (normal_pre * 5) / 4 with
    # truncation toward zero, using a sign correction before ASR.
    critical_pre = _trunc_div(_signed_int32(normal_pre * 5), 4)

    # WeaponInfo flag +0x3c bypasses Unit.armor when nonzero.
    normal_after_armor = normal_pre
    critical_after_armor = critical_pre
    if weapon.flags[0] == 0:
        defender_armor = _require_int32(
            calculate_armor(state, defender_unit_name),
            f"{defender_unit_name}.armor",
        )
        normal_after_armor = _signed_int32(normal_after_armor - defender_armor)
        critical_after_armor = _signed_int32(
            critical_after_armor - defender_armor
        )

    effective_barrier = _effective_barrier(state, defender_unit_name)
    normal_after_barrier = _signed_int32(
        normal_after_armor - effective_barrier
    )
    critical_after_barrier = _signed_int32(
        critical_after_armor - effective_barrier
    )

    attacker_terrain_value = _require_int32(
        attacker_field.raw_values[1 + attacker_element],
        f"{attacker_field.display_name}.raw_values[{1 + attacker_element}]",
    )
    defender_terrain_value = _require_int32(
        defender_field.raw_values[1 + defender_element],
        f"{defender_field.display_name}.raw_values[{1 + defender_element}]",
    )
    terrain_delta = _signed_int32(
        attacker_terrain_value - defender_terrain_value
    )
    normal_terrain_delta = _trunc_div(
        _signed_int32(normal_after_barrier * terrain_delta), 5
    )
    critical_terrain_delta = _trunc_div(
        _signed_int32(critical_after_barrier * terrain_delta), 5
    )
    normal_after_terrain = _signed_int32(
        normal_after_barrier + normal_terrain_delta
    )
    critical_after_terrain = _signed_int32(
        critical_after_barrier + critical_terrain_delta
    )
    # ARM BIC with the sign mask clamps negative post-mitigation damage to 0.
    normal_final = max(0, normal_after_terrain)
    critical_final = max(0, critical_after_terrain)

    # Hit chance uses the defender's final field value at +0x16, pilot
    # accuracy/dexterity, Unit.power x effectiveWavePower, effective will,
    # and effective PP indices 0/1.
    attacker_power = _require_int32(
        calculate_power(state, attacker_unit_name),
        f"{attacker_unit_name}.power",
    )
    defender_power = _require_int32(
        calculate_power(state, defender_unit_name),
        f"{defender_unit_name}.power",
    )
    attacker_stat_product = _signed_int32(attacker_power * attacker_wave)
    attacker_hit_stat = _trunc_div(
        _signed_int32(
            _trunc_div(attacker_stat_product, 100) + attacker_will
        ),
        3,
    )
    defender_stat_product = _signed_int32(defender_power * defender_wave)
    defender_hit_stat = _trunc_div(
        _signed_int32(
            _trunc_div(defender_stat_product, 100) + defender_will
        ),
        3,
    )

    pp0 = effective_pp_against_pilot(
        state, attacker.pilot_name, defender.pilot_name, 0
    )
    pp1 = effective_pp_against_pilot(
        state, attacker.pilot_name, defender.pilot_name, 1
    )
    hit_pp_delta = _signed_int32(pp0 - pp1)
    hit_base = _signed_int32(weapon.values[3] + 75)
    hit_base = _signed_int32(hit_base - defender_field_accuracy)
    hit_base = _signed_int32(hit_base + attacker_accuracy)
    hit_base = _signed_int32(hit_base - defender_dexterity)
    hit_chance = _signed_int32(hit_base + attacker_hit_stat)
    hit_chance = _signed_int32(hit_chance - defender_hit_stat)
    hit_chance = _signed_int32(
        hit_chance + _signed_int32(hit_pp_delta * 20)
    )

    if counter == -3:
        hit_chance = _signed_int32(hit_chance * 2)
        normal_final = _trunc_div(normal_final, 2)
        critical_final = _trunc_div(critical_final, 2)
    elif counter == -2:
        hit_chance = _trunc_div(hit_chance, 2)
        normal_final = (normal_final * 5 + 3) // 4
        critical_final = (critical_final * 5 + 3) // 4

    hit_chance = max(5, min(95, hit_chance))
    return AttackCalculation(
        attacker_unit_name=attacker_unit_name,
        defender_unit_name=defender_unit_name,
        weapon_index=weapon_index,
        counter_weapon=counter,
        normal_damage=normal_final,
        critical_damage=critical_final,
        hit_chance=hit_chance,
        native_word_0x0c=normal_pre,
        native_word_0x10=critical_pre,
        effective_barrier=effective_barrier,
        weapon_flag_0x3c=weapon.flags[0],
    )


# Native Unit.excellentAccuracy / goodAccuracy / poorAccuracy table at
# VA 0x6b908. Each 12-byte row is three signed-int thresholds; the selector
# accessors index it by Unit.attackType (0..3).
UNIT_ATTACK_ACCURACY_THRESHOLDS: tuple[tuple[int, int, int], ...] = (
    (95, 90, 50),
    (90, 80, 40),
    (85, 70, 30),
    (70, 50, 15),
)


@dataclass(frozen=True)
class AttackExpectation:
    """Native Unit.attackExpectationWithWeapon:againstUnit:isCounter: score."""

    attacker_unit_name: str
    defender_unit_name: str
    weapon_index: int
    is_counter: bool
    calculation: AttackCalculation
    defender_hp: int
    attacker_max_hp: int
    lethal: bool
    expectation_damage_value: int
    expectation_hit_chance: int
    accuracy_multiplier: float
    score: float


def unit_attack_accuracy_thresholds(
    state: RuntimeState,
    attacker_unit_name: str,
) -> tuple[int, int, int]:
    """Mirror Unit.excellentAccuracy / goodAccuracy / poorAccuracy.

    All three getters index the same native 4 × 3 signed-int table by the
    attacker's Unit.attackType ivar. The tuple order is excellent, good, poor.
    """
    attacker = state.units.get(attacker_unit_name)
    if attacker is None:
        raise ValueError(f"attacker unit {attacker_unit_name!r} is not loaded")
    attack_type = attacker.attack_type
    if (
        isinstance(attack_type, bool)
        or not isinstance(attack_type, int)
        or not 0 <= attack_type < len(UNIT_ATTACK_ACCURACY_THRESHOLDS)
    ):
        raise ValueError(
            f"unit {attacker_unit_name!r} attackType must be in native table range 0..3"
        )
    return UNIT_ATTACK_ACCURACY_THRESHOLDS[attack_type]


def unit_attack_accuracy_expectation_multiplier(
    state: RuntimeState,
    attacker_unit_name: str,
    hit_chance: int,
) -> float:
    """Select the native 1.5 / 1.2 / 1.0 / 0.5 expectation accuracy weight."""
    if isinstance(hit_chance, bool) or not isinstance(hit_chance, int):
        raise ValueError("hit_chance must be an integer")
    excellent, good, poor = unit_attack_accuracy_thresholds(
        state, attacker_unit_name
    )
    if hit_chance >= excellent:
        return 1.5
    if hit_chance >= good:
        return 1.2
    if hit_chance >= poor:
        return 1.0
    return 0.5


def attack_expectation_with_weapon(
    state: RuntimeState,
    attacker_unit_name: str,
    defender_unit_name: str,
    weapon_index: int,
    field_grid: FieldTypeGrid,
    *,
    is_counter: bool = False,
) -> AttackExpectation:
    """Mirror Unit.attackExpectationWithWeapon:againstUnit:isCounter: (0x28885).

    It first calls the ordinary AttackCalculation getter
    calculationWithWeapon:againstUnit: (native counterWeapon = -1). Its
    expectation multiplier then uses:
      - normal damage unless it is lethal against defender.hp;
      - on a lethal hit, normal damage + attacker's maxHP, ×10 for a
        non-counter attack and ×1 for a counter, with hit chance doubled;
      - a hit-chance multiplier selected from the attacker's
        excellent/good/poor accuracy thresholds: 1.5 / 1.2 / 1.0 / 0.5.

    Finally it multiplies (weighted hit chance × accuracy multiplier) by the
    damage value in binary64, matching the native VFP instruction order.
    This is a pure score leaf: it does not consume resources or mutate HP.
    """
    if type(is_counter) is not bool:
        raise ValueError("is_counter must be a boolean")
    attacker = state.units.get(attacker_unit_name)
    defender = state.units.get(defender_unit_name)
    if attacker is None:
        raise ValueError(f"attacker unit {attacker_unit_name!r} is not loaded")
    if defender is None:
        raise ValueError(f"defender unit {defender_unit_name!r} is not loaded")

    calculation = calculate_attack_with_weapon(
        state,
        attacker_unit_name,
        defender_unit_name,
        weapon_index,
        field_grid,
        counter_weapon=-1,
    )
    defender_hp = defender.current_hp
    if (
        isinstance(defender_hp, bool)
        or not isinstance(defender_hp, int)
        or not -(1 << 31) <= defender_hp <= (1 << 31) - 1
    ):
        raise ValueError(f"defender Unit {defender_unit_name!r} HP is unresolved")
    attacker_max_hp = _require_int32(
        calculate_max_hp(state, attacker_unit_name),
        f"{attacker_unit_name}.maxHP",
    )
    lethal = defender_hp <= calculation.normal_damage
    if lethal:
        damage_value = _signed_int32(
            calculation.normal_damage + attacker_max_hp
        )
        if not is_counter:
            damage_value = _signed_int32(damage_value * 10)
        hit_chance = _signed_int32(calculation.hit_chance * 2)
    else:
        damage_value = calculation.normal_damage
        hit_chance = calculation.hit_chance

    accuracy_multiplier = unit_attack_accuracy_expectation_multiplier(
        state, attacker_unit_name, hit_chance
    )

    score = (float(hit_chance) * accuracy_multiplier) * float(damage_value)
    return AttackExpectation(
        attacker_unit_name=attacker_unit_name,
        defender_unit_name=defender_unit_name,
        weapon_index=weapon_index,
        is_counter=is_counter,
        calculation=calculation,
        defender_hp=defender_hp,
        attacker_max_hp=attacker_max_hp,
        lethal=lethal,
        expectation_damage_value=damage_value,
        expectation_hit_chance=hit_chance,
        accuracy_multiplier=accuracy_multiplier,
        score=score,
    )


# Binary byte table at VA 0x6b8c0, indexed directly by areaWeaponId.
# Its eight bytes are 01 00 00 00 01 01 00 01.
AREA_WEAPON_DISTANCE_SCALING: tuple[bool, ...] = (
    True, False, False, False, True, True, False, True,
)


def area_weapon_range(state: RuntimeState, attacker_unit_name: str) -> int:
    """Mirror Unit.areaWeaponRange (ARMv7 IMP 0xe9c5, Thumb 0xe9c4).

    The native TBB switch reads the final WeaponInfo record's areaWeaponId:
      0 -> archThunderAimRange + archThunderAttackRange
      1 -> trunc(willPower / 20)
      2, 3 -> trunc(willPower / 6)
      4 -> trunc(willPower / 25)
      5 -> 256
      6 -> trunc(willPower / 10)
      7 -> 10

    Nil Pilot messaging yields willPower zero; an unresolved non-nil Pilot
    remains an error. A Unit with no final area weapon returns zero.
    """
    attacker = state.units.get(attacker_unit_name)
    if attacker is None:
        raise ValueError(f"unit {attacker_unit_name!r} is not loaded")
    try:
        table = native_weapon_table_for_unit(attacker, require_exact_count=False)
    except ValueError as exc:
        raise ValueError(
            f"unit {attacker_unit_name!r} has no initialized native WeaponInfo table"
        ) from exc
    final_weapon = table[-1]
    if final_weapon.values[1] != 0:
        return 0
    area_id = _require_int32(
        final_weapon.values[2], f"{attacker_unit_name}.areaWeaponId"
    )
    if not 0 <= area_id <= 7:
        return 0
    if area_id == 0:
        return arch_thunder_ranges(state, attacker_unit_name).aim_plus_attack_range
    if area_id == 5:
        return 256
    if area_id == 7:
        return 10

    will_power = 0
    if attacker.pilot_name is not None:
        pilot = state.pilots.get(attacker.pilot_name)
        if pilot is None:
            raise ValueError(
                f"unit {attacker_unit_name!r} references unloaded Pilot {attacker.pilot_name!r}"
            )
        will_power = _require_int32(
            pilot.will_power, f"{pilot.name}.will_power"
        )

    if area_id == 1:
        return _trunc_div(will_power, 20)
    if area_id in (2, 3):
        return _trunc_div(will_power, 6)
    if area_id == 4:
        return _trunc_div(will_power, 25)
    if area_id == 6:
        return _trunc_div(will_power, 10)
    return 0


@dataclass(frozen=True)
class ArchThunderRanges:
    """Native Arch Thunder range values derived from the attacker's Pilot Will."""

    attacker_unit_name: str
    will_power: int
    aim_range: int
    attack_range: int
    aim_plus_attack_range: int


@dataclass(frozen=True)
class ArchThunderTarget:
    """One live Unit selected by the native Arch Thunder Manhattan-radius test."""

    unit_name: str
    distance: int


@dataclass(frozen=True)
class ArchThunderTargetSelection:
    """Target snapshot produced by GameStage.archThunderAttack."""

    attacker_unit_name: str
    aim_point: Position
    attack_range: int
    targets: tuple[ArchThunderTarget, ...]


def arch_thunder_ranges(
    state: RuntimeState,
    attacker_unit_name: str,
) -> ArchThunderRanges:
    """Mirror Unit.archThunderAttackRange, archThunderAimRange and areaWeaponRange.

    The extracted Tianerx Optimus WeaponInfo table has one area weapon:
    Arch Thunder, whose +0x08 marker is zero and whose +0x0c areaWeaponId is
    zero. For areaWeaponId 0, areaWeaponRange is aimRange + attackRange.

    Both range getters send Pilot.willPower directly. They do not include the
    pending willPowerChange accumulator. Objective-C nil messaging makes the
    no-Pilot result zero; an unresolved non-nil Pilot fails closed here.
    """
    attacker = state.units.get(attacker_unit_name)
    if attacker is None:
        raise ValueError(f"attacker unit {attacker_unit_name!r} is not loaded")
    if attacker.weapon_info_set != "tianerx_optimus":
        raise ValueError(
            f"unit {attacker_unit_name!r} has no reconstructed Tianerx Optimus weapon table"
        )
    if attacker.num_weapons != len(OPTIMUS_TIANERX_WEAPONS):
        raise ValueError(
            f"unit {attacker_unit_name!r} weapon count disagrees with Optimus table"
        )
    unit_info = find_unit_info_for_instance_name(
        attacker.unit_info_name or attacker.name
    )
    if (
        unit_info is None
        or unit_info.model_name != "Tianerx Optimus"
        or unit_info.unit_id != 1
    ):
        raise ValueError(
            f"unit {attacker_unit_name!r} is not using the native Tianerx Optimus UnitInfo"
        )

    area_weapon = OPTIMUS_TIANERX_WEAPONS[-1]
    if area_weapon.values[1] != 0:
        raise ValueError("the final Optimus weapon is not marked as an area weapon")
    area_weapon_id = _require_int32(
        area_weapon.values[2], "Arch Thunder WeaponInfo +0x0c"
    )
    if area_weapon_id != 0:
        raise ValueError(
            f"unsupported Optimus areaWeaponId {area_weapon_id}; only ID 0 is reconstructed"
        )

    will_power = 0
    if attacker.pilot_name is not None:
        pilot = state.pilots.get(attacker.pilot_name)
        if pilot is None:
            raise ValueError(
                f"unit {attacker_unit_name!r} references unloaded pilot "
                f"{attacker.pilot_name!r}"
            )
        will_power = _require_int32(
            pilot.will_power, f"{pilot.name}.will_power"
        )

    # The ARM multiply-high sequences implement these signed divisions
    # with truncation toward zero: (willPower + 10) / 40 and willPower / 20.
    attack_range = _trunc_div(_signed_int32(will_power + 10), 40)
    aim_range = _trunc_div(will_power, 20)
    # This aggregate is informational only; Unit.areaWeaponRange is a
    # separate native switch and returns willPower / 25 for areaWeaponId 0.
    area_range = _signed_int32(aim_range + attack_range)
    return ArchThunderRanges(
        attacker_unit_name=attacker_unit_name,
        will_power=will_power,
        aim_range=aim_range,
        attack_range=attack_range,
        aim_plus_attack_range=area_range,
    )


def arch_thunder_manhattan_distance(first: Position, second: Position) -> int:
    """Mirror the native _DLDistance helper used by Arch Thunder targeting."""
    if not isinstance(first, Position) or not isinstance(second, Position):
        raise ValueError("Arch Thunder positions must be Position records")
    x1 = _require_int32(first.x, "first.x")
    y1 = _require_int32(first.y, "first.y")
    x2 = _require_int32(second.x, "second.x")
    y2 = _require_int32(second.y, "second.y")

    dx = _signed_int32(x2 - x1)
    dy = _signed_int32(y2 - y1)
    if dx < 0:
        dx = _signed_int32(-dx)
    if dy < 0:
        dy = _signed_int32(-dy)
    return _signed_int32(dx + dy)


def select_arch_thunder_targets(
    state: RuntimeState,
    attacker_unit_name: str,
    aim_point: Position,
) -> ArchThunderTargetSelection:
    """Mirror GameStage.archThunderAttack's live-unit selection loop.

    The native method stores focusCell as the shared Arch Thunder aim point,
    then selects every live Unit except the attacker whose Manhattan distance
    from that point is <= archThunderAttackRange. It does not filter by faction.
    The returned order is the existing liveUnits order.
    """
    if not isinstance(aim_point, Position):
        raise ValueError("Arch Thunder aim point must be a Position record")
    ranges = arch_thunder_ranges(state, attacker_unit_name)
    targets: list[ArchThunderTarget] = []
    for unit_name in state.stage.live_units:
        if unit_name == attacker_unit_name:
            continue
        unit = state.units.get(unit_name)
        if unit is None:
            raise ValueError(f"live Unit {unit_name!r} is not loaded")
        if unit.cell_position is None:
            raise ValueError(f"live Unit {unit_name!r} has no resolved cell position")
        distance = arch_thunder_manhattan_distance(aim_point, unit.cell_position)
        if distance <= ranges.attack_range:
            targets.append(ArchThunderTarget(unit_name=unit_name, distance=distance))
    return ArchThunderTargetSelection(
        attacker_unit_name=attacker_unit_name,
        aim_point=aim_point,
        attack_range=ranges.attack_range,
        targets=tuple(targets),
    )


def arch_thunder_damage_power_for_distance(
    base_attack_power: int,
    distance: int,
    attack_range: int,
) -> int:
    """Mirror the Arch Thunder target-distance attenuation in Unit.weaponInfo:.

    For a selected target, native power is:
        basePower * (attackRange + 1 - distance) / (attackRange + 1)

    The multiply wraps as a signed 32-bit ARM word and __divsi3 truncates
    toward zero. GameStage.archThunderAttack only dispatches targets inside
    attackRange; out-of-range values are rejected rather than extrapolated.
    """
    power = _require_int32(base_attack_power, "base_attack_power")
    distance_value = _require_int32(distance, "distance")
    range_value = _require_int32(attack_range, "attack_range")
    if range_value < 0:
        raise ValueError("attack_range must be nonnegative")
    if distance_value < 0 or distance_value > range_value:
        raise ValueError("distance must be within the Arch Thunder attack range")
    denominator = range_value + 1
    numerator = _signed_int32(
        power * (denominator - distance_value)
    )
    return _trunc_div(numerator, denominator)
