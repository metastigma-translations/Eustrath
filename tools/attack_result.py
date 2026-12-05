"""Isolated native AttackResult adjustments recovered from ARMv7 code."""
from __future__ import annotations

from dataclasses import dataclass

from tools.runtime_state import AttackResult, RuntimeState
from tools.combat_calculation import AttackCalculation, calculate_attack_with_weapon
from tools.pilot_info import find_pilot_info, resolve_pilot_info
from tools.unit_info import find_unit_info_for_instance_name
from tools.validate_maps import FieldTypeGrid
from tools.unit_movement_stats import calculate_armor, calculate_max_hp
from tools.weapon_info import OPTIMUS_TIANERX_WEAPONS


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


def _optimus_weapon(state: RuntimeState, unit_name: str, weapon_index: int):
    if isinstance(weapon_index, bool) or not isinstance(weapon_index, int):
        raise ValueError("weapon index must be an integer")
    unit = state.units.get(unit_name)
    if unit is None:
        raise ValueError(f"unit {unit_name!r} is not loaded")
    if unit.weapon_info_set != "tianerx_optimus":
        raise ValueError(
            f"unit {unit_name!r} has no reconstructed weapon table; "
            "only tianerx_optimus is supported"
        )
    if unit.num_weapons != len(OPTIMUS_TIANERX_WEAPONS):
        raise ValueError(f"unit {unit_name!r} weapon count disagrees with Optimus table")
    if not 0 <= weapon_index < unit.num_weapons:
        raise ValueError(
            f"weapon index {weapon_index} is outside native range 0..{unit.num_weapons - 1}"
        )
    return OPTIMUS_TIANERX_WEAPONS[weapon_index]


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

    For the only extracted weapon set (Tianerx Optimus), the method reads
    WeaponInfo +0x14, adds the quartered effective-wave-power difference, then
    clamps the result to [attacker Pilot.minCritical, 25]. The two successive
    signed divisions by two in ARM both round toward zero.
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
    if (
        isinstance(calculation.weapon_index, bool)
        or not isinstance(calculation.weapon_index, int)
        or not 0 <= calculation.weapon_index < len(OPTIMUS_TIANERX_WEAPONS)
    ):
        raise ValueError("AttackCalculation weapon index is invalid")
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


def _pilot_combat_progress(
    state: RuntimeState,
    unit_name: str,
) -> tuple[int, int, int]:
    """Return (level, experience, pilotExp); nil Pilot messaging yields zeroes."""
    unit = state.units.get(unit_name)
    if unit is None:
        raise ValueError(f"unit {unit_name!r} is not loaded")
    if unit.pilot_name is None:
        return 0, 0, 0
    pilot = state.pilots.get(unit.pilot_name)
    if pilot is None:
        raise ValueError(
            f"unit {unit_name!r} references unloaded pilot {unit.pilot_name!r}"
        )

    info = find_pilot_info(pilot.template_name or pilot.name)
    if info is not None and pilot.pilot_id is not None and pilot.pilot_id != info.pilot_id:
        raise ValueError(
            f"pilot {pilot.name!r} template and pilotId disagree"
        )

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


def pilot_level_after_experience(
    state: RuntimeState,
    pilot_name: str | None,
    experience_gain: int,
) -> int:
    """Mirror Pilot.levelAfterExperience: (ARMv7 0xc24c).

    Native result: min(100, currentLevel +
    trunc((currentExperience + experienceGain) / 100)).
    The method is a getter and does not mutate Pilot.level/experience.
    Objective-C nil messaging returns zero for a nil Pilot.
    """
    gain = _require_int32(experience_gain, "experience_gain")
    if pilot_name is None:
        return 0
    pilot = state.pilots.get(pilot_name)
    if pilot is None:
        raise ValueError(f"pilot {pilot_name!r} is not loaded")
    level, current_experience, _pilot_exp = _pilot_combat_progress(
        state, pilot.unit_name if pilot.unit_name in state.units else next(
            (u.name for u in state.units.values() if u.pilot_name == pilot_name),
            "",
        )
    ) if pilot.unit_name is not None or any(
        u.pilot_name == pilot_name for u in state.units.values()
    ) else (
        _require_int32(pilot.level, f"{pilot.name}.level"),
        _require_int32(pilot.experience, f"{pilot.name}.experience"),
        _require_int32(pilot.ability.pilot_exp, f"{pilot.name}.ability.pilot_exp"),
    )
    total_experience = _signed_int32(current_experience + gain)
    level_delta = _trunc_div(total_experience, 100)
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
) -> AttackResult:
    """Mirror the verified ordinary path of attackResultWithWeapon:againstUnit:counterWeapon:.

    The method builds AttackCalculation, rolls DLRollDice(100) against its
    accuracy field, and branches. A miss returns the zeroed top-level fields
    while retaining the seven calculated subfields. A hit calls the separate
    AttackResult consumer, then applies the native target-dependent EXP award
    and Pilot.levelAfterExperience: projection.

    Hit and critical rolls are injected for deterministic testing. The helper
    remains limited to Tianerx Optimus weapons 0..4 and counterWeapon -1/-2/-3.
    It does not mutate Unit HP, Unit ammo/EN, Pilot experience/level, or stage
    kill-event queues.
    """
    if counter_weapon not in (-1, -2, -3):
        raise ValueError("only native counterWeapon values -1, -2, and -3 are reconstructed")
    calculation = calculate_attack_with_weapon(
        state,
        attacker_unit_name,
        defender_unit_name,
        weapon_index,
        field_grid,
        counter_weapon=counter_weapon,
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
