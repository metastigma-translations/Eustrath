from __future__ import annotations

import unittest

from tools.ai_full_force import (
    evaluate_native_ai_use_full_force,
    native_will_power_level,
)
from tools.runtime_state import PilotState, Position, RuntimeState, UnitState
from tools.pilot_info import resolve_pilot_info
from tools.unit_movement_stats import resolve_unit_info


class NativeAIFullForceTests(unittest.TestCase):
    def make_state(self, *, will=100, pp_level=2, attack_type=1):
        state = RuntimeState()
        unit = UnitState(
            name="Legnus",
            unit_info_name="Legnus",
            pilot_name="Tiana",
            cell_position=Position(0, 0),
            attack_type=attack_type,
            current_hp=1000,
            current_energy=100,
        )
        resolve_unit_info(unit)
        pilot = PilotState(
            name="Tiana",
            level=20,
            will_power=will,
            unit_name=unit.name,
            pp_levels=(0,) * 15,
            pp_flags=(0,) * 15,
            temp_pp_flags=(0,) * 15,
        )
        resolve_pilot_info(pilot)
        levels = [0] * 15
        levels[5] = pp_level
        pilot.pp_levels = tuple(levels)
        pilot.pp_flags = (0,) * 15
        state.units[unit.name] = unit
        state.pilots[pilot.name] = pilot
        return state, unit, pilot

    def test_will_power_level_uses_native_base_will_and_90_120_thresholds(self):
        state, unit, pilot = self.make_state(will=100)
        base = pilot.ability.initial_will_power
        self.assertEqual(native_will_power_level(state, pilot.name), 1)

        pilot.will_power = 89
        self.assertEqual(
            native_will_power_level(state, pilot.name),
            0 if 89 <= base - 10 else 1,
        )
        pilot.will_power = 90
        self.assertEqual(native_will_power_level(state, pilot.name), 1)
        pilot.will_power = 119
        self.assertEqual(native_will_power_level(state, pilot.name), 1)
        pilot.will_power = 120
        self.assertEqual(native_will_power_level(state, pilot.name), 2)

    def test_full_force_uses_unsigned_arc4random_modulo_ten_and_strict_threshold(self):
        state, unit, pilot = self.make_state(will=100, pp_level=2, attack_type=1)
        # WillPowerLevel=1, so threshold = 2*1*1+1 = 3.
        report = evaluate_native_ai_use_full_force(
            state, unit.name, random_value=2**32 - 1
        )
        self.assertEqual(report.random_modulo, (2**32 - 1) % 10)
        self.assertEqual(report.threshold, 3)
        self.assertTrue(report.rolled)
        self.assertFalse(report.activated)

        report = evaluate_native_ai_use_full_force(
            state, unit.name, random_value=12
        )
        self.assertEqual(report.random_modulo, 2)
        self.assertTrue(report.activated)
        self.assertEqual(pilot.pp_flags[5], 1)
        self.assertIsNotNone(report.activation)

    def test_full_force_does_not_activate_when_can_use_pp_is_false(self):
        state, unit, pilot = self.make_state(will=49, pp_level=2)
        report = evaluate_native_ai_use_full_force(
            state, unit.name, random_value=0
        )
        self.assertFalse(report.can_use_pp)
        self.assertFalse(report.rolled)
        self.assertFalse(report.activated)
        self.assertEqual(pilot.pp_flags[5], 0)

    def test_full_force_without_random_value_reports_eligibility_without_activation(self):
        state, unit, pilot = self.make_state(will=100, pp_level=2)
        report = evaluate_native_ai_use_full_force(state, unit.name, random_value=None)
        self.assertTrue(report.can_use_pp)
        self.assertEqual(report.threshold, 3)
        self.assertFalse(report.rolled)
        self.assertFalse(report.activated)
        self.assertEqual(pilot.pp_flags[5], 0)

    def test_attack_type_zero_gives_a_one_in_ten_threshold(self):
        state, unit, pilot = self.make_state(will=120, pp_level=3, attack_type=0)
        report = evaluate_native_ai_use_full_force(state, unit.name, random_value=0)
        self.assertEqual(report.will_power_level, 2)
        self.assertEqual(report.threshold, 1)
        self.assertTrue(report.activated)


if __name__ == "__main__":
    unittest.main()
