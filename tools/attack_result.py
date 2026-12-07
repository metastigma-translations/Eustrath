"""Isolated native AttackResult adjustments recovered from ARMv7 code."""
from __future__ import annotations

from dataclasses import dataclass

from tools.runtime_state import AttackResult, Position, RuntimeState
from tools.combat_calculation import AttackCalculation, calculate_attack_with_weapon
from tools.pilot_info import find_pilot_info, pilot_pp_level
from tools.unit_info import find_unit_info_for_instance_name
from tools.validate_maps import FieldTypeGrid
from tools.unit_movement_stats import (
    active_pp_level,
    calculate_armor,
    calculate_max_energy,
    calculate_max_hp,
    is_mechanical_unit,
)
from tools.weapon_info import (
    OPTIMUS_TIANERX_WEAPONS,
    native_weapon_table_for_unit,
)


_INT32_MIN = -(1 << 31)
_INT32_MAX = (1 << 31) - 1


def _require_int32(value: int | None, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{label} must be a known integer")
    if not _INT32_MIN <= value <= _INT32_MAX:
        raise ValueError(f"{label} must fit a signed 32-bit native integer")
    return value


def _signed_int32(value: int) -> int:
    """Preserve native ARM signed 32-bit wraparound for the verified arithmetic."""
    value &= 0xFFFFFFFF
    return value - 0x100000000 if value & 0x80000000 else value


@dataclass(frozen=True)
class AttackResultAdjustment:
    defender_unit_name: str
    armor: int
    damage_before: int
    damage_after: int
    damage_delta: int
    hp_before: int
    hp_after: int
    destroyed: bool
    native_word_0x20: int


@dataclass(frozen=True)
class EventAttackDamageReport:
    """Native damage: argument branch for Unit.attackResultWithWeapon:againstUnit:damage:."""

    branch: str
    damage_argument: int | None
    forced_damage: int | None = None
    force_destroy_die_roll: int | None = None
    adjustment: AttackResultAdjustment | None = None


def adjust_attack_result_to_damage(
    state: RuntimeState,
    defender_unit_name: str,
    result: AttackResult,
    target_damage: int,
) -> AttackResultAdjustment:
    """Mirror Unit(Battle).adjustAttackResult:againstUnit:toDamage: (0x278d0).

    This changes a calculated AttackResult to a supplied positive-damage
    override. It does not mutate Unit.current_hp and does not resolve any
    hit/critical/counterattack logic.

    Native operations:
      delta = target_damage - result.damage
      result.damage = target_damage
      result.word_0x20 = target_damage + result.word_0x28 + defender.armor
      result.hp = result.hp - delta
      result.destroyed = (result.hp <= 0); clamp result.hp to zero if destroyed.

    All arithmetic is performed as signed 32-bit ARM integer arithmetic.
    """
    new_damage = _require_int32(target_damage, "target_damage")
    if new_damage <= 0:
        raise ValueError("the native damage-override caller only dispatches positive values")
    old_damage = _require_int32(result.damage, "AttackResult.damage")
    old_hp = _require_int32(result.hp, "AttackResult.hp")
    trailing_bonus = _require_int32(result.native_word_0x28, "AttackResult.native_word_0x28")

    armor = calculate_armor(state, defender_unit_name)
    armor = _require_int32(armor, f"{defender_unit_name}.armor")

    damage_delta = _signed_int32(new_damage - old_damage)
    adjusted_hp = _signed_int32(old_hp - damage_delta)
    native_word_0x20 = _signed_int32(_signed_int32(new_damage + trailing_bonus) + armor)
    destroyed = adjusted_hp <= 0
    final_hp = 0 if destroyed else adjusted_hp

    # Commit only after every input and derived value has been validated.
    result.damage = new_damage
    result.hp = final_hp
    result.destroyed = destroyed
    result.native_word_0x20 = native_word_0x20

    return AttackResultAdjustment(
        defender_unit_name=defender_unit_name,
        armor=armor,
        damage_before=old_damage,
        damage_after=new_damage,
        damage_delta=damage_delta,
        hp_before=old_hp,
        hp_after=final_hp,
        destroyed=destroyed,
        native_word_0x20=native_word_0x20,
    )


def apply_event_attack_damage_argument(
    state: RuntimeState,
    defender_unit_name: str,
    result: AttackResult,
    damage_argument: int | None,
    *,
    force_destroy_die_roll: int | None = None,
) -> EventAttackDamageReport:
    """Mirror the damage-object branches in Unit.attackResultWithWeapon:againstUnit:damage:.

    The scenario's historical $hit token is passed as the selector's damage:
    object. A positive integer replaces calculated damage; zero and negative
    values other than -1 leave the calculated result untouched. The -1
    sentinel requests forced destruction when the calculated result did not
    already destroy the target:
        forcedDamage = result.damage + result.hp + 200 + DLRollDice(100)

    The random die is injected for deterministic replay. It is not consumed
    when the result is already destroyed or when the argument selects no
    override branch. Only the result record is changed; live Unit HP/resources,
    event dispatch and the event-Battle lifecycle remain separate operations.
    """
    if damage_argument is None:
        return EventAttackDamageReport("calculated", None)

    damage_value = _require_int32(damage_argument, "event attack damage argument")
    if damage_value > 0:
        adjustment = adjust_attack_result_to_damage(
            state, defender_unit_name, result, damage_value
        )
        return EventAttackDamageReport(
            "positive_override", damage_value, adjustment=adjustment
        )

    if damage_value == -1:
        if not isinstance(result.destroyed, bool):
            raise ValueError("AttackResult.destroyed must be known for the -1 damage sentinel")
        if result.destroyed:
            return EventAttackDamageReport("already_destroyed", damage_value)
        die_roll = _require_int32(
            force_destroy_die_roll, "DLRollDice(100) force-destroy die roll"
        )
        if not 0 <= die_roll < 100:
            raise ValueError("DLRollDice(100) force-destroy die roll must be in 0..99")
        base_damage = _require_int32(result.damage, "AttackResult.damage")
        base_hp = _require_int32(result.hp, "AttackResult.hp")
        forced_damage = _signed_int32(
            _signed_int32(base_damage + base_hp) + 200 + die_roll
        )
        if forced_damage <= 0:
            raise ValueError("native -1 force-damage expression did not produce positive damage")
        adjustment = adjust_attack_result_to_damage(
            state, defender_unit_name, result, forced_damage
        )
        return EventAttackDamageReport(
            "force_destroy",
            damage_value,
            forced_damage=forced_damage,
            force_destroy_die_roll=die_roll,
            adjustment=adjustment,
        )

    # Zero and all other negative values bypass both native adjustment paths.
    return EventAttackDamageReport("calculated", damage_value)


def _trunc_div(value: int, divisor: int) -> int:
    """Signed integer division rounded toward zero, as on ARM."""
    magnitude = abs(value) // divisor
    return -magnitude if value < 0 else magnitude


def adjusted_hp(state: RuntimeState, unit_name: str, delta: int) -> int:
    """Mirror Unit.adjustedHP: (ARMv7 0x10650).

    The getter returns min(maxHP, max(minHP, currentHP + delta)); it does not
    mutate Unit.current_hp. The addition uses native signed 32-bit arithmetic.
    """
    unit = state.units.get(unit_name)
    if unit is None:
        raise ValueError(f"unit {unit_name!r} is not loaded")
    current_hp = _require_int32(unit.current_hp, f"{unit_name}.current_hp")
    minimum_hp = _require_int32(unit.min_hp, f"{unit_name}.min_hp")
    hp_delta = _require_int32(delta, "HP delta")
    maximum_hp = _require_int32(calculate_max_hp(state, unit_name), f"{unit_name}.max_hp")
    adjusted = _signed_int32(current_hp + hp_delta)
    return min(maximum_hp, max(minimum_hp, adjusted))


def _effective_wave_power(state: RuntimeState, unit_name: str) -> int:
    unit = state.units.get(unit_name)
    if unit is None:
        raise ValueError(f"unit {unit_name!r} is not loaded")
    if unit.pilot_name is None:
        return 0  # Objective-C nil messaging returns zero for these getters.
    pilot = state.pilots.get(unit.pilot_name)
    if pilot is None:
        raise ValueError(
            f"unit {unit_name!r} references unloaded pilot {unit.pilot_name!r}"
        )
    wave_power = _require_int32(
        pilot.ability.wave_power, f"{pilot.name}.ability.wave_power"
    )
    will_power = _require_int32(pilot.will_power, f"{pilot.name}.will_power")
    # Pilot.effectiveWavePower = PilotInfo.wavePower + Pilot.willPower.
    return _signed_int32(wave_power + will_power)


def _pilot_min_critical(state: RuntimeState, unit_name: str) -> int:
    unit = state.units.get(unit_name)
    if unit is None:
        raise ValueError(f"unit {unit_name!r} is not loaded")
    if unit.pilot_name is None:
        return 0
    pilot = state.pilots.get(unit.pilot_name)
    if pilot is None:
        raise ValueError(
            f"unit {unit_name!r} references unloaded pilot {unit.pilot_name!r}"
        )
    return _require_int32(
        pilot.ability.min_critical, f"{pilot.name}.ability.min_critical"
    )


def _native_weapon(state: RuntimeState, unit_name: str, weapon_index: int):
    if isinstance(weapon_index, bool) or not isinstance(weapon_index, int):
        raise ValueError("weapon index must be an integer")
    unit = state.units.get(unit_name)
    if unit is None:
        raise ValueError(f"unit {unit_name!r} is not loaded")
    try:
        table = native_weapon_table_for_unit(unit, require_exact_count=False)
    except ValueError as exc:
        raise ValueError(
            f"unit {unit_name!r} has no initialized native WeaponInfo table"
        ) from exc
    if not 0 <= weapon_index < unit.num_weapons:
        raise ValueError(
            f"weapon index {weapon_index} is outside native range 0..{unit.num_weapons - 1}"
        )
    return table[weapon_index]


# Kept as a private compatibility alias for callers from earlier checkpoints.
_optimus_weapon = _native_weapon


@dataclass(frozen=True)
class CriticalRoll:
    attacker_unit_name: str
    defender_unit_name: str
    weapon_index: int
    critical_ratio: int
    die_roll: int
    critical: bool


def critical_ratio_with_weapon(
    state: RuntimeState,
    attacker_unit_name: str,
    defender_unit_name: str,
    weapon_index: int,
) -> int:
    """Mirror Unit(Battle).criticalRatioWithWeapon:againstUnit: (0x28c38).

    The method reads the attacker's selected native WeaponInfo +0x14, adds
    the quartered effective-wave-power difference, then clamps the result to
    [attacker Pilot.minCritical, 25]. The two successive signed divisions by
    two in ARM both round toward zero. Static records are available for all
    43 UnitInfo IDs.
    """
    weapon = _optimus_weapon(state, attacker_unit_name, weapon_index)
    attacker_wave = _effective_wave_power(state, attacker_unit_name)
    defender_wave = _effective_wave_power(state, defender_unit_name)
    wave_delta = _signed_int32(attacker_wave - defender_wave)
    half_delta = _trunc_div(wave_delta, 2)
    quarter_delta = _trunc_div(half_delta, 2)
    raw_ratio = _signed_int32(weapon.critical_modifier_at_0x14 + quarter_delta)
    upper_clamped = min(25, raw_ratio)
    return max(_pilot_min_critical(state, attacker_unit_name), upper_clamped)


def roll_critical_with_weapon(
    state: RuntimeState,
    attacker_unit_name: str,
    defender_unit_name: str,
    weapon_index: int,
    die_roll: int,
) -> CriticalRoll:
    """Deterministic form of Unit(Battle).rollCriticalWithWeapon:againstUnit:.

    Native DLRollDice(100) is arc4random() % 100, hence the injected roll must
    be in [0, 99]. A critical occurs strictly when criticalRatio > die_roll.
    """
    if isinstance(die_roll, bool) or not isinstance(die_roll, int) or not 0 <= die_roll < 100:
        raise ValueError("native critical die roll must be an integer in 0..99")
    ratio = critical_ratio_with_weapon(
        state, attacker_unit_name, defender_unit_name, weapon_index
    )
    return CriticalRoll(
        attacker_unit_name=attacker_unit_name,
        defender_unit_name=defender_unit_name,
        weapon_index=weapon_index,
        critical_ratio=ratio,
        die_roll=die_roll,
        critical=ratio > die_roll,
    )


def attack_result_against_unit(
    state: RuntimeState,
    attacker_unit_name: str,
    defender_unit_name: str,
    calculation: AttackCalculation,
    die_roll: int,
) -> AttackResult:
    """Mirror Unit(Battle).attackResultAgainstUnit:withWeapon:calculation:.

    Native caller semantics: this method is reached only after the separate
    hit-chance roll has succeeded. It rolls critical independently, selects
    the normal or critical damage channel, calls defender Unit.adjustedHP:
    with the negative selected damage, and creates a 0x30-byte AttackResult.

    The seven AttackCalculation words are first copied to AttackResult
    offsets +0x14..+0x2c. The selected pre-mitigation damage word is then
    written to +0x20. A deterministic die_roll is injected for reproducible
    tests; this method does not perform the hit roll or mutate live Unit HP.
    """
    if not isinstance(calculation, AttackCalculation):
        raise ValueError("calculation must be a native AttackCalculation value")
    if calculation.attacker_unit_name != attacker_unit_name:
        raise ValueError("AttackCalculation attacker does not match the requested attacker")
    if calculation.defender_unit_name != defender_unit_name:
        raise ValueError("AttackCalculation defender does not match the requested defender")
    _native_weapon(state, attacker_unit_name, calculation.weapon_index)
    for field_name in (
        "normal_damage",
        "critical_damage",
        "hit_chance",
        "native_word_0x0c",
        "native_word_0x10",
        "effective_barrier",
        "weapon_flag_0x3c",
    ):
        _require_int32(getattr(calculation, field_name), f"AttackCalculation.{field_name}")

    critical_roll = roll_critical_with_weapon(
        state,
        attacker_unit_name,
        defender_unit_name,
        calculation.weapon_index,
        die_roll,
    )
    selected_damage = (
        calculation.critical_damage
        if critical_roll.critical
        else calculation.normal_damage
    )
    selected_pre_mitigation = (
        calculation.native_word_0x10
        if critical_roll.critical
        else calculation.native_word_0x0c
    )
    selected_damage = _require_int32(selected_damage, "selected AttackCalculation damage")
    selected_pre_mitigation = _require_int32(
        selected_pre_mitigation, "selected pre-mitigation damage"
    )
    result_hp = adjusted_hp(state, defender_unit_name, -selected_damage)
    result_hp = _require_int32(result_hp, "AttackResult.hp")

    return AttackResult(
        damage=selected_damage,
        hp=result_hp,
        # Native result is zeroed before calculation; battle finish code fills
        # experience/level later.
        experience=0,
        level=0,
        hit=True,
        critical=critical_roll.critical,
        destroyed=result_hp <= 0,
        native_word_0x14=calculation.normal_damage,
        native_word_0x18=calculation.critical_damage,
        native_word_0x1c=calculation.hit_chance,
        native_word_0x20=selected_pre_mitigation,
        native_word_0x24=calculation.native_word_0x10,
        native_word_0x28=calculation.effective_barrier,
        native_word_0x2c=calculation.weapon_flag_0x3c,
    )



@dataclass(frozen=True)
class AttackHitRoll:
    hit_chance: int
    die_roll: int
    hit: bool


@dataclass(frozen=True)
class AttackExperienceAward:
    attacker_unit_name: str
    defender_unit_name: str
    attacker_level: int
    defender_level: int
    defender_unit_exp: int
    defender_pilot_exp: int
    raw_experience: int
    awarded_experience: int
    destroyed: bool


def roll_attack_hit(calculation: AttackCalculation, die_roll: int) -> AttackHitRoll:
    """Mirror the hit gate in Unit(Battle).attackResultWithWeapon:againstUnit:counterWeapon:.

    DLRollDice(100) yields 0..99. The native branch is a miss when
    dieRoll >= AttackCalculation.accuracy, so a hit requires strict <.
    This gate is separate from the critical roll inside
    attackResultAgainstUnit:withWeapon:calculation:.
    """
    if not isinstance(calculation, AttackCalculation):
        raise ValueError("calculation must be a native AttackCalculation value")
    chance = _require_int32(calculation.hit_chance, "AttackCalculation.hit_chance")
    if not 0 <= chance <= 100:
        raise ValueError("native hit chance must be in 0..100")
    if (
        isinstance(die_roll, bool)
        or not isinstance(die_roll, int)
        or not 0 <= die_roll < 100
    ):
        raise ValueError("native hit die roll must be an integer in 0..99")
    return AttackHitRoll(
        hit_chance=chance,
        die_roll=die_roll,
        hit=die_roll < chance,
    )


def _pilot_combat_progress_by_name(
    state: RuntimeState,
    pilot_name: str | None,
) -> tuple[int, int, int]:
    """Return (level, experience, pilotExp); nil Pilot messaging yields zeroes."""
    if pilot_name is None:
        return 0, 0, 0
    pilot = state.pilots.get(pilot_name)
    if pilot is None:
        raise ValueError(f"pilot {pilot_name!r} is not loaded")

    info = find_pilot_info(pilot.template_name or pilot.name)
    if info is not None and pilot.pilot_id is not None and pilot.pilot_id != info.pilot_id:
        raise ValueError(f"pilot {pilot.name!r} template and pilotId disagree")

    level = pilot.level
    experience = pilot.experience
    pilot_exp = pilot.ability.pilot_exp
    if info is not None:
        if level is None:
            level = 0
        if experience is None:
            experience = 0
        if pilot_exp is None:
            pilot_exp = info.ability.pilot_exp

    return (
        _require_int32(level, f"{pilot.name}.level"),
        _require_int32(experience, f"{pilot.name}.experience"),
        _require_int32(pilot_exp, f"{pilot.name}.ability.pilot_exp"),
    )


def _pilot_combat_progress(
    state: RuntimeState,
    unit_name: str,
) -> tuple[int, int, int]:
    unit = state.units.get(unit_name)
    if unit is None:
        raise ValueError(f"unit {unit_name!r} is not loaded")
    return _pilot_combat_progress_by_name(state, unit.pilot_name)


def _pp6_adjusted_experience_gain(
    state: RuntimeState,
    pilot_name: str,
    base_gain: int,
) -> int:
    """Mirror Pilot.addExperience:/levelAfterExperience: PP6 scaling."""
    gain = _require_int32(base_gain, "experience_gain")
    pp6 = _require_int32(
        active_pp_level(state, pilot_name, 6),
        f"{pilot_name}.activePPLevel:6",
    )
    product = _signed_int32(gain * pp6)
    return _signed_int32(gain + _trunc_div(product, 2))


def pilot_level_after_experience(
    state: RuntimeState,
    pilot_name: str | None,
    experience_gain: int,
) -> int:
    """Mirror Pilot.levelAfterExperience: (ARMv7 0xc24c).

    The getter scales the supplied gain by activePPLevel:6:
      adjustedGain = gain + trunc(gain * activePPLevel:6 / 2)
    It then returns min(100, level + trunc((currentExp + adjustedGain)/1000)).
    It does not mutate Pilot.level or Pilot.experience. Sending the message
    to a nil Pilot follows Objective-C nil behavior and returns zero.
    """
    if pilot_name is None:
        return 0
    level, current_experience, _pilot_exp = _pilot_combat_progress_by_name(
        state, pilot_name
    )
    adjusted_gain = _pp6_adjusted_experience_gain(
        state, pilot_name, experience_gain
    )
    total_experience = _signed_int32(current_experience + adjusted_gain)
    level_delta = _trunc_div(total_experience, 1000)
    projected_level = _signed_int32(level + level_delta)
    return min(100, projected_level)


def calculate_attack_experience_award(
    state: RuntimeState,
    attacker_unit_name: str,
    defender_unit_name: str,
    result: AttackResult,
) -> AttackExperienceAward:
    """Mirror the experience branch after the hit result in attackResultWithWeapon:.

    The target's native Unit.unitExp is UnitInfo's signed int at +0x28.
    Its mounted Pilot.pilotExp is PilotAbility's signed short at +0x10.

    If defenderLevel >= attackerLevel:
      raw = unitExp + trunc((defenderLevel - attackerLevel + 2) * pilotExp / 3)
    Otherwise:
      raw = trunc((unitExp + pilotExp) / (1 + attackerLevel - defenderLevel))

    A surviving defender divides that value by five; a destroyed defender
    awards the full value. The final award is max(10, value).
    """
    if result.hit is not True:
        raise ValueError("native experience calculation is reached only after a hit")
    if not isinstance(result.destroyed, bool):
        raise ValueError("AttackResult.destroyed must be known")

    attacker_level, _attacker_experience, _attacker_pilot_exp = _pilot_combat_progress(
        state, attacker_unit_name
    )
    defender_level, _defender_experience, defender_pilot_exp = _pilot_combat_progress(
        state, defender_unit_name
    )
    defender = state.units.get(defender_unit_name)
    if defender is None:
        raise ValueError(f"defender unit {defender_unit_name!r} is not loaded")
    info = find_unit_info_for_instance_name(defender.unit_info_name or defender.name)
    if info is None:
        raise ValueError(
            f"defender unit {defender_unit_name!r} has no resolved native UnitInfo"
        )
    defender_unit_exp = _require_int32(info.auxiliary_0, "defender Unit.unitExp")

    level_delta = _signed_int32(defender_level - attacker_level)
    if level_delta >= 0:
        multiplier = _signed_int32(level_delta + 2)
        product = _signed_int32(multiplier * defender_pilot_exp)
        scaled_pilot_exp = _trunc_div(product, 3)
        raw_experience = _signed_int32(defender_unit_exp + scaled_pilot_exp)
    else:
        divisor = _signed_int32(1 - level_delta)
        if divisor <= 0:
            raise ValueError("native experience divisor is outside its positive range")
        total = _signed_int32(defender_unit_exp + defender_pilot_exp)
        raw_experience = _trunc_div(total, divisor)

    award_before_floor = (
        raw_experience
        if result.destroyed
        else _trunc_div(raw_experience, 5)
    )
    awarded_experience = max(10, award_before_floor)
    return AttackExperienceAward(
        attacker_unit_name=attacker_unit_name,
        defender_unit_name=defender_unit_name,
        attacker_level=attacker_level,
        defender_level=defender_level,
        defender_unit_exp=defender_unit_exp,
        defender_pilot_exp=defender_pilot_exp,
        raw_experience=raw_experience,
        awarded_experience=awarded_experience,
        destroyed=result.destroyed,
    )


def attack_result_with_weapon(
    state: RuntimeState,
    attacker_unit_name: str,
    defender_unit_name: str,
    weapon_index: int,
    field_grid: FieldTypeGrid,
    *,
    hit_die_roll: int,
    critical_die_roll: int | None = None,
    counter_weapon: int = -1,
    aim_point: Position | None = None,
) -> AttackResult:
    """Mirror the verified ordinary path of attackResultWithWeapon:againstUnit:counterWeapon:.

    The method builds AttackCalculation, rolls DLRollDice(100) against its
    accuracy field, and branches. A miss returns the zeroed top-level fields
    while retaining the seven calculated subfields. A hit calls the separate
    AttackResult consumer, then applies the native target-dependent EXP award
    and Pilot.levelAfterExperience: projection.

    Hit and critical rolls are injected for deterministic testing. The
    counterWeapon argument is passed through as a signed native value:
    -2/-3 apply their recovered hit/damage modifiers, -1 is the no-counter
    sentinel, and a nonnegative value is the defender's selected weapon slot
    (which separately enables Battle.showBattleScene's reverse attack). Other
    values follow the native unmodified calculation branch. It supports the
    five ordinary Tianerx Optimus weapons and Arch Thunder when the native
    class-global aim point is known; Arch Thunder's dedicated wrapper uses -1.
    It does not mutate Unit HP, Unit ammo/EN, Pilot
    experience/level, or stage kill-event queues.
    """
    if (
        isinstance(counter_weapon, bool)
        or not isinstance(counter_weapon, int)
        or not -(1 << 31) <= counter_weapon <= (1 << 31) - 1
    ):
        raise ValueError("counterWeapon must be a signed 32-bit native integer")
    calculation = calculate_attack_with_weapon(
        state,
        attacker_unit_name,
        defender_unit_name,
        weapon_index,
        field_grid,
        counter_weapon=counter_weapon,
        aim_point=aim_point,
    )
    hit_roll = roll_attack_hit(calculation, hit_die_roll)
    copied_tail = dict(
        native_word_0x14=calculation.normal_damage,
        native_word_0x18=calculation.critical_damage,
        native_word_0x1c=calculation.hit_chance,
        native_word_0x20=calculation.native_word_0x0c,
        native_word_0x24=calculation.native_word_0x10,
        native_word_0x28=calculation.effective_barrier,
        native_word_0x2c=calculation.weapon_flag_0x3c,
    )
    if not hit_roll.hit:
        return AttackResult(
            damage=0,
            hp=0,
            experience=0,
            level=0,
            hit=False,
            critical=False,
            destroyed=False,
            **copied_tail,
        )
    if critical_die_roll is None:
        raise ValueError("critical_die_roll is required after a successful hit")
    result = attack_result_against_unit(
        state,
        attacker_unit_name,
        defender_unit_name,
        calculation,
        critical_die_roll,
    )
    award = calculate_attack_experience_award(
        state, attacker_unit_name, defender_unit_name, result
    )
    attacker = state.units[attacker_unit_name]
    result.experience = award.awarded_experience
    result.level = pilot_level_after_experience(
        state, attacker.pilot_name, award.awarded_experience
    )
    return result



def area_attack_result_with_weapon(
    state: RuntimeState,
    attacker_unit_name: str,
    defender_unit_name: str,
    weapon_index: int,
    field_grid: FieldTypeGrid,
    *,
    hit_die_roll: int,
    critical_die_roll: int | None = None,
    aim_point: Position | None = None,
) -> AttackResult:
    """Mirror Unit(Battle).areaAttackResultWithWeapon:againstUnit: (0x2885c).

    Native wrapper forwards the supplied WeaponInfo/index and target to
    attackResultWithWeapon:againstUnit:counterWeapon: with counterWeapon=-1.
    Static data and dynamic copies now cover all native area IDs 0..7. The
    active-turn AI generic caller uses this same wrapper for IDs1..6; the
    scripted generic event path uses attack_result_with_weapon directly.
    """
    if isinstance(weapon_index, bool) or not isinstance(weapon_index, int):
        raise ValueError("area weapon index must be an integer")
    attacker = state.units.get(attacker_unit_name)
    if attacker is None:
        raise ValueError(f"area attacker {attacker_unit_name!r} is not loaded")
    try:
        table = native_weapon_table_for_unit(attacker, require_exact_count=False)
    except ValueError as exc:
        raise ValueError(
            f"area attacker {attacker_unit_name!r} has no initialized native WeaponInfo table"
        ) from exc
    if not 0 <= weapon_index < attacker.num_weapons:
        raise ValueError(
            f"area weapon index {weapon_index} is outside native range "
            f"0..{attacker.num_weapons - 1}"
        )
    weapon = table[weapon_index]
    if weapon.values[1] != 0:
        raise ValueError(
            f"WeaponInfo index {weapon_index} is not a native area-weapon record"
        )
    area_weapon_id = _require_int32(
        weapon.values[2], f"{weapon.name}.areaWeaponId"
    )
    if not 0 <= area_weapon_id <= 7:
        raise ValueError(
            f"areaWeaponId {area_weapon_id} is outside native shape switch 0..7"
        )
    if area_weapon_id == 0 and not isinstance(
        aim_point if aim_point is not None else state.arch_thunder_aim_point,
        Position,
    ):
        raise ValueError("Arch Thunder requires its class-global aim point")

    return attack_result_with_weapon(
        state,
        attacker_unit_name,
        defender_unit_name,
        weapon_index,
        field_grid,
        hit_die_roll=hit_die_roll,
        critical_die_roll=critical_die_roll,
        counter_weapon=-1,
        aim_point=aim_point,
    )


@dataclass(frozen=True)
class AttackResultApplication:
    """Observed effects of Battle.applyAttackResult:by:target:."""

    attacker_unit_name: str
    defender_unit_name: str
    defender_hp_before: int
    defender_hp_after: int
    attacker_pilot_name: str | None
    pilot_experience_before: int | None
    pilot_experience_after: int | None
    pilot_level_before: int | None
    pilot_level_after: int | None
    result_experience_before: int
    result_experience_after: int
    result_level_after: int
    kill_count_before: int | None
    kill_count_after: int | None
    pilot_levelled_up: bool


def _pilot_attached_unit(
    state: RuntimeState,
    pilot_name: str,
):
    pilot = state.pilots.get(pilot_name)
    if pilot is None:
        raise ValueError(f"pilot {pilot_name!r} is not loaded")
    if pilot.unit_name is not None:
        unit = state.units.get(pilot.unit_name)
        if unit is None:
            raise ValueError(
                f"pilot {pilot_name!r} references unloaded Unit {pilot.unit_name!r}"
            )
        return unit
    matches = [
        unit
        for unit in state.units.values()
        if unit.pilot_name == pilot_name or unit.passenger_name == pilot_name
    ]
    if len(matches) > 1:
        raise ValueError(
            f"pilot {pilot_name!r} is attached to multiple Units in runtime state"
        )
    return matches[0] if matches else None


def apply_attack_result(
    state: RuntimeState,
    attacker_unit_name: str,
    defender_unit_name: str,
    result: AttackResult,
) -> AttackResultApplication:
    """Mirror Battle.applyAttackResult:by:target: (ARMv7 0x27d90).

    Native order:
    1. Target Unit.adjustHP: receives -AttackResult.damage and commits currentHP.
    2. Attacker Unit.pilot receives addExperience: with the address of
       AttackResult.experience. Pilot.addExperience: mutates that word using
       activePPLevel:6, adds it to Pilot.experience, and on >=1000 EXP calls
       setLevel:clearExp:NO. Its return value replaces AttackResult.level.
    3. If AttackResult.destroyed is true, the attacker Pilot's kill count is
       incremented.

    setLevel:clearExp: caps actual Pilot.level at 99, recalculates all fifteen
    PP levels through _pilotPPLevel, and refills the mounted Unit's HP/EN only
    when those resources were full before the level transition. A nil attacker
    Pilot follows Objective-C nil messaging: EXP stays unchanged, level is set
    to zero by Battle, and kill-count increment is a no-op.

    This method intentionally stops before Battle's later kill/event and
    counterattack orchestration.
    """
    attacker = state.units.get(attacker_unit_name)
    if attacker is None:
        raise ValueError(f"attacker unit {attacker_unit_name!r} is not loaded")
    defender = state.units.get(defender_unit_name)
    if defender is None:
        raise ValueError(f"defender unit {defender_unit_name!r} is not loaded")
    if not isinstance(result.destroyed, bool):
        raise ValueError("AttackResult.destroyed must be known")

    damage = _require_int32(result.damage, "AttackResult.damage")
    experience_before = _require_int32(
        result.experience, "AttackResult.experience"
    )
    hp_before = _require_int32(defender.current_hp, f"{defender_unit_name}.current_hp")
    hp_after = adjusted_hp(
        state, defender_unit_name, _signed_int32(-damage)
    )
    hp_after = _require_int32(hp_after, "adjusted target currentHP")

    pilot_name = attacker.pilot_name
    pilot_experience_before = None
    pilot_experience_after = None
    pilot_level_before = None
    pilot_level_after = None
    kill_count_before = None
    kill_count_after = None
    result_experience_after = experience_before
    result_level_after = 0
    levelled_up = False
    level_set_called = False
    pp_levels_after = None
    attached_unit = None
    attached_hp_after = None
    attached_energy_after = None
    pilot_id = None

    if pilot_name is not None:
        pilot = state.pilots.get(pilot_name)
        if pilot is None:
            raise ValueError(
                f"attacker unit {attacker_unit_name!r} references unloaded pilot {pilot_name!r}"
            )
        pilot_info = find_pilot_info(pilot.template_name or pilot.name)
        if pilot_info is None:
            raise ValueError(
                f"pilot {pilot_name!r} has no resolved native PilotInfo"
            )
        if pilot.pilot_id is not None and pilot.pilot_id != pilot_info.pilot_id:
            raise ValueError(
                f"pilot {pilot_name!r} template and pilotId disagree"
            )
        pilot_id = pilot_info.pilot_id
        pilot_level_before, pilot_experience_before, _pilot_exp = (
            _pilot_combat_progress_by_name(state, pilot_name)
        )
        result_experience_after = _pp6_adjusted_experience_gain(
            state, pilot_name, experience_before
        )
        total_experience = _signed_int32(
            pilot_experience_before + result_experience_after
        )

        pilot_level_after = pilot_level_before
        pilot_experience_after = total_experience
        if total_experience >= 1000:
            level_set_called = True
            level_delta = _trunc_div(total_experience, 1000)
            proposed_level = _signed_int32(pilot_level_before + level_delta)
            pilot_level_after = min(99, proposed_level)
            pilot_experience_after = _signed_int32(
                total_experience - _signed_int32(level_delta * 1000)
            )
            levelled_up = pilot_level_after != pilot_level_before

            attached_unit = _pilot_attached_unit(state, pilot_name)
            if attached_unit is not None:
                if attached_unit.current_hp is None:
                    raise ValueError(
                        f"Unit {attached_unit.name!r} current HP is unknown during Pilot level transition"
                    )
                if attached_unit.current_energy is None:
                    raise ValueError(
                        f"Unit {attached_unit.name!r} current energy is unknown during Pilot level transition"
                    )
                hp_max_before = _require_int32(
                    calculate_max_hp(state, attached_unit.name),
                    f"{attached_unit.name}.maxHP before Pilot level transition",
                )
                energy_max_before = _require_int32(
                    calculate_max_energy(state, attached_unit.name),
                    f"{attached_unit.name}.maxEnergy before Pilot level transition",
                )
                was_full_hp = attached_unit.current_hp == hp_max_before
                was_full_energy = attached_unit.current_energy == energy_max_before
                hp_increase = 0
                energy_increase = 0
                # Unit.maxHP/maxEnergy read the primary Unit.pilot only;
                # a passenger Pilot level transition does not alter these
                # Unit getters, though the native setter still calls fillHP/
                # fillEnergy when their pre-transition full checks are true.
                if attached_unit.pilot_name == pilot_name:
                    hp_increase = (30 if is_mechanical_unit(state, attached_unit.name) else 10) * (
                        pilot_level_after - pilot_level_before
                    )
                    energy_increase = pilot_level_after - pilot_level_before
                hp_max_after = _require_int32(
                    _signed_int32(hp_max_before + hp_increase),
                    f"{attached_unit.name}.maxHP after Pilot level transition",
                )
                energy_max_after = _require_int32(
                    _signed_int32(energy_max_before + energy_increase),
                    f"{attached_unit.name}.maxEnergy after Pilot level transition",
                )
                attached_hp_after = (
                    hp_max_after if was_full_hp else attached_unit.current_hp
                )
                attached_energy_after = (
                    energy_max_after if was_full_energy else attached_unit.current_energy
                )

            pp_levels_after = tuple(
                pilot_pp_level(pilot_id, index, pilot_level_after)
                for index in range(15)
            )
            kill_count_before = pilot.kill_count
            if result.destroyed:
                kill_count_base = 0 if pilot.kill_count is None else _require_int32(
                    pilot.kill_count, f"{pilot_name}.kill_count"
                )
                kill_count_after = _signed_int32(kill_count_base + 1)
            else:
                kill_count_after = pilot.kill_count

        else:
            kill_count_before = pilot.kill_count
            kill_count_after = (
                _signed_int32((0 if pilot.kill_count is None else _require_int32(
                    pilot.kill_count, f"{pilot_name}.kill_count"
                )) + 1)
                if result.destroyed
                else pilot.kill_count
            )

    # Commit only after every required native input has been validated.
    defender.current_hp = hp_after
    result.experience = result_experience_after
    result.level = result_level_after

    if pilot_name is not None:
        pilot = state.pilots[pilot_name]
        pilot.experience = pilot_experience_after
        if level_set_called:
            pilot.level = pilot_level_after
            pilot.pp_levels = pp_levels_after
            if attached_unit is not None:
                attached_unit.current_hp = attached_hp_after
                attached_unit.current_energy = attached_energy_after
        if result.destroyed:
            pilot.kill_count = kill_count_after

        # Native addExperience: returns zero when total EXP is below 1000;
        # after a level transition, setLevel:clearExp:NO returns the
        # clamped current Pilot.level.
        result_level_after = pilot.level if level_set_called else 0
        result.level = result_level_after

    return AttackResultApplication(
        attacker_unit_name=attacker_unit_name,
        defender_unit_name=defender_unit_name,
        defender_hp_before=hp_before,
        defender_hp_after=hp_after,
        attacker_pilot_name=pilot_name,
        pilot_experience_before=pilot_experience_before,
        pilot_experience_after=pilot_experience_after,
        pilot_level_before=pilot_level_before,
        pilot_level_after=pilot.level if pilot_name is not None else None,
        result_experience_before=experience_before,
        result_experience_after=result.experience,
        result_level_after=result.level,
        kill_count_before=kill_count_before,
        kill_count_after=(
            state.pilots[pilot_name].kill_count if pilot_name is not None else None
        ),
        pilot_levelled_up=levelled_up,
    )


@dataclass(frozen=True)
class PilotExperienceApplication:
    """State changes from one native Pilot.addExperience: call."""

    pilot_name: str | None
    gain_before_pp6: int
    gain_after_pp6: int
    experience_before: int | None
    experience_after: int | None
    level_before: int | None
    level_after: int | None
    levelled_up: bool
    attached_unit_name: str | None
    attached_hp_after: int | None
    attached_energy_after: int | None


@dataclass(frozen=True)
class PilotExperiencePlan:
    """Prevalidated Pilot.addExperience: changes, committed at native call order."""

    application: PilotExperienceApplication
    pilot_name: str | None
    expected_experience: int | None
    expected_level: int | None
    pilot_experience_after: int | None
    pilot_level_after: int | None
    set_level_called: bool
    pp_levels_after: tuple[int, ...] | None


def prepare_pilot_experience_gain(
    state: RuntimeState,
    pilot_name: str | None,
    experience_gain: int,
) -> PilotExperiencePlan:
    """Preflight Pilot.addExperience: without changing Pilot or attached Unit.

    Uses the same activePPLevel:6 scaling, signed 32-bit arithmetic,
    1000-EXP threshold, level cap, PP-level recalculation and full HP/EN
    refill calculations as Battle.applyAttackResult:by:target:.
    """
    gain = _require_int32(experience_gain, "Pilot.addExperience gain")
    if pilot_name is None:
        application = PilotExperienceApplication(
            None, gain, gain, None, None, None, None, False, None, None, None
        )
        return PilotExperiencePlan(
            application, None, None, None, None, None, False, None
        )
    if not isinstance(pilot_name, str) or not pilot_name:
        raise ValueError("Pilot.addExperience target name is invalid")
    pilot = state.pilots.get(pilot_name)
    if pilot is None:
        raise ValueError(f"Pilot {pilot_name!r} is not loaded")
    pilot_info = find_pilot_info(pilot.template_name or pilot.name)
    if pilot_info is None:
        raise ValueError(f"Pilot {pilot_name!r} has no resolved native PilotInfo")
    if pilot.pilot_id is not None and pilot.pilot_id != pilot_info.pilot_id:
        raise ValueError(f"Pilot {pilot_name!r} template and pilotId disagree")

    level_before, experience_before, _pilot_exp = _pilot_combat_progress_by_name(
        state, pilot_name
    )
    gain_after_pp6 = _pp6_adjusted_experience_gain(
        state, pilot_name, gain
    )
    total_experience = _signed_int32(experience_before + gain_after_pp6)
    experience_after = total_experience
    level_after = level_before
    set_level_called = total_experience >= 1000
    pp_levels_after = None
    attached_unit = None
    attached_hp_after = None
    attached_energy_after = None
    levelled_up = False

    if set_level_called:
        level_delta = _trunc_div(total_experience, 1000)
        level_after = min(99, _signed_int32(level_before + level_delta))
        experience_after = _signed_int32(
            total_experience - _signed_int32(level_delta * 1000)
        )
        levelled_up = level_after != level_before
        attached_unit = _pilot_attached_unit(state, pilot_name)
        if attached_unit is not None:
            if attached_unit.current_hp is None:
                raise ValueError(
                    f"Unit {attached_unit.name!r} current HP is unknown during Pilot level transition"
                )
            if attached_unit.current_energy is None:
                raise ValueError(
                    f"Unit {attached_unit.name!r} current energy is unknown during Pilot level transition"
                )
            hp_max_before = _require_int32(
                calculate_max_hp(state, attached_unit.name),
                f"{attached_unit.name}.maxHP before Pilot level transition",
            )
            energy_max_before = _require_int32(
                calculate_max_energy(state, attached_unit.name),
                f"{attached_unit.name}.maxEnergy before Pilot level transition",
            )
            was_full_hp = attached_unit.current_hp == hp_max_before
            was_full_energy = attached_unit.current_energy == energy_max_before
            hp_increase = 0
            energy_increase = 0
            if attached_unit.pilot_name == pilot_name:
                level_change = level_after - level_before
                hp_increase = (
                    30 if is_mechanical_unit(state, attached_unit.name) else 10
                ) * level_change
                energy_increase = level_change
            hp_max_after = _require_int32(
                _signed_int32(hp_max_before + hp_increase),
                f"{attached_unit.name}.maxHP after Pilot level transition",
            )
            energy_max_after = _require_int32(
                _signed_int32(energy_max_before + energy_increase),
                f"{attached_unit.name}.maxEnergy after Pilot level transition",
            )
            attached_hp_after = (
                hp_max_after if was_full_hp else attached_unit.current_hp
            )
            attached_energy_after = (
                energy_max_after if was_full_energy else attached_unit.current_energy
            )

        pp_levels_after = tuple(
            pilot_pp_level(pilot_info.pilot_id, index, level_after)
            for index in range(15)
        )

    application = PilotExperienceApplication(
        pilot_name=pilot_name,
        gain_before_pp6=gain,
        gain_after_pp6=gain_after_pp6,
        experience_before=experience_before,
        experience_after=experience_after,
        level_before=level_before,
        level_after=level_after,
        levelled_up=levelled_up,
        attached_unit_name=attached_unit.name if attached_unit is not None else None,
        attached_hp_after=attached_hp_after,
        attached_energy_after=attached_energy_after,
    )
    return PilotExperiencePlan(
        application=application,
        pilot_name=pilot_name,
        expected_experience=pilot.experience,
        expected_level=pilot.level,
        pilot_experience_after=experience_after,
        pilot_level_after=level_after if set_level_called else pilot.level,
        set_level_called=set_level_called,
        pp_levels_after=pp_levels_after,
    )


def commit_pilot_experience_gain(
    state: RuntimeState,
    plan: PilotExperiencePlan,
) -> PilotExperienceApplication:
    """Commit a previously prevalidated Pilot.addExperience: operation."""
    if not isinstance(plan, PilotExperiencePlan):
        raise ValueError("plan must be a PilotExperiencePlan")
    if plan.pilot_name is None:
        return plan.application
    pilot = state.pilots.get(plan.pilot_name)
    if pilot is None:
        raise ValueError(f"Pilot {plan.pilot_name!r} is no longer loaded")
    if (
        pilot.experience != plan.expected_experience
        or pilot.level != plan.expected_level
    ):
        raise ValueError(
            f"Pilot {plan.pilot_name!r} EXP/level changed after addExperience preflight"
        )
    attached_unit = None
    if plan.application.attached_unit_name is not None:
        attached_unit = state.units.get(plan.application.attached_unit_name)
        if attached_unit is None:
            raise ValueError(
                f"attached Unit {plan.application.attached_unit_name!r} is no longer loaded"
            )
    pilot.experience = plan.pilot_experience_after
    if plan.set_level_called:
        pilot.level = plan.pilot_level_after
        if plan.pp_levels_after is None:
            raise ValueError("level-up plan is missing native PP-level results")
        pilot.pp_levels = plan.pp_levels_after
        if attached_unit is not None:
            attached_unit.current_hp = plan.application.attached_hp_after
            attached_unit.current_energy = plan.application.attached_energy_after
    return plan.application


@dataclass(frozen=True)
class BattleSceneResultsApplication:
    """Effects committed by Battle.battleSceneFinished (ARMv7 0x27ccc)."""

    attacker_unit_name: str
    opponent_unit_name: str
    opponent_countered: bool
    attack_application: AttackResultApplication
    counter_application: AttackResultApplication | None


def apply_battle_scene_results(state: RuntimeState) -> BattleSceneResultsApplication:
    """Mirror the result-application order in Battle.battleSceneFinished.

    The native method first sends the primary AttackResult to
    Battle.applyAttackResult:by:target: (attackUnit -> opponentUnit). It then
    asks Battle.opponentCountered. That getter reads the first signed word of
    Battle.counterResult and returns true when its sign bit is clear
    (counterResult.damage >= 0). When true, the native method applies the
    counter result in the reverse direction (opponentUnit -> attackUnit).

    A negative counterResult.damage is the native no-counter sentinel. Zero
    is not that sentinel: a zero-damage counter result is still passed through
    the consumer. The helper deliberately does not perform finishBattle's
    earlier event/resource bookkeeping or battleSceneFinished's later
    GameStage signaling; those remain separate call-site work.
    """
    battle = state.stage.battle
    if battle is None:
        raise ValueError("GameStage has no active native Battle state")
    attacker_name = battle.attack_unit
    opponent_name = battle.opponent_unit
    if not isinstance(attacker_name, str) or not attacker_name:
        raise ValueError("Battle.attackUnit is unknown")
    if not isinstance(opponent_name, str) or not opponent_name:
        raise ValueError("Battle.opponentUnit is unknown")
    if not isinstance(battle.attack_result, AttackResult):
        raise ValueError("Battle.attackResult is not a native AttackResult")
    if not isinstance(battle.counter_result, AttackResult):
        raise ValueError("Battle.counterResult is not a native AttackResult")

    # Read the native opponentCountered predicate before mutating either side.
    # Its implementation is MVN + logical shift-right-by-31 on this word.
    counter_damage = _require_int32(
        battle.counter_result.damage,
        "Battle.counterResult.damage / opponentCountered word",
    )
    opponent_countered = counter_damage >= 0

    attack_application = apply_attack_result(
        state,
        attacker_name,
        opponent_name,
        battle.attack_result,
    )
    counter_application = None
    if opponent_countered:
        counter_application = apply_attack_result(
            state,
            opponent_name,
            attacker_name,
            battle.counter_result,
        )

    return BattleSceneResultsApplication(
        attacker_unit_name=attacker_name,
        opponent_unit_name=opponent_name,
        opponent_countered=opponent_countered,
        attack_application=attack_application,
        counter_application=counter_application,
    )

