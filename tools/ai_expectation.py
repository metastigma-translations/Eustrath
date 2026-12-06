"""Native GameStage defensive-PP expectation probe semantics.

The original ARMv7 GameStage.unit:mayUsePP:minWill:expectation: temporarily
activates a Pilot PP, evaluates Map.battleExpectation:, cancels the temporary
activation, and permanently activates the PP only when the returned score is
strictly better than the caller's current expectation. The Map expectation
scorer is a separate operation; callers inject its result until its full
terrain/combat model has been reconstructed.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import struct
from typing import Callable

from tools.pilot_info import (
    PilotPPActivationReport,
    activate_pilot_pp,
    pilot_cancel_temp_act_pp,
    pilot_can_use_pp,
    pilot_temp_act_pp,
)
from tools.runtime_state import RuntimeState


@dataclass(frozen=True)
class NativeBattleExpectation:
    """The 28-byte ARMv7 struct returned by Map.battleExpectation:.

    Objective-C encoding: `{?=di{?=ii}@i}`
    - +0x00: binary64 expectation score
    - +0x08..+0x1b: five opaque 32-bit native payload words

    The payload is retained byte-for-byte; only the double at +0x00 is
    interpreted by GameStage.unit:mayUsePP:minWill:expectation:.
    """

    score: float
    opaque_tail: bytes = bytes(20)

    def __post_init__(self) -> None:
        if isinstance(self.score, bool) or not isinstance(self.score, (int, float)):
            raise ValueError("native battle expectation score must be a number")
        if not isinstance(self.opaque_tail, bytes) or len(self.opaque_tail) != 20:
            raise ValueError("native battle expectation payload must be exactly 20 bytes")

    def to_native_bytes(self) -> bytes:
        return struct.pack("<d", float(self.score)) + self.opaque_tail

    @classmethod
    def from_native_bytes(cls, data: bytes) -> "NativeBattleExpectation":
        if not isinstance(data, bytes) or len(data) != 28:
            raise ValueError("native battle expectation must be exactly 28 bytes")
        score = struct.unpack_from("<d", data, 0)[0]
        return cls(score=score, opaque_tail=data[8:])


@dataclass(frozen=True)
class NativePPExpectationAttempt:
    """Outcome of one GameStage.unit:mayUsePP:minWill:expectation: probe."""

    unit_name: str
    pilot_name: str | None
    ability_index: int
    minimum_will: int
    current_expectation: NativeBattleExpectation
    candidate_expectation: NativeBattleExpectation | None
    can_use_pp: bool
    will_gate_passed: bool
    temporary_activation_succeeded: bool
    temporary_activation_cancelled: bool
    expectation_improved: bool
    pp_activation: PilotPPActivationReport | None

    @property
    def activated(self) -> bool:
        return self.pp_activation is not None


ExpectationEvaluator = Callable[[RuntimeState, str], NativeBattleExpectation]


@dataclass(frozen=True)
class NativeDefensivePPActionsReport:
    """Ordered PP9 / PP10 / PP12 defensive expectation probes in runNonPlayerTurn."""

    unit_name: str
    initial_expectation: NativeBattleExpectation
    final_expectation: NativeBattleExpectation
    attempts: tuple[NativePPExpectationAttempt, ...]

    @property
    def activated_indices(self) -> tuple[int, ...]:
        return tuple(
            attempt.ability_index for attempt in self.attempts if attempt.activated
        )


def evaluate_native_defensive_pp_sequence(
    state: RuntimeState,
    unit_name: str,
    initial_expectation: NativeBattleExpectation,
    evaluate_candidate: ExpectationEvaluator,
) -> NativeDefensivePPActionsReport:
    """Mirror the defensive PP9 / PP10 / PP12 sequence in runNonPlayerTurn.

    Disassembly at GameStage.runNonPlayerTurn (0x1dc20):
    - PP9 is always tried first with minimum Will 110.
    - If PP9 improves the expectation, branch directly to the next callback
      block and skip PP10 / PP12.
    - Otherwise, try PP10 with minimum Will 110, then PP12 with minimum Will
      125. PP12 is evaluated against the expectation value left by PP10,
      including an activated PP10, when PP10 improved it.

    This composes the order and thresholds around the exact mayUsePP helper.
    The initial Map.battleExpectation: and candidate expectation calculations
    are still injected rather than approximated here.
    """
    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    if not isinstance(unit_name, str) or not unit_name:
        raise ValueError("unit_name must be non-empty")
    if not isinstance(initial_expectation, NativeBattleExpectation):
        raise ValueError("initial_expectation must be a NativeBattleExpectation")
    if not callable(evaluate_candidate):
        raise ValueError("evaluate_candidate must be callable")

    unit = state.units.get(unit_name)
    if unit is None:
        raise ValueError(f"Unit {unit_name!r} is not loaded")

    attempts: list[NativePPExpectationAttempt] = []
    current = initial_expectation
    for ability_index, minimum_will in ((9, 110), (10, 110), (12, 125)):
        attempt = try_activate_pp_for_better_expectation(
            state,
            unit_name,
            ability_index,
            minimum_will,
            current,
            evaluate_candidate,
        )
        attempts.append(attempt)
        if attempt.expectation_improved:
            assert attempt.candidate_expectation is not None
            current = attempt.candidate_expectation
            if ability_index == 9:
                break

    state.scene_events.append({
        "type": "non_player_defensive_pp_sequence_completed",
        "method": "GameStage.runNonPlayerTurn",
        "unit": unit_name,
        "attempted_indices": [attempt.ability_index for attempt in attempts],
        "activated_indices": [
            attempt.ability_index for attempt in attempts if attempt.activated
        ],
        "initial_score": initial_expectation.score,
        "final_score": current.score,
        "map_expectation_evaluator_injected": True,
    })
    return NativeDefensivePPActionsReport(
        unit_name=unit_name,
        initial_expectation=initial_expectation,
        final_expectation=current,
        attempts=tuple(attempts),
    )


def try_activate_pp_for_better_expectation(
    state: RuntimeState,
    unit_name: str,
    ability_index: int,
    minimum_will: int,
    current_expectation: NativeBattleExpectation,
    evaluate_candidate: ExpectationEvaluator,
) -> NativePPExpectationAttempt:
    """Mirror GameStage.unit:mayUsePP:minWill:expectation: (IMP 0x1d981).

    Native order:
    1. Read Unit.pilot; nil Pilot messaging returns NO.
    2. Require Pilot.canUsePP:.
    3. Require current Pilot Will strictly greater than minimum_will.
    4. Call Pilot.tempActPP: (which itself rechecks canUsePP:).
    5. Evaluate the candidate Map battle expectation with the temporary PP.
    6. Always call Pilot.cancelTempActPP: before comparing results.
    7. Only when candidate score is strictly greater, permanently call
       Pilot.activatePP: and copy the complete 28-byte expectation result.

    `evaluate_candidate` supplies the result of the separate native Map
    expectation calculation. This helper does not approximate that scorer.
    """

    if not isinstance(state, RuntimeState):
        raise ValueError("state must be a RuntimeState")
    if not isinstance(unit_name, str) or not unit_name:
        raise ValueError("unit_name must be non-empty")
    if (
        isinstance(ability_index, bool)
        or not isinstance(ability_index, int)
        or not 0 <= ability_index < 15
    ):
        raise ValueError("ability_index must be in the native 0..14 range")
    if isinstance(minimum_will, bool) or not isinstance(minimum_will, int):
        raise ValueError("minimum_will must be an integer")
    if not isinstance(current_expectation, NativeBattleExpectation):
        raise ValueError("current_expectation must be a NativeBattleExpectation")
    if not callable(evaluate_candidate):
        raise ValueError("evaluate_candidate must be callable")

    unit = state.units.get(unit_name)
    if unit is None:
        raise ValueError(f"Unit {unit_name!r} is not loaded")
    pilot_name = unit.pilot_name
    if pilot_name is None:
        return NativePPExpectationAttempt(
            unit_name, None, ability_index, minimum_will,
            current_expectation, None, False, False, False, False, False, None,
        )
    pilot = state.pilots.get(pilot_name)
    if pilot is None:
        raise ValueError(
            f"Unit {unit_name!r} references unloaded Pilot {pilot_name!r}"
        )

    can_use = pilot_can_use_pp(state, pilot_name, ability_index)
    if not can_use:
        state.scene_events.append({
            "type": "ai_pp_expectation_skipped",
            "method": "GameStage.unit:mayUsePP:minWill:expectation:",
            "unit": unit_name,
            "pilot": pilot_name,
            "ability_index": ability_index,
            "reason": "Pilot.canUsePP: returned NO",
        })
        return NativePPExpectationAttempt(
            unit_name, pilot_name, ability_index, minimum_will,
            current_expectation, None, False, False, False, False, False, None,
        )

    will_gate = pilot.will_power > minimum_will
    if not will_gate:
        state.scene_events.append({
            "type": "ai_pp_expectation_skipped",
            "method": "GameStage.unit:mayUsePP:minWill:expectation:",
            "unit": unit_name,
            "pilot": pilot_name,
            "ability_index": ability_index,
            "minimum_will": minimum_will,
            "will_power": pilot.will_power,
            "reason": "Pilot Will did not exceed minimum",
        })
        return NativePPExpectationAttempt(
            unit_name, pilot_name, ability_index, minimum_will,
            current_expectation, None, True, False, False, False, False, None,
        )

    temporary = pilot_temp_act_pp(state, pilot_name, ability_index)
    if not temporary:
        state.scene_events.append({
            "type": "ai_pp_expectation_skipped",
            "method": "GameStage.unit:mayUsePP:minWill:expectation:",
            "unit": unit_name,
            "pilot": pilot_name,
            "ability_index": ability_index,
            "reason": "Pilot.tempActPP: returned without enabling temporary PP",
        })
        return NativePPExpectationAttempt(
            unit_name, pilot_name, ability_index, minimum_will,
            current_expectation, None, True, True, False, False, False, None,
        )

    candidate: NativeBattleExpectation | None = None
    cancelled = False
    try:
        candidate = evaluate_candidate(state, unit_name)
        if not isinstance(candidate, NativeBattleExpectation):
            raise ValueError(
                "expectation evaluator must return a NativeBattleExpectation"
            )
    finally:
        cancelled = pilot_cancel_temp_act_pp(pilot, ability_index)
        state.scene_events.append({
            "type": "ai_pp_expectation_temporary_state_cancelled",
            "method": "Pilot.cancelTempActPP:",
            "pilot": pilot_name,
            "ability_index": ability_index,
            "cancelled": cancelled,
        })

    if not cancelled:
        raise AssertionError(
            "Pilot.tempActPP: succeeded but cancelTempActPP: did not clear its temporary flag"
        )

    improved = candidate.score > current_expectation.score
    activation = None
    if improved:
        activation = activate_pilot_pp(state, pilot_name, ability_index)
        state.scene_events.append({
            "type": "ai_pp_expectation_improved",
            "method": "GameStage.unit:mayUsePP:minWill:expectation:",
            "unit": unit_name,
            "pilot": pilot_name,
            "ability_index": ability_index,
            "current_score": current_expectation.score,
            "candidate_score": candidate.score,
            "pp_activated": True,
            "expectation_copied": True,
        })
    else:
        state.scene_events.append({
            "type": "ai_pp_expectation_not_improved",
            "method": "GameStage.unit:mayUsePP:minWill:expectation:",
            "unit": unit_name,
            "pilot": pilot_name,
            "ability_index": ability_index,
            "current_score": current_expectation.score,
            "candidate_score": candidate.score,
            "pp_activated": False,
            "expectation_copied": False,
        })

    return NativePPExpectationAttempt(
        unit_name=unit_name,
        pilot_name=pilot_name,
        ability_index=ability_index,
        minimum_will=minimum_will,
        current_expectation=current_expectation,
        candidate_expectation=candidate,
        can_use_pp=True,
        will_gate_passed=True,
        temporary_activation_succeeded=True,
        temporary_activation_cancelled=cancelled,
        expectation_improved=improved,
        pp_activation=activation,
    )
