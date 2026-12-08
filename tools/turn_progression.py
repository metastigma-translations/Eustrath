"""Evidence-backed unit effects from the tail of GameStage.finishTurn.

This module deliberately models only the active-unit accounting branch. Attack
resolution, turn-result UI, user-touch waits, and scene-event flushing remain
separate runtime responsibilities.
"""
from __future__ import annotations

import math
import struct
from dataclasses import dataclass
from functools import cmp_to_key

from tools.battle_finish import pilot_will_delta
from tools.combat_resources import AreaWeaponClassification, unit_is_area_weapon
from tools.event_dispatch import collect_moved_events
from tools.pilot_info import (
    PilotWillPowerFlushReport,
    flush_pilot_will_power_change,
    pilot_move_pp_used,
    pilot_turn_pp_used,
)
from tools.runtime_state import RuntimeState
from tools.unit_movement_stats import active_pp_level, calculate_max_energy


@dataclass(frozen=True)
class FinishTurnUnitEffects:
    active_unit: str | None
    moved_event_lines: tuple[int | None, ...] = ()
    movement_pp_flag_cleared: bool = False
    action_gauge_cost: float | None = None
    action_gauge_before: float | None = None
    action_gauge_after: float | None = None
    action_gauge_suppressed_by_pp13: bool = False
    will_trigger_index: int | None = None
    will_power_change_delta: int | None = None
    will_power_change_before: int | None = None
    will_power_change_after: int | None = None


def _float32(value: object, description: str) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{description} must be a finite number")
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{description} must be a finite number") from exc
    if not math.isfinite(number):
        raise ValueError(f"{description} must be a finite number")
    try:
        result = struct.unpack("<f", struct.pack("<f", number))[0]
    except (OverflowError, struct.error) as exc:
        raise ValueError(f"{description} is outside the native float32 range") from exc
    if not math.isfinite(result):
        raise ValueError(f"{description} is outside the native float32 range")
    return result


@dataclass(frozen=True)
class UnitBecameActiveReport:
    unit_name: str
    max_energy: int
    current_energy_before: int
    energy_recovery: int
    current_energy_after: int


@dataclass(frozen=True)
class TurnStartReport:
    active_unit: str
    pilot_name: str | None
    became_active: UnitBecameActiveReport
    turn_pp_flags_cleared: tuple[int, ...]
    player_controlled: bool
    auto_play_mode: bool | None
    dispatch_selector: str
    action_flags_reset: bool
    wait_condition_prepared: bool


def _signed_int32(value: int) -> int:
    value &= 0xFFFFFFFF
    return value - 0x100000000 if value & 0x80000000 else value


def _plan_unit_became_active(
    state: RuntimeState, unit_name: str
) -> UnitBecameActiveReport:
    """Calculate native Unit.becameActive energy recovery without mutating state."""
    unit = state.units.get(unit_name)
    if unit is None:
        raise ValueError(f"active Unit {unit_name!r} is not loaded")
    current = unit.current_energy
    if isinstance(current, bool) or not isinstance(current, int):
        raise ValueError(f"active Unit {unit_name!r} currentEnergy is unknown")
    if not -(1 << 31) <= current < (1 << 31):
        raise ValueError(f"active Unit {unit_name!r} currentEnergy is outside int32")

    maximum = calculate_max_energy(state, unit_name)
    if isinstance(maximum, bool) or not isinstance(maximum, int):
        raise ValueError(f"active Unit {unit_name!r} maxEnergy is invalid")
    if not -(1 << 31) <= maximum < (1 << 31):
        raise ValueError(f"active Unit {unit_name!r} maxEnergy is outside int32")

    # ARMv7 code adds 15 then arithmetic-shifts right by four, i.e. ceil(max/16)
    # for the normal nonnegative maxEnergy range. Keep the 32-bit add behavior.
    recovery = _signed_int32(maximum + 15) >> 4
    updated = _signed_int32(current + recovery)
    if updated > maximum:
        updated = maximum

    return UnitBecameActiveReport(
        unit_name=unit_name,
        max_energy=maximum,
        current_energy_before=current,
        energy_recovery=recovery,
        current_energy_after=updated,
    )


def apply_unit_became_active(
    state: RuntimeState, unit_name: str
) -> UnitBecameActiveReport:
    """Apply Unit.becameActive (ARMv7 0xe658): recover ceil(maxEnergy / 16)."""
    report = _plan_unit_became_active(state, unit_name)
    state.units[unit_name].current_energy = report.current_energy_after
    return report


def prepare_active_unit_turn(
    state: RuntimeState,
    *,
    auto_play_mode: bool | None = None,
) -> TurnStartReport:
    """Mirror the state-changing and dispatch-selection prefix of GameStage.playATurn.

    Native order:
      1. activeUnit.becameActive (one-sixteenth max EN, rounded upward);
      2. unless isResuming, active Pilot.turnPPUsed (clear PP flags 5, 8, 13);
      3. reset didMove/didAttack/didRepair;
      4. prepare turnFinishedCondition;
      5. choose startPlayerTurn or runNonPlayerTurn.

    UI/player scripts and AI callbacks are returned as a dispatch request only;
    this helper never pretends that an action callback has executed.
    """
    stage = state.stage
    # The touch/result flags below are headless one-turn bookkeeping. They
    # remain set after the final hide callback so duplicate finishTurn calls
    # can be rejected. A new playATurn cycle may consume that completed phase,
    # but must not overtake an unfinished user-touch presentation.
    if (
        stage.turn_presentation_completed is not True
        and (
            stage.user_touch_wait_prepared is True
            or stage.turn_results_shown is True
        )
    ):
        raise ValueError(
            "previous turn user-touch presentation must complete before the next active turn"
        )
    active_name = stage.active_unit
    if not isinstance(active_name, str) or not active_name:
        raise ValueError("GameStage.activeUnit must be a non-empty unit name")
    if type(stage.is_resuming) is not bool:
        raise ValueError("GameStage.isResuming state is unknown")

    unit = state.units.get(active_name)
    if unit is None:
        raise ValueError(f"active Unit {active_name!r} is not loaded")
    pilot = None
    if unit.pilot_name is not None:
        pilot = state.pilots.get(unit.pilot_name)
        if pilot is None:
            raise ValueError(
                f"active Unit {active_name!r} references unloaded Pilot "
                f"{unit.pilot_name!r}"
            )

    player_controlled = False
    if pilot is not None:
        if type(pilot.player_controlled) is not bool:
            raise ValueError(
                f"Pilot {pilot.name!r} player-controlled state is unknown"
            )
        player_controlled = pilot.player_controlled

    if player_controlled:
        if type(auto_play_mode) is not bool:
            raise ValueError(
                "DarkTouch.autoPlayMode must be supplied for a player-controlled Pilot"
            )
        dispatch = "runNonPlayerTurn" if auto_play_mode else "startPlayerTurn"
    else:
        dispatch = "runNonPlayerTurn"

    # Preflight EN and PP data before any of the playATurn state is committed.
    became_active = _plan_unit_became_active(state, active_name)
    if pilot is not None and not stage.is_resuming:
        flags = pilot.pp_flags
        if flags is None or len(flags) != 15:
            raise ValueError(
                f"Pilot {pilot.name!r} needs a decoded 15-entry PP flag array"
            )
        for index, value in enumerate(flags):
            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or not 0 <= value <= 255
            ):
                raise ValueError(
                    f"Pilot {pilot.name!r} pp_flags[{index}] is not an unsigned byte"
                )

    # Commit in the same order as native GameStage.playATurn.
    unit.current_energy = became_active.current_energy_after
    pp_cleared = (
        pilot_turn_pp_used(pilot)
        if pilot is not None and not stage.is_resuming else ()
    )
    stage.did_move = False
    stage.did_attack = False
    stage.did_repair = False
    stage.turn_finished_condition_signaled = False
    # Consume the previous completed turn's headless UI wait/presentation
    # generation. The next finishTurn call will prepare a fresh user-touch
    # condition and result panel; an uncompleted generation is rejected above.
    stage.user_touch_condition_signaled = False
    stage.user_touch_wait_prepared = False
    stage.turn_results_shown = False
    stage.turn_presentation_completed = False

    return TurnStartReport(
        active_unit=active_name,
        pilot_name=pilot.name if pilot is not None else None,
        became_active=became_active,
        turn_pp_flags_cleared=pp_cleared,
        player_controlled=player_controlled,
        auto_play_mode=auto_play_mode if player_controlled else None,
        dispatch_selector=dispatch,
        action_flags_reset=True,
        wait_condition_prepared=True,
    )


def apply_finish_turn_unit_effects(state: RuntimeState) -> FinishTurnUnitEffects:
    """Apply the state-changing active-Unit tail of native GameStage.finishTurn.

    After attack/area resolution the native method:
      * dispatches collectMovedWithUnit:toCell: and Pilot.movePPUsed when
        didMove is true; Pilot.movePPUsed clears only PP flag 10;
      * charges 8000.0 after a move-only turn, 10000.0 when attack or repair
        occurred (including move plus attack/repair), and 6000.0 when no action
        flag is set;
      * in the no-action branch, calls Unit.triggerWillPowerChange: with native
        trigger index 10 before decreasing the action gauge;
      * lets Unit.decreaseActionGauge: suppress the decrement when
        Pilot.activePPLevel:13 is nonzero.

    Turn-result presentation, the user-touch wait, music shutdown, and scene
    event flushing are separate finishTurn responsibilities.
    """

    stage = state.stage
    active_name = stage.active_unit
    if active_name is None:
        return FinishTurnUnitEffects(active_unit=None)
    if not isinstance(active_name, str) or not active_name:
        raise ValueError("GameStage.activeUnit must be a non-empty unit name")

    flags = (stage.did_move, stage.did_attack, stage.did_repair)
    if any(type(flag) is not bool for flag in flags):
        raise ValueError(
            "finishTurn requires known did_move, did_attack, and did_repair flags"
        )
    did_move, did_attack, did_repair = flags

    unit = state.units.get(active_name)
    if unit is None:
        raise ValueError(f"active Unit {active_name!r} is not loaded")

    gauge_before = _float32(unit.action_gauge, f"{active_name}.actionGauge")

    # ARMv7 GameStage.finishTurn branches by action type:
    # move + attack/repair -> 10000; attack or repair -> 10000;
    # move only -> 8000; no action -> Will trigger 10, then 6000.
    if did_move and not (did_attack or did_repair):
        action_cost = 8000.0
    elif did_move or did_attack or did_repair:
        action_cost = 10000.0
    else:
        action_cost = 6000.0

    pilot = None
    pp13_active = 0
    will_delta = None
    will_before = None
    will_after = None
    will_trigger_index = 10 if not (did_move or did_attack or did_repair) else None
    if unit.pilot_name is not None:
        pilot = state.pilots.get(unit.pilot_name)
        if pilot is None:
            raise ValueError(
                f"active Unit {active_name!r} references unloaded Pilot "
                f"{unit.pilot_name!r}"
            )
        # Unit.decreaseActionGauge: sends activePPLevel:13 to its Pilot.
        pp13_active = active_pp_level(state, pilot.name, 13)
        if will_trigger_index is not None:
            will_before = pilot.will_power_change
            if (
                isinstance(will_before, bool)
                or not isinstance(will_before, int)
                or not -(1 << 31) <= will_before < (1 << 31)
            ):
                raise ValueError(
                    f"Pilot {pilot.name!r}.willPowerChange must be a signed 32-bit integer"
                )
            # Preflight the native trigger lookup before mutating queue/PP state.
            will_delta = pilot_will_delta(pilot, will_trigger_index)
            will_after = _signed_int32(will_before + will_delta)

    if did_move:
        if unit.cell_position is None:
            raise ValueError(
                f"active Unit {active_name!r} moved but has no resolved cellPosition"
            )
        if pilot is not None:
            pp_flags = pilot.pp_flags
            if pp_flags is None or len(pp_flags) != 15:
                raise ValueError(
                    f"Pilot {pilot.name!r} needs a decoded 15-entry PP flag array "
                    "before movePPUsed can be applied"
                )
            flag10 = pp_flags[10]
            if isinstance(flag10, bool) or not isinstance(flag10, int) or not 0 <= flag10 <= 255:
                raise ValueError(
                    f"Pilot {pilot.name!r} PP flag 10 is not an unsigned byte"
                )

    # Keep the native order: moved callback, Pilot.movePPUsed, idle Will
    # trigger, then action-gauge decrement.
    moved_events = (
        collect_moved_events(state, active_name, unit.cell_position)
        if did_move else []
    )

    movement_pp_cleared = False
    if did_move and pilot is not None:
        pilot_move_pp_used(pilot)
        movement_pp_cleared = True

    if will_trigger_index is not None and pilot is not None:
        # Unit.triggerWillPowerChange: forwards to Pilot.triggerWillPowerChange:
        # using Pilot.willDeltaForTrigger: index 10, with native int32 wrap.
        pilot.will_power_change = will_after

    suppressed = pp13_active != 0
    if suppressed:
        gauge_after = gauge_before
    else:
        gauge_after = _float32(
            gauge_before - action_cost,
            f"{active_name}.actionGauge after finishTurn",
        )
        unit.action_gauge = gauge_after

    return FinishTurnUnitEffects(
        active_unit=active_name,
        moved_event_lines=tuple(event.get("source_line") for event in moved_events),
        movement_pp_flag_cleared=movement_pp_cleared,
        action_gauge_cost=action_cost,
        action_gauge_before=gauge_before,
        action_gauge_after=gauge_after,
        action_gauge_suppressed_by_pp13=suppressed,
        will_trigger_index=will_trigger_index if pilot is not None else None,
        will_power_change_delta=will_delta,
        will_power_change_before=will_before,
        will_power_change_after=will_after,
    )



@dataclass(frozen=True)
class UnitTurnResultWillFlush:
    unit_name: str
    pilot_name: str
    report: PilotWillPowerFlushReport


@dataclass(frozen=True)
class TurnResultsFlushReport:
    flushed: tuple[UnitTurnResultWillFlush, ...]
    display_requests: tuple[str, ...]


def flush_live_unit_will_power_changes(state: RuntimeState) -> TurnResultsFlushReport:
    """Mirror GameStage.showTurnResults -> Unit.flushAndShowWillPowerChange.

    Each live Unit forwards to its Pilot.flushWillPowerChange, then asks its
    UnitSprite to show only the actually applied (post-clamp) Will delta.
    The headless core applies the Pilot state changes and reports display
    requests separately; it never creates sprites or performs animation.
    """
    live_units = state.stage.live_units
    if not isinstance(live_units, list):
        raise ValueError("GameStage.liveUnits must be a list")

    flushed: list[UnitTurnResultWillFlush] = []
    display_requests: list[str] = []
    for unit_name in live_units:
        if not isinstance(unit_name, str) or not unit_name:
            raise ValueError("GameStage.liveUnits contains an invalid Unit name")
        unit = state.units.get(unit_name)
        if unit is None:
            raise ValueError(f"GameStage.liveUnits references unloaded Unit {unit_name!r}")
        if unit.pilot_name is None:
            continue
        pilot = state.pilots.get(unit.pilot_name)
        if pilot is None:
            raise ValueError(
                f"Unit {unit_name!r} references unloaded Pilot {unit.pilot_name!r}"
            )
        report = flush_pilot_will_power_change(pilot)
        flushed.append(UnitTurnResultWillFlush(unit_name, pilot.name, report))
        if report.displayed_change != 0:
            display_requests.append(unit_name)
    return TurnResultsFlushReport(tuple(flushed), tuple(display_requests))


def prepare_waiting_user_touch(state: RuntimeState) -> None:
    """Mirror GameStage.prepareWaitingUserTouch -> BooleanCondition.prepareWaiting."""
    stage = state.stage
    if type(stage.user_touch_condition_signaled) is not bool:
        raise ValueError("GameStage userTouchCondition predicate is unknown")
    stage.user_touch_condition_signaled = False
    stage.user_touch_wait_prepared = True
    stage.turn_results_shown = False
    stage.turn_presentation_completed = False


def mark_turn_results_shown(state: RuntimeState) -> None:
    """Record completion of the headless showTurnResults state/presentation phase."""
    stage = state.stage
    if stage.user_touch_wait_prepared is not True:
        raise ValueError("prepareWaitingUserTouch must run before showTurnResults")
    if stage.turn_results_shown:
        raise ValueError("showTurnResults has already run for this turn")
    stage.turn_results_shown = True


def signal_user_touch(state: RuntimeState) -> None:
    """Mirror GameStage.signalUserTouch -> BooleanCondition.signal."""
    stage = state.stage
    if stage.user_touch_wait_prepared is not True:
        raise ValueError("prepareWaitingUserTouch must run before signalUserTouch")
    if stage.turn_results_shown is not True:
        raise ValueError("showTurnResults must run before signalUserTouch")
    if stage.turn_presentation_completed:
        raise ValueError("turn presentation has already completed")
    stage.user_touch_condition_signaled = True


def wait_for_user_touch_signal(state: RuntimeState) -> bool:
    """Nonblocking readiness check for native waitForUserTouch."""
    if type(state.stage.user_touch_condition_signaled) is not bool:
        raise ValueError("GameStage userTouchCondition predicate is unknown")
    return state.stage.user_touch_condition_signaled


@dataclass(frozen=True)
class ActiveUnitSelectionReport:
    """Result of the native GameStage.findNextActiveUnit pass."""

    active_unit: str | None
    ordered_units: tuple[str, ...]
    remaining_turn: float | None
    time_tick: float | None
    stage_time: float | None
    game_over: bool
    stage_over: bool


@dataclass(frozen=True)
class FinishTurnCombatBranchReport:
    did_attack: bool
    active_unit: str | None
    weapon_index: int | None
    weapon_classification: AreaWeaponClassification | None
    dispatch_selector: str | None
    supported_here: bool
    unsupported_reason: str | None = None


def select_finish_turn_combat_branch(
    state: RuntimeState,
) -> FinishTurnCombatBranchReport:
    """Mirror the combat branch at the start of GameStage.finishTurn (0x1da60).

    When didAttack is false, GameStage skips its battle-finalization branch.
    Otherwise it sends activeUnit.isAreaWeapon:activeWeapon: area weapons go
    to finishAreaAttack; all other weapons send finishBattle to the active
    Battle object. The Tianerx Optimus area selector and Arch Thunder caller are reconstructed.
    """
    did_attack = state.stage.did_attack
    if type(did_attack) is not bool:
        raise ValueError("GameStage.didAttack state is unknown")
    if not did_attack:
        return FinishTurnCombatBranchReport(
            did_attack=False,
            active_unit=state.stage.active_unit,
            weapon_index=state.stage.active_weapon,
            weapon_classification=None,
            dispatch_selector=None,
            supported_here=True,
        )

    active_name = state.stage.active_unit
    if not isinstance(active_name, str) or not active_name:
        raise ValueError("GameStage.activeUnit is required when didAttack is true")
    weapon_index = state.stage.active_weapon
    if isinstance(weapon_index, bool) or not isinstance(weapon_index, int):
        raise ValueError("GameStage.activeWeapon is unknown for an attack turn")

    classification = unit_is_area_weapon(state, active_name, weapon_index)
    if classification.is_area_weapon:
        return FinishTurnCombatBranchReport(
            did_attack=True,
            active_unit=active_name,
            weapon_index=weapon_index,
            weapon_classification=classification,
            dispatch_selector="finishAreaAttack",
            supported_here=True,
        )

    return FinishTurnCombatBranchReport(
        did_attack=True,
        active_unit=active_name,
        weapon_index=weapon_index,
        weapon_classification=classification,
        dispatch_selector="finishBattle",
        supported_here=True,
    )


def _float32_ieee(value: float) -> float:
    """Round a native VFP float operation to binary32, preserving NaN/inf."""
    try:
        return struct.unpack("<f", struct.pack("<f", float(value)))[0]
    except (OverflowError, struct.error):
        return math.copysign(math.inf, float(value))


def _unit_agility(state: RuntimeState, unit_name: str) -> int:
    """Mirror Unit.agility and Pilot.agility, including boss delegation."""
    unit = state.units.get(unit_name)
    if unit is None:
        raise ValueError(f"live Unit {unit_name!r} is not loaded")

    pilot_unit = unit
    if unit.boss_unit_name is not None:
        pilot_unit = state.units.get(unit.boss_unit_name)
        if pilot_unit is None:
            raise ValueError(
                f"Unit {unit_name!r} references unloaded boss Unit "
                f"{unit.boss_unit_name!r}"
            )

    pilot_name = pilot_unit.pilot_name
    if pilot_name is None:
        return 0
    pilot = state.pilots.get(pilot_name)
    if pilot is None:
        raise ValueError(
            f"Unit {unit_name!r} resolves to unloaded Pilot {pilot_name!r}"
        )
    base = pilot.ability.agility
    if isinstance(base, bool) or not isinstance(base, int) or not -32768 <= base <= 32767:
        raise ValueError(f"Pilot {pilot_name!r} agility is not a signed 16-bit value")

    pp8 = active_pp_level(state, pilot_name, 8)
    product = base * pp8
    # Native signed integer division truncates toward zero.
    pp_bonus = (abs(product) // 5) * (-1 if product < 0 else 1)
    return base + pp_bonus


def _remaining_turn(state: RuntimeState, unit_name: str) -> float:
    """Mirror Unit.remainingTurn: float32((10000 - actionGauge) / agility)."""
    unit = state.units.get(unit_name)
    if unit is None:
        raise ValueError(f"live Unit {unit_name!r} is not loaded")
    gauge = _float32(unit.action_gauge, f"{unit_name}.actionGauge")
    distance = _float32(10000.0 - gauge, f"{unit_name}.remainingTurn numerator")
    agility = _unit_agility(state, unit_name)
    if agility == 0:
        if distance == 0.0:
            return math.nan
        return math.copysign(math.inf, distance)
    return _float32_ieee(distance / float(agility))


def _unit_time_elapsed(
    state: RuntimeState, unit_name: str, elapsed: float
) -> tuple[float, float, int | None]:
    """Mirror Unit.timeElapsed: action gauge rises; positive stay time falls."""
    unit = state.units.get(unit_name)
    if unit is None:
        raise ValueError(f"live Unit {unit_name!r} is not loaded")
    gauge = _float32(unit.action_gauge, f"{unit_name}.actionGauge")
    stay = _float32(unit.stay_until_time, f"{unit_name}.stayUntilTime")
    tick = _float32_ieee(elapsed)
    agility = _unit_agility(state, unit_name)

    tick_times_agility = _float32_ieee(tick * float(agility))
    gauge_after = _float32_ieee(gauge + tick_times_agility)

    move_pattern = unit.move_pattern
    stay_after = stay
    if stay > 0.0:
        stay_after = _float32_ieee(stay - tick)
        if not stay_after > 0.0:
            stay_after = 0.0
            if move_pattern == 5:
                move_pattern = 1

    return gauge_after, stay_after, move_pattern


def select_next_active_unit(state: RuntimeState) -> ActiveUnitSelectionReport:
    """Mirror native player-presence check, active-unit ordering and time step.

    liveUnits is sorted in place using Unit.compareActionOrder:. The selected
    Unit remainingTurn becomes GameStage.timeTick, is added to stageTime, and
    is passed as an NSNumber to Unit.timeElapsed: for every live Unit.
    """
    stage = state.stage
    if not isinstance(stage.live_units, list):
        raise ValueError("GameStage.liveUnits must be a list")
    names = list(stage.live_units)
    if any(not isinstance(name, str) or not name for name in names):
        raise ValueError("GameStage.liveUnits contains an invalid Unit name")

    has_player_pilot = False
    for name in names:
        unit = state.units.get(name)
        if unit is None:
            raise ValueError(f"GameStage.liveUnits references unloaded Unit {name!r}")
        if unit.pilot_name is None:
            continue
        pilot = state.pilots.get(unit.pilot_name)
        if pilot is None:
            raise ValueError(
                f"live Unit {name!r} references unloaded Pilot {unit.pilot_name!r}"
            )
        if type(pilot.player_controlled) is not bool:
            raise ValueError(
                f"Pilot {pilot.name!r} player-controlled state is unknown"
            )
        has_player_pilot = has_player_pilot or pilot.player_controlled

    if not has_player_pilot:
        stage.is_game_over = True

    stage_over = bool(
        stage.next_scenario_name is not None
        or stage.ending_name is not None
        or stage.is_game_over is True
        or (stage.stop_command or 0) != 0
    )
    if stage_over:
        return ActiveUnitSelectionReport(
            active_unit=None,
            ordered_units=tuple(names),
            remaining_turn=None,
            time_tick=stage.time_tick,
            stage_time=stage.stage_time,
            game_over=stage.is_game_over is True,
            stage_over=True,
        )

    if not names:
        raise ValueError("GameStage has no live Units but is not marked stage-over")

    values = {name: _remaining_turn(state, name) for name in names}

    def compare_names(left: str, right: str) -> int:
        left_time = values[left]
        right_time = values[right]
        if left_time < right_time:
            return -1
        if left_time > right_time:
            return 1
        return (left > right) - (left < right)

    ordered = sorted(names, key=cmp_to_key(compare_names))
    selected = ordered[0]
    elapsed = _float32_ieee(values[selected])
    old_stage_time = _float32(stage.stage_time, "GameStage.stageTime")
    new_stage_time = _float32_ieee(old_stage_time + elapsed)

    updates = {
        name: _unit_time_elapsed(state, name, elapsed)
        for name in ordered
    }

    stage.live_units[:] = ordered
    stage.active_unit = selected
    stage.time_tick = elapsed
    stage.stage_time = new_stage_time
    for name, (action_gauge, stay_until_time, move_pattern) in updates.items():
        unit = state.units[name]
        unit.action_gauge = action_gauge
        unit.stay_until_time = stay_until_time
        unit.move_pattern = move_pattern

    return ActiveUnitSelectionReport(
        active_unit=selected,
        ordered_units=tuple(ordered),
        remaining_turn=elapsed,
        time_tick=elapsed,
        stage_time=new_stage_time,
        game_over=stage.is_game_over is True,
        stage_over=False,
    )


def wait_for_turn_finished_signal(state: RuntimeState) -> bool:
    """Nonblocking readiness check for the native condition wait."""
    if type(state.stage.turn_finished_condition_signaled) is not bool:
        raise ValueError("GameStage turnFinishedCondition predicate is unknown")
    return state.stage.turn_finished_condition_signaled


def apply_signaled_finish_turn_effects(
    state: RuntimeState,
) -> FinishTurnUnitEffects | None:
    """Run the already reconstructed finishTurn Unit tail only after signal."""
    if not wait_for_turn_finished_signal(state):
        return None
    return apply_finish_turn_unit_effects(state)
