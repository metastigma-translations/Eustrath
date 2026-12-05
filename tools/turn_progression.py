"""Evidence-backed unit effects from the tail of GameStage.finishTurn.

This module deliberately models only the active-unit accounting branch. Attack
resolution, turn-result UI, user-touch waits, and scene-event flushing remain
separate runtime responsibilities.
"""
from __future__ import annotations

import math
import struct
from dataclasses import dataclass

from tools.event_dispatch import collect_moved_events
from tools.runtime_state import RuntimeState
from tools.unit_movement_stats import active_pp_level


@dataclass(frozen=True)
class FinishTurnUnitEffects:
    active_unit: str | None
    moved_event_lines: tuple[int | None, ...] = ()
    movement_pp_flag_cleared: bool = False
    action_gauge_cost: float | None = None
    action_gauge_before: float | None = None
    action_gauge_after: float | None = None
    action_gauge_suppressed_by_pp13: bool = False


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


def apply_finish_turn_unit_effects(state: RuntimeState) -> FinishTurnUnitEffects:
    """Apply the verified active-Unit part of native GameStage.finishTurn.

    Call this after the caller has resolved the preceding attack-resolution
    branch. The native method then:
      * dispatches collectMovedWithUnit:toCell: and Pilot.movePPUsed when
        didMove is true;
      * clears Pilot PP flag 10 via clearPPFlags:count:(10, 1);
      * calls Unit.decreaseActionGauge: with 10000.0 when didMove, didAttack,
        or didRepair is true, otherwise with 10.0;
      * lets Unit.decreaseActionGauge: suppress the decrement when
        Pilot.activePPLevel:13 is nonzero.

    This function does not flush scene events, resolve battle damage, run
    turn-result presentation, or wait for user input.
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
    action_cost = 10000.0 if (did_move or did_attack or did_repair) else 10.0

    pilot = None
    pp13_active = 0
    if unit.pilot_name is not None:
        pilot = state.pilots.get(unit.pilot_name)
        if pilot is None:
            raise ValueError(
                f"active Unit {active_name!r} references unloaded Pilot "
                f"{unit.pilot_name!r}"
            )
        # Unit.decreaseActionGauge: sends activePPLevel:13 to its Pilot.
        pp13_active = active_pp_level(state, pilot.name, 13)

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

    # Keep the native order: moved callback first, PP flag consumption second,
    # and action-gauge decrement last.
    moved_events = (
        collect_moved_events(state, active_name, unit.cell_position)
        if did_move else []
    )

    movement_pp_cleared = False
    if did_move and pilot is not None:
        flags_after = list(pilot.pp_flags)
        flags_after[10] = 0
        pilot.pp_flags = tuple(flags_after)
        movement_pp_cleared = True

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
    )
