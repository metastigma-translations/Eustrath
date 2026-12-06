"""Native 0x30-byte records used by GameStage's area-attack pipeline.

The original areaAttackResult:withUnit: method copies the AttackResult
structure into NSData with a fixed length of 0x30 bytes, then stores it beside
the target Unit in a dictionary. This module models that immutable copy.
"""
from __future__ import annotations

import struct

from tools.runtime_state import AreaAttackResultRecord, AttackResult


# Native ARMv7 AttackResult layout observed by processAreaAttackResult::
#   0x00..0x0f: damage, projected HP, experience, level (signed int32)
#   0x10..0x12: hit, critical, destroyed (signed byte flags)
#   0x13: one byte of structure padding (not read in the recovered consumers)
#   0x14..0x2f: seven AttackCalculation tail words (signed int32)
# Normalize the unobserved padding byte to zero; its source value is not part
# of the logical result model and no recovered method reads it.
_AREA_RESULT = struct.Struct("<iiii3bx7i")
AREA_ATTACK_RESULT_SIZE = 0x30


def _require_int32(value: object, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{label} must be a signed 32-bit integer")
    if not -(1 << 31) <= value <= (1 << 31) - 1:
        raise ValueError(f"{label} must fit a signed 32-bit integer")
    return value


def _require_flag(value: object, label: str) -> int:
    if not isinstance(value, bool):
        raise ValueError(f"{label} must be a known Boolean flag")
    return 1 if value else 0


def make_area_attack_result_record(
    unit_name: str,
    result: AttackResult,
) -> AreaAttackResultRecord:
    """Mirror areaAttackResult:withUnit: (ARMv7 0x17c08).

    Native NSDictionary keys are "unit" and "attackResult". The latter is an
    NSData snapshot, not a mutable reference to the source AttackResult.
    """
    if not isinstance(unit_name, str) or not unit_name:
        raise ValueError("area-attack result requires a non-empty Unit name")
    if not isinstance(result, AttackResult):
        raise ValueError("area-attack result must be an AttackResult")
    words = (
        _require_int32(result.damage, "AttackResult.damage"),
        _require_int32(result.hp, "AttackResult.hp"),
        _require_int32(result.experience, "AttackResult.experience"),
        _require_int32(result.level, "AttackResult.level"),
        _require_flag(result.hit, "AttackResult.hit"),
        _require_flag(result.critical, "AttackResult.critical"),
        _require_flag(result.destroyed, "AttackResult.destroyed"),
        _require_int32(result.native_word_0x14, "AttackResult.word_0x14"),
        _require_int32(result.native_word_0x18, "AttackResult.word_0x18"),
        _require_int32(result.native_word_0x1c, "AttackResult.word_0x1c"),
        _require_int32(result.native_word_0x20, "AttackResult.word_0x20"),
        _require_int32(result.native_word_0x24, "AttackResult.word_0x24"),
        _require_int32(result.native_word_0x28, "AttackResult.word_0x28"),
        _require_int32(result.native_word_0x2c, "AttackResult.word_0x2c"),
    )
    payload = _AREA_RESULT.pack(*words)
    if len(payload) != AREA_ATTACK_RESULT_SIZE:
        raise AssertionError("native area AttackResult serialization is not 0x30 bytes")
    return AreaAttackResultRecord(unit_name=unit_name, attack_result_data=payload)


def decode_area_attack_result_record(
    record: AreaAttackResultRecord,
) -> AttackResult:
    """Decode the copied NSData payload at the exact native field offsets."""
    if not isinstance(record, AreaAttackResultRecord):
        raise ValueError("record must be an AreaAttackResultRecord")
    if not isinstance(record.unit_name, str) or not record.unit_name:
        raise ValueError("area-attack record Unit name is invalid")
    payload = record.attack_result_data
    if not isinstance(payload, bytes) or len(payload) != AREA_ATTACK_RESULT_SIZE:
        raise ValueError("native area AttackResult data must be exactly 0x30 bytes")
    (
        damage, hp, experience, level,
        hit, critical, destroyed, _padding,
        word_0x14, word_0x18, word_0x1c, word_0x20,
        word_0x24, word_0x28, word_0x2c,
    ) = _AREA_RESULT.unpack(payload)
    return AttackResult(
        damage=damage,
        hp=hp,
        experience=experience,
        level=level,
        hit=bool(hit),
        critical=bool(critical),
        destroyed=bool(destroyed),
        native_word_0x14=word_0x14,
        native_word_0x18=word_0x18,
        native_word_0x1c=word_0x1c,
        native_word_0x20=word_0x20,
        native_word_0x24=word_0x24,
        native_word_0x28=word_0x28,
        native_word_0x2c=word_0x2c,
    )
