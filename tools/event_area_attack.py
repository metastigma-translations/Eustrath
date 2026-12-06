"""Direct per-target HP consumer for scripted generic event-area attacks.

This is deliberately separate from Battle.applyAttackResult:by:target: and
from the active-turn Arch Thunder area-result queue. The native generic
event-area path applies Unit.adjustHP: directly after its hit presentation.
"""
from __future__ import annotations

from dataclasses import dataclass

from tools.attack_result import adjusted_hp
from tools.runtime_state import AttackResult, RuntimeState


_INT32_MIN = -(1 << 31)
_INT32_MAX = (1 << 31) - 1


def _int32(value: object, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{label} must be a signed 32-bit integer")
    if not _INT32_MIN <= value <= _INT32_MAX:
        raise ValueError(f"{label} must fit a signed 32-bit integer")
    return value


def _negate_int32(value: int) -> int:
    """ARMv7 RSB #0 semantics, including INT32_MIN wraparound."""
    unsigned = (-value) & 0xFFFFFFFF
    return unsigned - 0x100000000 if unsigned & 0x80000000 else unsigned


@dataclass(frozen=True)
class EventAreaTargetHPApplication:
    target_unit_name: str
    hit: bool
    damage: int | None
    destroyed: bool | None
    hp_before: int | None
    hp_after: int | None


def prepare_event_area_target_hp_application(
    state: RuntimeState,
    target_unit_name: str,
    result: AttackResult,
) -> EventAreaTargetHPApplication:
    """Validate the native direct-HP branch without mutating Unit state.

    A miss does not read or change HP. On a hit, the native caller passes the
    negated AttackResult.damage word to Unit.adjustHP:, whose adjustedHP:
    getter clamps and returns the new currentHP. The AttackResult's projected
    hp word is intentionally not used by this consumer.
    """
    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    if not isinstance(target_unit_name, str) or not target_unit_name:
        raise ValueError("event-area target Unit name must be non-empty")
    if not isinstance(result, AttackResult):
        raise ValueError("event-area target result must be an AttackResult")
    target = state.units.get(target_unit_name)
    if target is None:
        raise ValueError(f"event-area target Unit {target_unit_name!r} is not loaded")
    if not isinstance(result.hit, bool):
        raise ValueError("event-area AttackResult.hit must be known")

    if not result.hit:
        return EventAreaTargetHPApplication(
            target_unit_name, False, None, None, None, None
        )

    if not isinstance(result.critical, bool):
        raise ValueError("hit event-area AttackResult.critical must be known")
    if not isinstance(result.destroyed, bool):
        raise ValueError("hit event-area AttackResult.destroyed must be known")
    damage = _int32(result.damage, "event-area AttackResult.damage")
    hp_before = _int32(target.current_hp, f"{target_unit_name}.current_hp")
    hp_after = _int32(
        adjusted_hp(state, target_unit_name, _negate_int32(damage)),
        f"{target_unit_name}.adjustedHP",
    )
    return EventAreaTargetHPApplication(
        target_unit_name,
        True,
        damage,
        result.destroyed,
        hp_before,
        hp_after,
    )


def commit_event_area_target_hp_application(
    state: RuntimeState,
    application: EventAreaTargetHPApplication,
) -> EventAreaTargetHPApplication:
    """Commit a previously validated direct Unit.adjustHP: mutation once."""
    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    if not isinstance(application, EventAreaTargetHPApplication):
        raise ValueError("application must be an EventAreaTargetHPApplication")
    if not application.hit:
        return application

    target = state.units.get(application.target_unit_name)
    if target is None:
        raise ValueError(
            f"event-area target Unit {application.target_unit_name!r} is not loaded"
        )
    current_hp = _int32(
        target.current_hp, f"{application.target_unit_name}.current_hp"
    )
    if current_hp != application.hp_before:
        raise ValueError("event-area target HP changed after result preflight")
    if application.hp_after is None:
        raise ValueError("hit event-area HP application has no projected HP")
    target.current_hp = _int32(application.hp_after, "event-area projected HP")
    return application
