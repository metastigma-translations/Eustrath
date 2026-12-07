"""Battle-finish state transitions confirmed from the original ARMv7 binary."""
from __future__ import annotations

import base64
import struct
import zlib
from dataclasses import dataclass, field, replace

try:
    from tools.runtime_state import AttackResult, PilotState, RuntimeState, UnitState
except ModuleNotFoundError:  # pragma: no cover - direct script execution
    from runtime_state import AttackResult, PilotState, RuntimeState, UnitState


# Original Pilot.willDeltaForTrigger: table at ARMv7 VA 0x6ad40:
# 34 Pilot IDs × 11 trigger indices, signed 32-bit integers.
_WILL_DELTA_B64 = (
    "eNqVVIsKAyEMq9X7/w++004hhRB6YxNE14tp08dWRDQz63s37LPubU9bAHNO36cTlu3Ms/DGwcfvnDBO7y/59iCGY5v7buTT5c4x"
    "pC35O/kP4q10J7YDa+TL5GRtDTFWMTTBH/836WH+X1fW50KsF/wfe9omMAYtg/xN/A6sB7HPoh8a4Z30c425F2bRO4kd2GnTePlN"
    "k9oE+XPh7xTbsS2qRd5N8sxcXmj6dSf/EE7u5y690yVnb7nUOBfym9+MdFuRM50bntcu/kbR0/Glxvo/wPPGHA/1TitmqBV10fxU"
    "tqA+q2bTSc8sdMwXbavgVW2M1bnINaSvbvgz4ai0TYnh3/UBdxksLw=="
)


def _decode_will_deltas() -> tuple[tuple[int, ...], ...]:
    raw = zlib.decompress(base64.b64decode("".join(_WILL_DELTA_B64)))
    values = struct.unpack("<" + "i" * (34 * 11), raw)
    return tuple(
        tuple(values[pilot_id * 11 : (pilot_id + 1) * 11])
        for pilot_id in range(34)
    )


PILOT_WILL_DELTAS = _decode_will_deltas()


def pilot_will_delta(pilot: PilotState, trigger_index: int) -> int:
    """Mirror Pilot.willDeltaForTrigger: (0xbaf4), table lookup by Pilot ID."""
    if not isinstance(pilot, PilotState):
        raise ValueError("pilot must be a PilotState")
    if (
        isinstance(pilot.pilot_id, bool)
        or not isinstance(pilot.pilot_id, int)
        or not 0 <= pilot.pilot_id < 34
    ):
        raise ValueError(f"Pilot {pilot.name!r} has no valid native pilotId")
    if (
        isinstance(trigger_index, bool)
        or not isinstance(trigger_index, int)
        or not 0 <= trigger_index < 11
    ):
        raise ValueError("will trigger index must be in the native 0..10 range")
    return PILOT_WILL_DELTAS[pilot.pilot_id][trigger_index]


@dataclass(frozen=True)
class WillTriggerApplication:
    unit_name: str
    pilot_name: str | None
    trigger_index: int
    delta: int
    will_power_change_before: int | None
    will_power_change_after: int | None


@dataclass(frozen=True)
class BattleWillSideAdjustment:
    side: str
    attacker_unit_name: str
    target_unit_name: str
    destroyed: bool
    applications: tuple[WillTriggerApplication, ...]


@dataclass(frozen=True)
class BattleFinishWillReport:
    attacker_unit_name: str
    opponent_unit_name: str
    opponent_countered: bool
    primary: BattleWillSideAdjustment
    counter: BattleWillSideAdjustment | None


@dataclass(frozen=True)
class BattleFinishExperienceReport:
    attacker_pilot_name: str | None
    attacker_player_controlled: bool
    opponent_countered: bool
    counter_destroyed: bool | None
    experience_before: int
    experience_after: int
    level_before: int | None
    level_after: int | None
    display_experience: int | None
    experience_suppressed: bool


def prepare_battle_finish_experience(
    state: RuntimeState,
    attacker_unit_name: str,
    attack_result: AttackResult,
    counter_result: AttackResult,
) -> BattleFinishExperienceReport:
    """Mirror Battle.finishBattle's player-Pilot XP transfer/display branch.

    When the attacking Pilot is player-controlled and a counter result exists,
    the counter result's experience and level words replace the main result's
    words. If that counter result destroyed the attacking Unit, experience is
    then set to -1 to suppress the FieldScreen.setExperience: animation.
    A missing Pilot receives Objective-C nil-message behavior (not player
    controlled). A known Pilot's unset BOOL is its native zero/default false.
    This does not award Pilot experience; Battle.battleSceneFinished later
    commits the selected AttackResult through applyAttackResult:by:target:.
    """
    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    if not isinstance(attack_result, AttackResult):
        raise ValueError("Battle.attackResult is not a native AttackResult")
    if not isinstance(counter_result, AttackResult):
        raise ValueError("Battle.counterResult is not a native AttackResult")
    attacker = state.units.get(attacker_unit_name)
    if attacker is None:
        raise ValueError(f"Battle.attackUnit {attacker_unit_name!r} is not loaded")

    pilot: PilotState | None = None
    if attacker.pilot_name is not None:
        pilot = state.pilots.get(attacker.pilot_name)
        if pilot is None:
            raise ValueError(
                f"attacking Unit {attacker_unit_name!r} references unloaded Pilot "
                f"{attacker.pilot_name!r}"
            )
    player_controlled = pilot is not None and pilot.player_controlled is True
    experience_before = _require_i32(
        attack_result.experience, "Battle.attackResult.experience"
    )
    level_before = attack_result.level
    countered = _require_i32(
        counter_result.damage, "Battle.counterResult.damage / opponentCountered word"
    ) >= 0
    counter_destroyed: bool | None = None

    if player_controlled and countered:
        # The native caller reads the reverse result only after
        # opponentCountered (counterResult.damage >= 0) is true. When the
        # no-counter sentinel is negative, the rest of that zero-initialized
        # AttackResult is not a valid result and must not be inspected.
        attack_result.experience = _require_i32(
            counter_result.experience, "Battle.counterResult.experience"
        )
        attack_result.level = _require_i32(
            counter_result.level, "Battle.counterResult.level"
        )
        if not isinstance(counter_result.destroyed, bool):
            raise ValueError("Battle.counterResult.destroyed flag is unknown")
        counter_destroyed = counter_result.destroyed
        if counter_destroyed:
            attack_result.experience = -1

    experience_after = _require_i32(
        attack_result.experience, "Battle.attackResult.experience after finish"
    )
    display = (
        experience_after
        if experience_after != -1 and experience_after > 0 else None
    )
    return BattleFinishExperienceReport(
        attacker_pilot_name=pilot.name if pilot is not None else None,
        attacker_player_controlled=player_controlled,
        opponent_countered=countered,
        counter_destroyed=counter_destroyed,
        experience_before=experience_before,
        experience_after=experience_after,
        level_before=level_before,
        level_after=attack_result.level,
        display_experience=display,
        experience_suppressed=experience_after == -1,
    )


@dataclass(frozen=True)
class _PlannedTrigger:
    side: str
    unit_name: str
    pilot: PilotState | None
    trigger_index: int
    delta: int


def _require_i32(value: object, description: str) -> int:
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or not -(1 << 31) <= value <= (1 << 31) - 1
    ):
        raise ValueError(f"{description} must be a signed 32-bit integer")
    return value


def _pilot_for_unit(state: RuntimeState, unit: UnitState) -> PilotState | None:
    if unit.pilot_name is None:
        return None
    pilot = state.pilots.get(unit.pilot_name)
    if pilot is None:
        raise ValueError(
            f"Unit {unit.name!r} references unloaded Pilot {unit.pilot_name!r}"
        )
    return pilot


def _native_units_are_allies(
    state: RuntimeState, first: UnitState, second: UnitState
) -> bool:
    """Mirror Unit.isAllyUnit: -> Pilot.isAlly: (faction equality).

    The native Unit method returns false if either Unit has no mounted Pilot.
    Pilot.isAlly: compares the two mounted Pilots' faction fields directly.
    """
    first_pilot = _pilot_for_unit(state, first)
    if first_pilot is None:
        return False
    second_pilot = _pilot_for_unit(state, second)
    if second_pilot is None:
        return False
    first_faction = first_pilot.faction
    second_faction = second_pilot.faction
    if first_faction not in (0, 1) or second_faction not in (0, 1):
        raise ValueError("cannot classify native Pilot.isAlly: with unknown faction")
    return first_faction == second_faction


def _plan_side(
    state: RuntimeState,
    side: str,
    attacker_unit_name: str,
    target_unit_name: str,
    result: AttackResult,
) -> tuple[_PlannedTrigger, ...]:
    if not isinstance(result, AttackResult):
        raise ValueError(f"{side} Battle result is not a native AttackResult")
    damage = _require_i32(result.damage, f"{side} AttackResult.damage")
    if not isinstance(result.destroyed, bool):
        raise ValueError(f"{side} AttackResult.destroyed flag is unknown")
    attacker = state.units.get(attacker_unit_name)
    target = state.units.get(target_unit_name)
    if attacker is None or target is None:
        missing = attacker_unit_name if attacker is None else target_unit_name
        raise ValueError(f"{side} Battle will adjustment references unloaded Unit {missing!r}")

    planned: list[_PlannedTrigger] = []
    if result.destroyed:
        attacker_pilot = _pilot_for_unit(state, attacker)
        planned.append(_PlannedTrigger(
            side, attacker.name, attacker_pilot, 7,
            pilot_will_delta(attacker_pilot, 7) if attacker_pilot is not None else 0,
        ))
        for live_name in state.stage.live_units:
            if live_name == attacker_unit_name:
                continue
            live_unit = state.units.get(live_name)
            if live_unit is None:
                raise ValueError(
                    f"live Unit {live_name!r} has no UnitState during destroyed-Will scan"
                )
            if _native_units_are_allies(state, attacker, live_unit):
                live_pilot = _pilot_for_unit(state, live_unit)
                planned.append(_PlannedTrigger(
                    side, live_unit.name, live_pilot, 8,
                    pilot_will_delta(live_pilot, 8) if live_pilot is not None else 0,
                ))
        return tuple(planned)

    if damage != 0:
        if not isinstance(result.critical, bool):
            raise ValueError(f"{side} AttackResult.critical flag is unknown")
        attacker_index, target_index = (2, 6) if result.critical else (1, 5)
    else:
        if not isinstance(result.hit, bool):
            raise ValueError(f"{side} AttackResult.hit flag is unknown")
        attacker_index, target_index = 0, (4 if result.hit else 3)

    attacker_pilot = _pilot_for_unit(state, attacker)
    target_pilot = _pilot_for_unit(state, target)
    planned.append(_PlannedTrigger(
        side, attacker.name, attacker_pilot, attacker_index,
        pilot_will_delta(attacker_pilot, attacker_index) if attacker_pilot is not None else 0,
    ))
    planned.append(_PlannedTrigger(
        side, target.name, target_pilot, target_index,
        pilot_will_delta(target_pilot, target_index) if target_pilot is not None else 0,
    ))
    return tuple(planned)


def _commit_will_triggers(
    planned: tuple[_PlannedTrigger, ...],
) -> tuple[WillTriggerApplication, ...]:
    simulated: dict[int, int] = {}
    records: list[WillTriggerApplication] = []
    for trigger in planned:
        if trigger.pilot is None:
            records.append(WillTriggerApplication(
                trigger.unit_name, None, trigger.trigger_index, 0, None, None
            ))
            continue
        pilot = trigger.pilot
        identity = id(pilot)
        before = simulated.get(
            identity,
            _require_i32(pilot.will_power_change, f"Pilot {pilot.name!r}.willPowerChange"),
        )
        after_unsigned = (before + trigger.delta) & 0xFFFFFFFF
        after = (
            after_unsigned - 0x100000000
            if after_unsigned & 0x80000000 else after_unsigned
        )
        simulated[identity] = after
        records.append(WillTriggerApplication(
            trigger.unit_name, pilot.name, trigger.trigger_index,
            trigger.delta, before, after,
        ))
    for trigger in planned:
        if trigger.pilot is not None:
            trigger.pilot.will_power_change = simulated[id(trigger.pilot)]
    return tuple(records)


def apply_battle_finish_will_adjustments(
    state: RuntimeState,
    attacker_unit_name: str,
    opponent_unit_name: str,
    attack_result: AttackResult,
    counter_result: AttackResult,
) -> BattleFinishWillReport:
    """Mirror both GameStage.adjustWillAfterAttackBy:target:result: calls.

    Battle.finishBattle (ARMv7 0x279e4..0x27c7c) always applies the primary
    result from attackUnit to opponentUnit. If opponentCountered is true
    (counterResult.damage >= 0), it then applies the counter result in reverse.

    Trigger rules from GameStage.adjustWillAfterAttackBy:target:result:
      * destroyed: attacker trigger 7; every other currently-live Unit that
        Unit.isAllyUnit: identifies as the same faction gets trigger 8;
      * nonzero damage: critical -> attacker/target triggers 2/6;
        noncritical -> 1/5;
      * zero damage: attacker trigger 0; target trigger 4 on hit, 3 on miss.

    This changes Pilot.willPowerChange only. It does not flush the accumulated
    value into current Will; the native finish-turn path does that separately.
    The liveUnits collection should already reflect the preceding kill-event
    branch in Battle.finishBattle.
    """
    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    if not isinstance(state.stage.live_units, list):
        raise ValueError("GameStage.liveUnits must be a list")
    if not isinstance(attacker_unit_name, str) or not attacker_unit_name:
        raise ValueError("Battle.attackUnit is unknown")
    if not isinstance(opponent_unit_name, str) or not opponent_unit_name:
        raise ValueError("Battle.opponentUnit is unknown")

    primary_plan = _plan_side(
        state, "primary", attacker_unit_name, opponent_unit_name, attack_result
    )
    countered = _require_i32(
        counter_result.damage if isinstance(counter_result, AttackResult) else None,
        "Battle.counterResult.damage / opponentCountered word",
    ) >= 0
    counter_plan = (
        _plan_side(
            state, "counter", opponent_unit_name, attacker_unit_name, counter_result
        )
        if countered else ()
    )

    # Validate every accumulated field before the first native-style mutation.
    for trigger in primary_plan + counter_plan:
        if trigger.pilot is not None:
            _require_i32(
                trigger.pilot.will_power_change,
                f"Pilot {trigger.pilot.name!r}.willPowerChange",
            )

    primary_records = _commit_will_triggers(primary_plan)
    counter_records = _commit_will_triggers(counter_plan) if countered else ()
    primary = BattleWillSideAdjustment(
        "primary", attacker_unit_name, opponent_unit_name,
        bool(attack_result.destroyed), primary_records,
    )
    counter = BattleWillSideAdjustment(
        "counter", opponent_unit_name, attacker_unit_name,
        bool(counter_result.destroyed), counter_records,
    ) if countered else None
    return BattleFinishWillReport(
        attacker_unit_name, opponent_unit_name, countered, primary, counter
    )


@dataclass(frozen=True)
class AreaAttackWillPlan:
    attacker_unit_name: str
    target_unit_name: str
    destroyed: bool
    triggers: tuple[_PlannedTrigger, ...]


def prepare_area_attack_will_adjustment(
    state: RuntimeState,
    attacker_unit_name: str,
    target_unit_name: str,
    result: AttackResult,
    *,
    target_will_be_removed: bool = False,
) -> AreaAttackWillPlan:
    """Validate one native area-result Will adjustment without mutating state.

    When a hit destroys the target, processAreaAttackResult: first calls
    processKillWithSubject:object:, and only then calls adjustWillAfterAttack:.
    That kill removes the target from liveUnits before the trigger-8 ally scan.
    This preflight option models the post-kill list while validating, allowing
    callers to perform the kill transition before committing the planned Will.
    """
    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    planned_state = state
    if target_will_be_removed:
        shadow_stage = replace(
            state.stage,
            live_units=[
                name for name in state.stage.live_units
                if name != target_unit_name
            ],
        )
        planned_state = RuntimeState(
            stage=shadow_stage,
            units=state.units,
            pilots=state.pilots,
            flags=state.flags,
            scene_events=state.scene_events,
        )
    triggers = _plan_side(
        planned_state, "area", attacker_unit_name, target_unit_name, result
    )
    for trigger in triggers:
        if trigger.pilot is not None:
            _require_i32(
                trigger.pilot.will_power_change,
                f"Pilot {trigger.pilot.name!r}.willPowerChange",
            )
    return AreaAttackWillPlan(
        attacker_unit_name=attacker_unit_name,
        target_unit_name=target_unit_name,
        destroyed=bool(result.destroyed),
        triggers=triggers,
    )


def commit_area_attack_will_adjustment(
    plan: AreaAttackWillPlan,
) -> BattleWillSideAdjustment:
    """Commit a previously validated area-result Will trigger plan."""
    if not isinstance(plan, AreaAttackWillPlan):
        raise ValueError("plan must be an AreaAttackWillPlan")
    for trigger in plan.triggers:
        if trigger.pilot is not None:
            _require_i32(
                trigger.pilot.will_power_change,
                f"Pilot {trigger.pilot.name!r}.willPowerChange",
            )
    applications = _commit_will_triggers(plan.triggers)
    return BattleWillSideAdjustment(
        "area",
        plan.attacker_unit_name,
        plan.target_unit_name,
        plan.destroyed,
        applications,
    )


def apply_area_attack_will_adjustment(
    state: RuntimeState,
    attacker_unit_name: str,
    target_unit_name: str,
    result: AttackResult,
) -> BattleWillSideAdjustment:
    """Plan and commit one GameStage.adjustWillAfterAttackBy:target:result: call."""
    return commit_area_attack_will_adjustment(
        prepare_area_attack_will_adjustment(
            state, attacker_unit_name, target_unit_name, result
        )
    )
