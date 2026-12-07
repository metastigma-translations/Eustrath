"""Native Unit.aiUseFullForce reconstruction from the ARMv7 IMP."""

from __future__ import annotations

from dataclasses import dataclass

from tools.pilot_info import (
    PilotPPActivationReport,
    activate_pilot_pp,
    pilot_can_use_pp,
)
from tools.runtime_state import RuntimeState


@dataclass(frozen=True)
class NativeAIFullForceReport:
    unit_name: str
    pilot_name: str | None
    ability_index: int
    can_use_pp: bool
    pp_level: int | None
    current_will: int | None
    base_will: int | None
    will_power_level: int | None
    attack_type: int | None
    threshold: int | None
    random_value: int | None
    random_modulo: int | None
    rolled: bool
    activated: bool
    activation: PilotPPActivationReport | None
    reason: str


def native_will_power_level(state: RuntimeState, pilot_name: str) -> int:
    """Mirror Pilot.willPowerLevel (ARMv7 IMP 0xb535 / Thumb 0xb534)."""
    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    pilot = state.pilots.get(pilot_name)
    if pilot is None:
        raise ValueError(f"Pilot {pilot_name!r} is not loaded")
    current_will = pilot.will_power
    base_will = pilot.ability.initial_will_power
    if isinstance(current_will, bool) or not isinstance(current_will, int):
        raise ValueError(f"Pilot {pilot_name!r} Will power is unresolved")
    if isinstance(base_will, bool) or not isinstance(base_will, int):
        raise ValueError(
            f"Pilot {pilot_name!r} base Will is unresolved; resolve native PilotInfo first"
        )
    if current_will > 119:
        return 2
    if current_will > 89:
        return 1
    return 0 if current_will <= base_will - 10 else 1


def evaluate_native_ai_use_full_force(
    state: RuntimeState,
    unit_name: str,
    *,
    random_value: int | None,
) -> NativeAIFullForceReport:
    """Mirror Unit.aiUseFullForce (ARMv7 IMP 0x293c1 / Thumb 0x293c0).

    Native order: canUsePP:5, ppLevel:5, willPowerLevel, Unit.attackType,
    arc4random() % 10, and activatePP:5 only when the unsigned remainder is
    strictly less than ppLevel[5] * willPowerLevel * attackType + 1.

    arc4random is supplied by the caller so replays are deterministic. When
    random_value is None, eligibility and threshold are reported but no roll
    or PP activation is synthesized.
    """
    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    if not isinstance(unit_name, str) or not unit_name:
        raise ValueError("unit_name must be a non-empty string")
    if random_value is not None and (
        isinstance(random_value, bool)
        or not isinstance(random_value, int)
        or not 0 <= random_value <= 0xFFFFFFFF
    ):
        raise ValueError("random_value must be an unsigned 32-bit integer or None")

    unit = state.units.get(unit_name)
    if unit is None:
        raise ValueError(f"Unit {unit_name!r} is not loaded")
    pilot_name = unit.pilot_name
    if pilot_name is None:
        return NativeAIFullForceReport(
            unit_name, None, 5, False, None, None, None, None,
            unit.attack_type, None, random_value,
            None if random_value is None else random_value % 10,
            False, False, None, "unit has no Pilot",
        )
    pilot = state.pilots.get(pilot_name)
    if pilot is None:
        raise ValueError(
            f"Unit {unit_name!r} references unloaded Pilot {pilot_name!r}"
        )

    can_use = pilot_can_use_pp(state, pilot_name, 5)
    if not can_use:
        return NativeAIFullForceReport(
            unit_name, pilot_name, 5, False, None, pilot.will_power,
            pilot.ability.initial_will_power, None, unit.attack_type, None,
            random_value, None if random_value is None else random_value % 10,
            False, False, None, "Pilot.canUsePP:5 returned NO",
        )

    if pilot.pp_levels is None or len(pilot.pp_levels) != 15:
        raise ValueError(f"Pilot {pilot_name!r} PP levels are unresolved")
    pp_level = pilot.pp_levels[5]
    current_will = pilot.will_power
    base_will = pilot.ability.initial_will_power
    will_level = native_will_power_level(state, pilot_name)
    attack_type = unit.attack_type
    if (
        isinstance(attack_type, bool)
        or not isinstance(attack_type, int)
        or not 0 <= attack_type <= 3
    ):
        raise ValueError(
            f"Unit {unit_name!r} attackType is outside the native 0..3 table"
        )
    threshold = pp_level * will_level * attack_type + 1

    if random_value is None:
        return NativeAIFullForceReport(
            unit_name, pilot_name, 5, True, pp_level, current_will,
            base_will, will_level, attack_type,
            threshold, None, None, False, False, None,
            "arc4random result was not injected",
        )

    random_modulo = random_value % 10
    should_activate = random_modulo < threshold
    activation = (
        activate_pilot_pp(state, pilot_name, 5) if should_activate else None
    )
    return NativeAIFullForceReport(
        unit_name, pilot_name, 5, True, pp_level, current_will,
        base_will, will_level, attack_type,
        threshold, random_value, random_modulo, True,
        activation is not None, activation,
        "PP5 activated" if activation is not None else "random roll did not pass threshold",
    )
