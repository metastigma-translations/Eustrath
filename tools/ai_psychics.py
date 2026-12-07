"""Psychic PP preparation helpers recovered from the original ARMv7 binary."""
from __future__ import annotations

from dataclasses import dataclass

from tools.pilot_info import pilot_temp_act_pp
from tools.runtime_state import RuntimeState
from tools.unit_movement_stats import active_pp_level
from tools.weapon_info import native_weapon_table_for_unit


@dataclass(frozen=True)
class NativeAIVetoReport:
    """Return value and temporary PP4 effects from Unit.aiUseVetoAgainstUnit:."""

    unit_name: str
    opponent_unit_name: str
    pilot_name: str | None
    pp4_level: int
    doom_pilot: bool | None
    own_will: int | None
    own_will_requirement: int | None
    opponent_active_pp_0_2: tuple[int, int, int] | None
    overlap_sum: int | None
    attack_type: int | None
    will_margin: int | None
    margin_threshold: int | None
    gate_passed: bool
    temporary_activation_attempted: bool
    temporary_activation_succeeded: bool
    native_return_value: bool
    skip_reason: str | None = None


def unit_will_requirement(state: RuntimeState, unit_name: str) -> int:
    """Mirror Unit.willReq (ARMv7 Thumb 0x10500).

    The native loop scans every WeaponInfo record's signed word at +0x18,
    keeps the greatest value starting from zero, then returns max(100, greatest).
    +0x18 is values[5] in the decoded 0x40-byte WeaponInfo record.
    """
    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    unit = state.units.get(unit_name)
    if unit is None:
        raise ValueError(f"Unit {unit_name!r} is not loaded")
    weapons = native_weapon_table_for_unit(unit, require_exact_count=False)
    greatest = 0
    for index, weapon in enumerate(weapons):
        if len(weapon.values) != 14:
            raise ValueError(f"{unit_name} WeaponInfo[{index}] does not contain 14 words")
        value = weapon.values[5]
        if (
            isinstance(value, bool)
            or not isinstance(value, int)
            or not -(1 << 31) <= value <= (1 << 31) - 1
        ):
            raise ValueError(f"{unit_name} WeaponInfo[{index}].willReq is not signed 32-bit")
        if value > greatest:
            greatest = value
    return max(100, greatest)


def evaluate_native_ai_use_veto_against_unit(
    state: RuntimeState,
    unit_name: str,
    opponent_unit_name: str,
) -> NativeAIVetoReport:
    """Mirror Unit(Battle).aiUseVetoAgainstUnit: (Thumb 0x28ad0).

    ARMv7 control flow:
      * require the active Pilot's base ppLevel[4] > 0;
      * Doom Pilot: send tempActPP:4 and return YES;
      * otherwise sum min(own ppLevel[4], opponent.activePPLevel:i) for i=0..2;
      * compare (own Will - Unit.willReq) with an attackType-specific threshold:
          type 3: > 10 - trunc(overlapSum / 3), and margin > 0;
          type 2: > 8 - trunc(overlapSum / 2), and margin >= 0;
          type 1: > 6 - trunc(2 * overlapSum / 3), and margin >= -4;
        other attack types decline;
      * on a passing branch send tempActPP:4 and return YES.

    The native BOOL result is the branch result register; it does not depend on
    the return value of the tempActPP: message. That message itself performs
    the already reconstructed Pilot.canUsePP: gate and temporary flag writes.
    """
    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    if not isinstance(unit_name, str) or not unit_name:
        raise ValueError("unit_name must be a non-empty Unit name")
    if not isinstance(opponent_unit_name, str) or not opponent_unit_name:
        raise ValueError("opponent_unit_name must be a non-empty Unit name")
    unit = state.units.get(unit_name)
    opponent = state.units.get(opponent_unit_name)
    if unit is None:
        raise ValueError(f"Unit {unit_name!r} is not loaded")
    if opponent is None:
        raise ValueError(f"opponent Unit {opponent_unit_name!r} is not loaded")

    pilot_name = unit.pilot_name
    if pilot_name is None:
        return NativeAIVetoReport(
            unit_name, opponent_unit_name, None, 0, None, None, None, None,
            None, None, None, None, False, False, False, False,
            "active Unit has no Pilot",
        )
    pilot = state.pilots.get(pilot_name)
    if pilot is None:
        raise ValueError(f"Unit {unit_name!r} references unloaded Pilot {pilot_name!r}")

    levels = pilot.pp_levels
    if levels is None or len(levels) != 15:
        raise ValueError(f"Pilot {pilot_name!r} needs a decoded 15-entry PP level array")
    pp4 = levels[4]
    if isinstance(pp4, bool) or not isinstance(pp4, int) or not -128 <= pp4 <= 127:
        raise ValueError(f"Pilot {pilot_name!r} ppLevel[4] is not a signed byte")
    if pp4 <= 0:
        state.scene_events.append({
            "type": "ai_veto_skipped",
            "method": "Unit.aiUseVetoAgainstUnit:",
            "unit": unit_name,
            "opponent": opponent_unit_name,
            "reason": "base ppLevel[4] is not positive",
        })
        return NativeAIVetoReport(
            unit_name, opponent_unit_name, pilot_name, pp4, pilot.is_doom_pilot,
            None, None, None, None, None, None, None, False, False, False,
            False, "base ppLevel[4] is not positive",
        )

    if type(pilot.is_doom_pilot) is not bool:
        raise ValueError(f"Pilot {pilot_name!r}.isDoomPilot is unresolved")

    if pilot.is_doom_pilot:
        activated = pilot_temp_act_pp(state, pilot_name, 4)
        state.scene_events.append({
            "type": "ai_veto_selected",
            "method": "Unit.aiUseVetoAgainstUnit:",
            "unit": unit_name,
            "opponent": opponent_unit_name,
            "pilot": pilot_name,
            "branch": "doom_pilot",
            "temporary_activation_succeeded": activated,
        })
        return NativeAIVetoReport(
            unit_name, opponent_unit_name, pilot_name, pp4, True,
            pilot.will_power, None, None, None, unit.attack_type, None,
            None, True, True, activated, True,
        )

    if (
        isinstance(pilot.will_power, bool)
        or not isinstance(pilot.will_power, int)
        or not -(1 << 31) <= pilot.will_power <= (1 << 31) - 1
    ):
        raise ValueError(f"Pilot {pilot_name!r}.willPower is not signed 32-bit")
    will_requirement = unit_will_requirement(state, unit_name)
    if opponent.pilot_name is None:
        opponent_active = (0, 0, 0)
    else:
        if opponent.pilot_name not in state.pilots:
            raise ValueError(
                f"opponent Unit {opponent_unit_name!r} references unloaded Pilot "
                f"{opponent.pilot_name!r}"
            )
        opponent_active = tuple(
            active_pp_level(state, opponent.pilot_name, index)
            for index in range(3)
        )
    overlap_sum = sum(min(pp4, value) for value in opponent_active)
    margin = pilot.will_power - will_requirement
    attack_type = unit.attack_type
    if isinstance(attack_type, bool) or not isinstance(attack_type, int):
        raise ValueError(f"Unit {unit_name!r}.attackType is unresolved")

    threshold: int | None
    if attack_type == 3:
        threshold = 10 - overlap_sum // 3
        passed = margin > 0 and margin > threshold
    elif attack_type == 2:
        threshold = 8 - overlap_sum // 2
        passed = margin >= 0 and margin > threshold
    elif attack_type == 1:
        threshold = 6 - (2 * overlap_sum) // 3
        passed = margin >= -4 and margin > threshold
    else:
        threshold = None
        passed = False

    activated = False
    if passed:
        activated = pilot_temp_act_pp(state, pilot_name, 4)

    state.scene_events.append({
        "type": "ai_veto_evaluated",
        "method": "Unit.aiUseVetoAgainstUnit:",
        "unit": unit_name,
        "opponent": opponent_unit_name,
        "pilot": pilot_name,
        "base_pp4_level": pp4,
        "opponent_active_pp_0_2": list(opponent_active),
        "overlap_sum": overlap_sum,
        "own_will": pilot.will_power,
        "unit_will_requirement": will_requirement,
        "will_margin": margin,
        "attack_type": attack_type,
        "margin_threshold": threshold,
        "gate_passed": passed,
        "temporary_activation_succeeded": activated,
    })
    return NativeAIVetoReport(
        unit_name=unit_name,
        opponent_unit_name=opponent_unit_name,
        pilot_name=pilot_name,
        pp4_level=pp4,
        doom_pilot=False,
        own_will=pilot.will_power,
        own_will_requirement=will_requirement,
        opponent_active_pp_0_2=opponent_active,
        overlap_sum=overlap_sum,
        attack_type=attack_type,
        will_margin=margin,
        margin_threshold=threshold,
        gate_passed=passed,
        temporary_activation_attempted=passed,
        temporary_activation_succeeded=activated,
        native_return_value=passed,
        skip_reason=None if attack_type in (1, 2, 3) else "unsupported attackType declines natively",
    )
