from __future__ import annotations

import unittest

from tools.ai_expectation import (
    NativeBattleExpectation,
    try_activate_pp_for_better_expectation,
    evaluate_native_defensive_pp_sequence,
)
from tools.runtime_state import PilotState, Position, RuntimeState, UnitState
from tools.pilot_info import resolve_pilot_info
from tools.unit_movement_stats import resolve_unit_info


class NativeAIPPExpectationTests(unittest.TestCase):
    def make_state(self, *, will_power: int = 150, ability_index: int = 9):
        state = RuntimeState()
        unit = UnitState(
            name="Legnus",
            unit_info_name="Legnus",
            pilot_name="Tiana",
            cell_position=Position(4, 4),
            current_hp=1000,
            current_energy=100,
            min_hp=0,
            move_pattern=1,
        )
        resolve_unit_info(unit)
        pilot = PilotState(
            name="Tiana",
            level=20,
            experience=0,
            will_power=will_power,
            unit_name=unit.name,
            faction=0,
            pp_flags=(0,) * 15,
            temp_pp_flags=(0,) * 15,
        )
        resolve_pilot_info(pilot)
        levels = [0] * 15
        levels[ability_index] = 2
        pilot.pp_levels = tuple(levels)
        pilot.pp_flags = (0,) * 15
        pilot.temp_pp_flags = (0,) * 15
        unit.map_name = "Stage01"
        state.units[unit.name] = unit
        state.pilots[pilot.name] = pilot
        state.stage.active_unit = unit.name
        state.stage.map_units[:] = [unit.name]
        return state, unit, pilot

    def test_strictly_better_expectation_cancels_probe_then_activates_real_pp(self):
        state, unit, pilot = self.make_state()
        baseline = NativeBattleExpectation(
            4.0,
            bytes.fromhex("0102030405060708090a0b0c0d0e0f1011121314"),
        )
        candidate = NativeBattleExpectation(
            6.5,
            bytes.fromhex("14131211100f0e0d0c0b0a090807060504030201"),
        )
        will_before = pilot.will_power
        observed = []

        def evaluate(candidate_state, active_name):
            self.assertEqual(active_name, unit.name)
            p = candidate_state.pilots[pilot.name]
            self.assertEqual(p.pp_flags[9], 1)
            self.assertEqual(p.temp_pp_flags[9], 1)
            self.assertEqual(p.will_power, will_before)
            observed.append(NativeBattleExpectation.from_native_bytes(
                candidate.to_native_bytes()
            ))
            return candidate

        report = try_activate_pp_for_better_expectation(
            state, unit.name, 9, 110, baseline, evaluate
        )

        self.assertTrue(report.can_use_pp)
        self.assertTrue(report.will_gate_passed)
        self.assertTrue(report.temporary_activation_succeeded)
        self.assertTrue(report.temporary_activation_cancelled)
        self.assertTrue(report.expectation_improved)
        self.assertTrue(report.activated)
        self.assertEqual(report.candidate_expectation, candidate)
        self.assertEqual(observed, [candidate])
        self.assertEqual(pilot.pp_flags[9], 1, "real activatePP leaves ordinary PP flag active")
        self.assertEqual(pilot.temp_pp_flags[9], 0, "temporary PP marker is cleared")
        self.assertEqual(pilot.will_power, will_before - 2)
        self.assertEqual(
            report.candidate_expectation.to_native_bytes(),
            candidate.to_native_bytes(),
            "the full 28-byte expectation result is retained",
        )
        event_types = [event["type"] for event in state.scene_events]
        self.assertLess(
            event_types.index("pilot_temp_pp_activated"),
            event_types.index("ai_pp_expectation_temporary_state_cancelled"),
        )
        self.assertLess(
            event_types.index("ai_pp_expectation_temporary_state_cancelled"),
            event_types.index("pilot_pp_activated"),
        )

    def test_equal_or_worse_expectation_cancels_probe_without_real_activation(self):
        state, unit, pilot = self.make_state()
        baseline = NativeBattleExpectation(8.0, b"a" * 20)
        candidate = NativeBattleExpectation(8.0, b"b" * 20)
        flags_before = pilot.pp_flags
        will_before = pilot.will_power

        report = try_activate_pp_for_better_expectation(
            state, unit.name, 9, 110, baseline,
            lambda _state, _unit: candidate,
        )

        self.assertTrue(report.temporary_activation_cancelled)
        self.assertFalse(report.expectation_improved)
        self.assertFalse(report.activated)
        self.assertEqual(pilot.pp_flags, flags_before)
        self.assertEqual(pilot.temp_pp_flags, (0,) * 15)
        self.assertEqual(pilot.will_power, will_before)

    def test_will_requirement_is_strictly_greater_than_minimum(self):
        state, unit, pilot = self.make_state(will_power=110)
        called = []

        report = try_activate_pp_for_better_expectation(
            state, unit.name, 9, 110, NativeBattleExpectation(1.0),
            lambda *_: called.append(True) or NativeBattleExpectation(2.0),
        )

        self.assertTrue(report.can_use_pp)
        self.assertFalse(report.will_gate_passed)
        self.assertFalse(report.temporary_activation_succeeded)
        self.assertEqual(called, [])
        self.assertEqual(pilot.pp_flags[9], 0)
        self.assertEqual(pilot.temp_pp_flags[9], 0)

    def test_used_pp_slot_skips_expectation_without_evaluator_call(self):
        state, unit, pilot = self.make_state()
        flags = list(pilot.pp_flags)
        flags[9] = 1
        pilot.pp_flags = tuple(flags)
        called = []

        report = try_activate_pp_for_better_expectation(
            state, unit.name, 9, 110, NativeBattleExpectation(1.0),
            lambda *_: called.append(True) or NativeBattleExpectation(2.0),
        )

        self.assertFalse(report.can_use_pp)
        self.assertFalse(report.temporary_activation_succeeded)
        self.assertEqual(called, [])
        self.assertEqual(pilot.pp_flags[9], 1)
        self.assertEqual(pilot.temp_pp_flags[9], 0)

    def test_evaluator_exception_still_cancels_temporary_activation(self):
        state, unit, pilot = self.make_state()
        flags_before = pilot.pp_flags
        will_before = pilot.will_power

        def fail(_state, _unit):
            self.assertEqual(pilot.pp_flags[9], 1)
            self.assertEqual(pilot.temp_pp_flags[9], 1)
            raise RuntimeError("expectation scorer unavailable")

        with self.assertRaisesRegex(RuntimeError, "scorer unavailable"):
            try_activate_pp_for_better_expectation(
                state, unit.name, 9, 110, NativeBattleExpectation(1.0), fail
            )

        self.assertEqual(pilot.pp_flags, flags_before)
        self.assertEqual(pilot.temp_pp_flags, (0,) * 15)
        self.assertEqual(pilot.will_power, will_before)

    def test_unpiloted_unit_returns_no_without_running_expectation(self):
        state, unit, _pilot = self.make_state()
        unit.pilot_name = None
        called = []

        report = try_activate_pp_for_better_expectation(
            state, unit.name, 9, 110, NativeBattleExpectation(1.0),
            lambda *_: called.append(True) or NativeBattleExpectation(2.0),
        )

        self.assertIsNone(report.pilot_name)
        self.assertFalse(report.can_use_pp)
        self.assertEqual(called, [])


class NativeBattleExpectationLayoutTests(unittest.TestCase):
    def test_native_struct_round_trips_double_and_all_20_opaque_bytes(self):
        raw = bytes.fromhex(
            "0000000000001440"  # binary64 5.0
            "00112233445566778899aabbccddeeff10203040"
        )

        value = NativeBattleExpectation.from_native_bytes(raw)

        self.assertEqual(value.score, 5.0)
        self.assertEqual(value.opaque_tail, raw[8:])
        self.assertEqual(value.to_native_bytes(), raw)

    def test_rejects_wrong_native_struct_size(self):
        for raw in (b"", bytes(24), bytes(27), bytes(29)):
            with self.subTest(length=len(raw)):
                with self.assertRaisesRegex(ValueError, "28 bytes"):
                    NativeBattleExpectation.from_native_bytes(raw)


class NativeDefensivePPSequenceTests(unittest.TestCase):
    def make_state(self, *, will_power: int = 150, ability_index: int = 9):
        state = RuntimeState()
        unit = UnitState(
            name="Legnus",
            unit_info_name="Legnus",
            pilot_name="Tiana",
            cell_position=Position(4, 4),
            current_hp=1000,
            current_energy=100,
            min_hp=0,
            move_pattern=1,
        )
        resolve_unit_info(unit)
        pilot = PilotState(
            name="Tiana",
            level=20,
            experience=0,
            will_power=will_power,
            unit_name=unit.name,
            faction=0,
            pp_flags=(0,) * 15,
            temp_pp_flags=(0,) * 15,
        )
        resolve_pilot_info(pilot)
        levels = [0] * 15
        for index in (9, 10, 12):
            levels[index] = 2
        pilot.pp_levels = tuple(levels)
        pilot.pp_flags = (0,) * 15
        pilot.temp_pp_flags = (0,) * 15
        unit.map_name = "Stage01"
        state.units[unit.name] = unit
        state.pilots[pilot.name] = pilot
        state.stage.active_unit = unit.name
        state.stage.map_units[:] = [unit.name]
        return state, unit, pilot

    def test_pp9_success_short_circuits_pp10_and_pp12(self):
        state, unit, pilot = self.make_state()
        baseline = NativeBattleExpectation(4.0)
        seen = []

        def evaluate(candidate_state, _unit):
            flags = candidate_state.pilots[pilot.name].temp_pp_flags
            active = tuple(i for i, flag in enumerate(flags) if flag)
            seen.append(active)
            return NativeBattleExpectation(5.0 if active == (9,) else 0.0)

        report = evaluate_native_defensive_pp_sequence(
            state, unit.name, baseline, evaluate
        )

        self.assertEqual(tuple(a.ability_index for a in report.attempts), (9,))
        self.assertEqual(report.activated_indices, (9,))
        self.assertEqual(report.final_expectation.score, 5.0)
        self.assertEqual(seen, [(9,)])
        self.assertEqual(pilot.pp_flags[9], 1)
        self.assertEqual(pilot.pp_flags[10], 0)
        self.assertEqual(pilot.pp_flags[12], 0)
        self.assertEqual(pilot.temp_pp_flags, (0,) * 15)

    def test_pp10_improvement_becomes_baseline_for_following_pp12_probe(self):
        state, unit, pilot = self.make_state(will_power=150)
        baseline = NativeBattleExpectation(4.0)
        seen = []

        def evaluate(candidate_state, _unit):
            p = candidate_state.pilots[pilot.name]
            active = tuple(i for i, flag in enumerate(p.temp_pp_flags) if flag)
            seen.append((active, tuple(i for i, flag in enumerate(p.pp_flags) if flag)))
            if active == (9,):
                return NativeBattleExpectation(3.0)
            if active == (10,):
                return NativeBattleExpectation(6.0)
            if active == (12,):
                return NativeBattleExpectation(5.5)
            self.fail(f"unexpected temporary PP state: {active}")

        report = evaluate_native_defensive_pp_sequence(
            state, unit.name, baseline, evaluate
        )

        self.assertEqual(tuple(a.ability_index for a in report.attempts), (9, 10, 12))
        self.assertEqual(report.activated_indices, (10,))
        self.assertEqual(report.final_expectation.score, 6.0)
        self.assertEqual(
            seen,
            [
                ((9,), (9,)),
                ((10,), (10,)),
                ((12,), (10, 12)),
            ],
        )
        self.assertEqual(pilot.pp_flags[9], 0)
        self.assertEqual(pilot.pp_flags[10], 1)
        self.assertEqual(pilot.pp_flags[12], 0)
        self.assertEqual(pilot.temp_pp_flags, (0,) * 15)

    def test_pp12_can_improve_after_pp9_and_pp10_do_not(self):
        state, unit, pilot = self.make_state(will_power=160)
        baseline = NativeBattleExpectation(4.0)

        def evaluate(candidate_state, _unit):
            temp_flags = candidate_state.pilots[pilot.name].temp_pp_flags
            active = next(i for i, flag in enumerate(temp_flags) if flag)
            return NativeBattleExpectation({
                9: 2.0,
                10: 3.0,
                12: 7.0,
            }[active])

        report = evaluate_native_defensive_pp_sequence(
            state, unit.name, baseline, evaluate
        )

        self.assertEqual(tuple(a.ability_index for a in report.attempts), (9, 10, 12))
        self.assertEqual(report.activated_indices, (12,))
        self.assertEqual(report.final_expectation.score, 7.0)
        self.assertEqual(pilot.pp_flags[12], 1)
        self.assertEqual(pilot.pp_flags[9], 0)
        self.assertEqual(pilot.pp_flags[10], 0)
        self.assertEqual(pilot.temp_pp_flags, (0,) * 15)

    def test_pp12_uses_strict_will_threshold_125(self):
        state, unit, pilot = self.make_state(will_power=125)
        baseline = NativeBattleExpectation(4.0)

        report = evaluate_native_defensive_pp_sequence(
            state, unit.name, baseline,
            lambda *_: NativeBattleExpectation(3.0),
        )

        self.assertEqual(tuple(a.ability_index for a in report.attempts), (9, 10, 12))
        self.assertFalse(report.attempts[2].will_gate_passed)
        self.assertEqual(report.activated_indices, ())
        self.assertEqual(pilot.pp_flags, (0,) * 15)
        self.assertEqual(pilot.temp_pp_flags, (0,) * 15)


if __name__ == "__main__":
    unittest.main()
