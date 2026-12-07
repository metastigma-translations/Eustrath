"""Psychic PP preparation helpers recovered from the original ARMv7 binary."""
from __future__ import annotations

from dataclasses import dataclass

from tools.battle_finish import pilot_will_delta
from tools.combat_calculation import AttackCalculation, calculate_attack_with_weapon
from tools.pilot_info import pilot_cancel_temp_act_pp, pilot_temp_act_pp
from tools.runtime_state import RuntimeState
from tools.unit_movement_stats import active_pp_level, calculate_max_hp
from tools.validate_maps import FieldTypeGrid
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


@dataclass(frozen=True)
class NativeAIStrengthenReport:
    """Native decision and PP2 temporary-activation lifecycle."""

    unit_name: str
    opponent_unit_name: str
    pilot_name: str | None
    weapon_index: int
    pp2_level: int
    doom_pilot: bool | None
    baseline_calculation: AttackCalculation | None
    candidate_calculation: AttackCalculation | None
    opponent_hp: int | None
    lethal_candidate: bool | None
    attack_type: int | None
    hit_threshold: int | None
    will_margin: int | None
    will_threshold: int | None
    probe_attempted: bool
    probe_succeeded: bool
    probe_cancelled: bool
    selection_passed: bool
    final_temporary_activation_succeeded: bool
    native_return_value: bool
    skip_reason: str | None = None


def evaluate_native_ai_use_strengthen_against_unit(
    state: RuntimeState,
    unit_name: str,
    opponent_unit_name: str,
    weapon_index: int,
    field_grid: FieldTypeGrid,
) -> NativeAIStrengthenReport:
    """Mirror Unit(Battle).aiUseStrengthenAgainstUnit:withWeapon: (IMP 0x28479).

    The original method uses PP2. For ordinary Pilots it compares a baseline
    Weapon calculation with a calculation under temporary PP2, always cancels
    the probe, then re-applies tempActPP:2 only when its hit/damage/Will policy
    accepts the candidate. A Doom Pilot takes the direct temporary-activation
    branch. The method does not permanently activate PP2 or charge its Will.
    """
    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    if not isinstance(unit_name, str) or not unit_name:
        raise ValueError("unit_name must be a non-empty Unit name")
    if not isinstance(opponent_unit_name, str) or not opponent_unit_name:
        raise ValueError("opponent_unit_name must be a non-empty Unit name")
    if isinstance(weapon_index, bool) or not isinstance(weapon_index, int):
        raise ValueError("weapon_index must be an integer")
    if not isinstance(field_grid, FieldTypeGrid):
        raise ValueError("field_grid must be the original FieldTypeGrid")

    unit = state.units.get(unit_name)
    opponent = state.units.get(opponent_unit_name)
    if unit is None:
        raise ValueError(f"Unit {unit_name!r} is not loaded")
    if opponent is None:
        raise ValueError(f"opponent Unit {opponent_unit_name!r} is not loaded")
    pilot_name = unit.pilot_name
    if pilot_name is None:
        return NativeAIStrengthenReport(
            unit_name, opponent_unit_name, None, weapon_index, 0, None,
            None, None, None, None, None, None, None, None,
            False, False, False, False, False, False,
            "active Unit has no Pilot",
        )
    pilot = state.pilots.get(pilot_name)
    if pilot is None:
        raise ValueError(f"Unit {unit_name!r} references unloaded Pilot {pilot_name!r}")
    levels = pilot.pp_levels
    if levels is None or len(levels) != 15:
        raise ValueError(f"Pilot {pilot_name!r} needs a decoded 15-entry PP level array")
    pp2 = levels[2]
    if isinstance(pp2, bool) or not isinstance(pp2, int) or not -128 <= pp2 <= 127:
        raise ValueError(f"Pilot {pilot_name!r} ppLevel[2] is not a signed byte")
    if pp2 <= 0:
        return NativeAIStrengthenReport(
            unit_name, opponent_unit_name, pilot_name, weapon_index, pp2,
            pilot.is_doom_pilot, None, None, None, None, unit.attack_type,
            None, None, None, False, False, False, False, False, False,
            "base ppLevel[2] is not positive",
        )
    if type(pilot.is_doom_pilot) is not bool:
        raise ValueError(f"Pilot {pilot_name!r}.isDoomPilot is unresolved")

    if pilot.is_doom_pilot:
        activated = pilot_temp_act_pp(state, pilot_name, 2)
        state.scene_events.append({
            "type": "ai_strengthen_selected",
            "method": "Unit.aiUseStrengthenAgainstUnit:withWeapon:",
            "unit": unit_name,
            "opponent": opponent_unit_name,
            "pilot": pilot_name,
            "weapon_index": weapon_index,
            "branch": "doom_pilot",
            "final_temporary_activation_succeeded": activated,
        })
        return NativeAIStrengthenReport(
            unit_name, opponent_unit_name, pilot_name, weapon_index, pp2, True,
            None, None, opponent.current_hp, None, unit.attack_type,
            None, None, None, False, False, False, True, activated, True,
        )

    if opponent.current_hp is None:
        raise ValueError(f"opponent Unit {opponent_unit_name!r} HP is unresolved")

    baseline = calculate_attack_with_weapon(
        state, unit_name, opponent_unit_name, weapon_index, field_grid
    )
    if baseline.normal_damage >= opponent.current_hp:
        state.scene_events.append({
            "type": "ai_strengthen_skipped",
            "method": "Unit.aiUseStrengthenAgainstUnit:withWeapon:",
            "unit": unit_name,
            "opponent": opponent_unit_name,
            "weapon_index": weapon_index,
            "baseline_damage": baseline.normal_damage,
            "opponent_hp": opponent.current_hp,
            "reason": "baseline weapon damage already reaches current HP",
        })
        return NativeAIStrengthenReport(
            unit_name, opponent_unit_name, pilot_name, weapon_index, pp2, False,
            baseline, None, opponent.current_hp, None, unit.attack_type,
            None, None, None, False, False, False, False, False, False,
            "baseline damage already reaches opponent HP",
        )

    probe_succeeded = pilot_temp_act_pp(state, pilot_name, 2)
    candidate: AttackCalculation | None = None
    probe_cancelled = False
    try:
        # The native code always calculates this second result, even if
        # tempActPP: declined because PP2 was disabled or Will was too low.
        candidate = calculate_attack_with_weapon(
            state, unit_name, opponent_unit_name, weapon_index, field_grid
        )
    finally:
        probe_cancelled = pilot_cancel_temp_act_pp(pilot, 2)
        state.scene_events.append({
            "type": "ai_strengthen_probe_cancelled",
            "method": "Pilot.cancelTempActPP:",
            "pilot": pilot_name,
            "ability_index": 2,
            "cancelled": probe_cancelled,
        })

    if candidate is None:
        raise AssertionError("Strengthen candidate calculation did not complete")
    if probe_succeeded and not probe_cancelled:
        raise AssertionError(
            "Pilot.tempActPP: succeeded but cancelTempActPP: did not clear PP2"
        )

    lethal_candidate = candidate.normal_damage >= opponent.current_hp
    attack_type = unit.attack_type
    if isinstance(attack_type, bool) or not isinstance(attack_type, int):
        raise ValueError(f"Unit {unit_name!r}.attackType is unresolved")

    hit_threshold: int | None = None
    will_margin: int | None = None
    will_threshold: int | None = None
    if lethal_candidate:
        hit_threshold = {1: 69, 2: 49, 3: 9}.get(attack_type)
        selected = (
            hit_threshold is not None
            and candidate.hit_chance > hit_threshold
        )
    else:
        hit_threshold, reduction = {
            1: (89, (20 - ((pp2 + 1) // 2))),
            2: (74, 20 - pp2),
            3: (59, 15 - pp2),
        }.get(attack_type, (None, None))
        if hit_threshold is None:
            selected = False
        else:
            if (
                isinstance(pilot.will_power, bool)
                or not isinstance(pilot.will_power, int)
                or not -(1 << 31) <= pilot.will_power <= (1 << 31) - 1
            ):
                raise ValueError(f"Pilot {pilot_name!r}.willPower is unresolved")
            will_margin = pilot.will_power - unit_will_requirement(state, unit_name)
            will_threshold = reduction
            selected = (
                candidate.hit_chance > hit_threshold
                and will_margin > will_threshold
            )

    final_activation = False
    if selected:
        # The selector leaves PP2 in the temporary-act set. The later
        # activateTempActPPs / consumeTempActPPsCost sequence owns the commit.
        final_activation = pilot_temp_act_pp(state, pilot_name, 2)

    state.scene_events.append({
        "type": "ai_strengthen_evaluated",
        "method": "Unit.aiUseStrengthenAgainstUnit:withWeapon:",
        "unit": unit_name,
        "opponent": opponent_unit_name,
        "pilot": pilot_name,
        "weapon_index": weapon_index,
        "pp2_level": pp2,
        "baseline_damage": baseline.normal_damage,
        "baseline_hit_chance": baseline.hit_chance,
        "candidate_damage": candidate.normal_damage,
        "candidate_hit_chance": candidate.hit_chance,
        "opponent_hp": opponent.current_hp,
        "lethal_candidate": lethal_candidate,
        "attack_type": attack_type,
        "hit_threshold": hit_threshold,
        "will_margin": will_margin,
        "will_threshold": will_threshold,
        "probe_succeeded": probe_succeeded,
        "probe_cancelled": probe_cancelled,
        "selection_passed": selected,
        "final_temporary_activation_succeeded": final_activation,
    })
    return NativeAIStrengthenReport(
        unit_name=unit_name,
        opponent_unit_name=opponent_unit_name,
        pilot_name=pilot_name,
        weapon_index=weapon_index,
        pp2_level=pp2,
        doom_pilot=False,
        baseline_calculation=baseline,
        candidate_calculation=candidate,
        opponent_hp=opponent.current_hp,
        lethal_candidate=lethal_candidate,
        attack_type=attack_type,
        hit_threshold=hit_threshold,
        will_margin=will_margin,
        will_threshold=will_threshold,
        probe_attempted=True,
        probe_succeeded=probe_succeeded,
        probe_cancelled=probe_cancelled,
        selection_passed=selected,
        final_temporary_activation_succeeded=final_activation,
        native_return_value=selected,
        skip_reason=(
            None if attack_type in (1, 2, 3)
            else "unsupported attackType declines natively"
        ),
    )


@dataclass(frozen=True)
class NativeAIAimReport:
    """Native decision score and PP0 temporary-activation lifecycle."""

    unit_name: str
    opponent_unit_name: str
    pilot_name: str | None
    weapon_index: int
    pp0_level: int
    is_first: bool
    doom_pilot: bool | None
    baseline_calculation: AttackCalculation | None
    candidate_calculation: AttackCalculation | None
    baseline_hit_chance: int | None
    candidate_hit_chance: int | None
    opponent_hp: int | None
    opponent_max_hp: int | None
    attack_type: int | None
    hit_gate_passed: bool | None
    hit_delta: int | None
    will_delta: int | None
    trigger5_delta: int | None
    trigger5_multiplier: int
    damaged_target_penalty: int
    native_score: int | None
    score_threshold: int
    probe_attempted: bool
    probe_succeeded: bool
    probe_cancelled: bool
    selection_passed: bool
    final_temporary_activation_succeeded: bool
    native_return_value: bool
    skip_reason: str | None = None


def _signed_int32(value: int) -> int:
    value &= 0xFFFFFFFF
    return value - 0x100000000 if value & 0x80000000 else value


def evaluate_native_ai_use_aim_against_unit(
    state: RuntimeState,
    unit_name: str,
    opponent_unit_name: str,
    weapon_index: int,
    field_grid: FieldTypeGrid,
    *,
    is_first: bool,
) -> NativeAIAimReport:
    """Mirror Unit(Battle).aiUseAimAgainstUnit:withWeapon:isFirst: (Thumb 0x28640).

    The selector probes PP0, compares the baseline and temporary-PP0
    WeaponInfo calculations, and always cancels the probe before its policy.
    Doom Pilots select PP0 solely when candidate hit chance is greater.

    For other Pilots, attackType 1/2 impose baseline/candidate hit gates;
    type 3 imposes a baseline hit ceiling; other types proceed directly to the
    native score. The score is:
        candidateHit * (hitDelta * willDelta - firstUseMultiplier * trigger5)
    where hitDelta = baselineHit - candidateHit and willDelta is
    trigger1-trigger0 when the baseline is nonlethal, or
    trigger7+3-trigger0 when baseline damage is lethal. On first use, a
    negative trigger5 delta is subtracted from the *hitDelta × willDelta*
    intermediate with multiplier 60 for attackType 1, 20 for attackType 2,
    otherwise 0. If opponent HP is below max HP, subtract 20000. Only a final
    score strictly greater than 20000 selects PP0.

    A successful decision calls tempActPP:0 again. This leaves PP0 temporary
    for the later common activateTempActPPs / consumeTempActPPsCost sequence;
    it is not Pilot.activatePP: and does not immediately charge Will.
    """
    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    if not isinstance(unit_name, str) or not unit_name:
        raise ValueError("unit_name must be a non-empty Unit name")
    if not isinstance(opponent_unit_name, str) or not opponent_unit_name:
        raise ValueError("opponent_unit_name must be a non-empty Unit name")
    if isinstance(weapon_index, bool) or not isinstance(weapon_index, int):
        raise ValueError("weapon_index must be an integer")
    if type(is_first) is not bool:
        raise ValueError("is_first must be a native BOOL")
    if not isinstance(field_grid, FieldTypeGrid):
        raise ValueError("field_grid must be the original FieldTypeGrid")

    unit = state.units.get(unit_name)
    opponent = state.units.get(opponent_unit_name)
    if unit is None:
        raise ValueError(f"Unit {unit_name!r} is not loaded")
    if opponent is None:
        raise ValueError(f"opponent Unit {opponent_unit_name!r} is not loaded")
    pilot_name = unit.pilot_name
    if pilot_name is None:
        return NativeAIAimReport(
            unit_name, opponent_unit_name, None, weapon_index, 0, is_first,
            None, None, None, None, None, None, None, None, None, None,
            None, None, None, 0, 0, None, 20000,
            False, False, False, False, False, False,
            "active Unit has no Pilot",
        )
    pilot = state.pilots.get(pilot_name)
    if pilot is None:
        raise ValueError(f"Unit {unit_name!r} references unloaded Pilot {pilot_name!r}")
    levels = pilot.pp_levels
    if levels is None or len(levels) != 15:
        raise ValueError(f"Pilot {pilot_name!r} needs a decoded 15-entry PP level array")
    pp0 = levels[0]
    if isinstance(pp0, bool) or not isinstance(pp0, int) or not -128 <= pp0 <= 127:
        raise ValueError(f"Pilot {pilot_name!r} ppLevel[0] is not a signed byte")
    if pp0 <= 0:
        state.scene_events.append({
            "type": "ai_aim_skipped",
            "method": "Unit.aiUseAimAgainstUnit:withWeapon:isFirst:",
            "unit": unit_name,
            "opponent": opponent_unit_name,
            "weapon_index": weapon_index,
            "is_first": is_first,
            "reason": "base ppLevel[0] is not positive",
        })
        return NativeAIAimReport(
            unit_name, opponent_unit_name, pilot_name, weapon_index, pp0, is_first,
            pilot.is_doom_pilot, None, None, None, None, None, None,
            unit.attack_type, None, None, None, None, 0, 0, None, 20000,
            False, False, False, False, False, False,
            "base ppLevel[0] is not positive",
        )
    if type(pilot.is_doom_pilot) is not bool:
        raise ValueError(f"Pilot {pilot_name!r}.isDoomPilot is unresolved")

    baseline = calculate_attack_with_weapon(
        state, unit_name, opponent_unit_name, weapon_index, field_grid
    )
    probe_succeeded = pilot_temp_act_pp(state, pilot_name, 0)
    candidate: AttackCalculation | None = None
    probe_cancelled = False
    try:
        # The native routine recalculates even if tempActPP: could not activate.
        candidate = calculate_attack_with_weapon(
            state, unit_name, opponent_unit_name, weapon_index, field_grid
        )
    finally:
        probe_cancelled = pilot_cancel_temp_act_pp(pilot, 0)
        state.scene_events.append({
            "type": "ai_aim_probe_cancelled",
            "method": "Pilot.cancelTempActPP:",
            "pilot": pilot_name,
            "ability_index": 0,
            "cancelled": probe_cancelled,
        })
    if candidate is None:
        raise AssertionError("Aim candidate calculation did not complete")
    if probe_succeeded and not probe_cancelled:
        raise AssertionError(
            "Pilot.tempActPP: succeeded but cancelTempActPP: did not clear PP0"
        )

    baseline_hit = baseline.hit_chance
    candidate_hit = candidate.hit_chance
    if pilot.is_doom_pilot:
        selected = candidate_hit > baseline_hit
        final_activation = (
            pilot_temp_act_pp(state, pilot_name, 0) if selected else False
        )
        state.scene_events.append({
            "type": "ai_aim_evaluated",
            "method": "Unit.aiUseAimAgainstUnit:withWeapon:isFirst:",
            "unit": unit_name,
            "opponent": opponent_unit_name,
            "weapon_index": weapon_index,
            "branch": "doom_pilot",
            "baseline_hit_chance": baseline_hit,
            "candidate_hit_chance": candidate_hit,
            "selection_passed": selected,
            "final_temporary_activation_succeeded": final_activation,
        })
        return NativeAIAimReport(
            unit_name=unit_name,
            opponent_unit_name=opponent_unit_name,
            pilot_name=pilot_name,
            weapon_index=weapon_index,
            pp0_level=pp0,
            is_first=is_first,
            doom_pilot=True,
            baseline_calculation=baseline,
            candidate_calculation=candidate,
            baseline_hit_chance=baseline_hit,
            candidate_hit_chance=candidate_hit,
            opponent_hp=opponent.current_hp,
            opponent_max_hp=None,
            attack_type=unit.attack_type,
            hit_gate_passed=None,
            hit_delta=_signed_int32(baseline_hit - candidate_hit),
            will_delta=None,
            trigger5_delta=None,
            trigger5_multiplier=0,
            damaged_target_penalty=0,
            native_score=None,
            score_threshold=20000,
            probe_attempted=True,
            probe_succeeded=probe_succeeded,
            probe_cancelled=probe_cancelled,
            selection_passed=selected,
            final_temporary_activation_succeeded=final_activation,
            native_return_value=selected,
        )

    attack_type = unit.attack_type
    if isinstance(attack_type, bool) or not isinstance(attack_type, int):
        raise ValueError(f"Unit {unit_name!r}.attackType is unresolved")
    hit_gate_passed = True
    if attack_type == 3:
        hit_gate_passed = baseline_hit <= 50
    elif attack_type == 2:
        hit_gate_passed = baseline_hit <= 79 and candidate_hit > 59
    elif attack_type == 1:
        hit_gate_passed = baseline_hit <= 89 and candidate_hit > 49

    hit_delta = _signed_int32(baseline_hit - candidate_hit)
    opponent_hp = opponent.current_hp
    if (
        isinstance(opponent_hp, bool)
        or not isinstance(opponent_hp, int)
        or not 0 <= opponent_hp <= 0x7FFFFFFF
    ):
        raise ValueError(f"opponent Unit {opponent_unit_name!r}.hp is unresolved")

    trigger5_delta: int | None = None
    trigger5_multiplier = 0
    if candidate is not None:
        if baseline.normal_damage < opponent_hp:
            will_delta = _signed_int32(
                pilot_will_delta(pilot, 1) - pilot_will_delta(pilot, 0)
            )
        else:
            will_delta = _signed_int32(
                pilot_will_delta(pilot, 7) + 3 - pilot_will_delta(pilot, 0)
            )
            if is_first:
                trigger5_delta = pilot_will_delta(pilot, 5)
                if trigger5_delta < 0:
                    trigger5_multiplier = (
                        60 if attack_type == 1 else 20 if attack_type == 2 else 0
                    )

    opponent_max_hp = calculate_max_hp(state, opponent_unit_name)
    damaged_penalty = 20000 if opponent_hp < opponent_max_hp else 0
    hit_will_product = _signed_int32(hit_delta * will_delta)
    if trigger5_delta is not None and trigger5_delta < 0:
        hit_will_product = _signed_int32(
            hit_will_product
            - _signed_int32(trigger5_multiplier * trigger5_delta)
        )
    score = _signed_int32(candidate_hit * hit_will_product)
    score = _signed_int32(score - damaged_penalty)
    selected = hit_gate_passed and score > 20000
    final_activation = (
        pilot_temp_act_pp(state, pilot_name, 0) if selected else False
    )
    state.scene_events.append({
        "type": "ai_aim_evaluated",
        "method": "Unit.aiUseAimAgainstUnit:withWeapon:isFirst:",
        "unit": unit_name,
        "opponent": opponent_unit_name,
        "pilot": pilot_name,
        "weapon_index": weapon_index,
        "is_first": is_first,
        "baseline_hit_chance": baseline_hit,
        "candidate_hit_chance": candidate_hit,
        "baseline_damage": baseline.normal_damage,
        "candidate_damage": candidate.normal_damage,
        "opponent_hp": opponent_hp,
        "opponent_max_hp": opponent_max_hp,
        "attack_type": attack_type,
        "hit_gate_passed": hit_gate_passed,
        "hit_delta": hit_delta,
        "will_delta": will_delta,
        "trigger5_delta": trigger5_delta,
        "trigger5_multiplier": trigger5_multiplier,
        "damaged_target_penalty": damaged_penalty,
        "native_score": score,
        "score_threshold": 20000,
        "probe_succeeded": probe_succeeded,
        "probe_cancelled": probe_cancelled,
        "selection_passed": selected,
        "final_temporary_activation_succeeded": final_activation,
    })
    return NativeAIAimReport(
        unit_name=unit_name,
        opponent_unit_name=opponent_unit_name,
        pilot_name=pilot_name,
        weapon_index=weapon_index,
        pp0_level=pp0,
        is_first=is_first,
        doom_pilot=False,
        baseline_calculation=baseline,
        candidate_calculation=candidate,
        baseline_hit_chance=baseline_hit,
        candidate_hit_chance=candidate_hit,
        opponent_hp=opponent_hp,
        opponent_max_hp=opponent_max_hp,
        attack_type=attack_type,
        hit_gate_passed=hit_gate_passed,
        hit_delta=hit_delta,
        will_delta=will_delta,
        trigger5_delta=trigger5_delta,
        trigger5_multiplier=trigger5_multiplier,
        damaged_target_penalty=damaged_penalty,
        native_score=score,
        score_threshold=20000,
        probe_attempted=True,
        probe_succeeded=probe_succeeded,
        probe_cancelled=probe_cancelled,
        selection_passed=selected,
        final_temporary_activation_succeeded=final_activation,
        native_return_value=selected,
        skip_reason=None if attack_type in (1, 2, 3) else "no attackType hit gate; score decides",
    )
