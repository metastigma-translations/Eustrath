"""Isolated native AttackResult adjustments recovered from ARMv7 code."""
from __future__ import annotations

from dataclasses import dataclass

from tools.runtime_state import AttackResult, RuntimeState
from tools.unit_movement_stats import calculate_armor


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
