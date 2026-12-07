from __future__ import annotations

import unittest
from unittest.mock import patch

from tools.ai_psychics import (
    evaluate_native_ai_use_veto_against_unit,
    evaluate_native_ai_use_strengthen_against_unit,
    unit_will_requirement,
)
from tools.combat_calculation import AttackCalculation
from tools.validate_maps import FieldTypeGrid
from tools.runtime_state import PilotState, RuntimeState, UnitState
from tools.unit_movement_stats import resolve_unit_info
from tools.pilot_info import resolve_pilot_info
from tools.weapon_info import OPTIMUS_TIANERX_WEAPONS


class AIPsychicsTestCase(unittest.TestCase):
    def make_state(self, *, attack_type: int = 3):
        state = RuntimeState()
        active = UnitState(
            name="Tianerx",
            unit_info_name="Tianerx Optimus",
            pilot_name="Tiana",
            attack_type=attack_type,
        )
        resolve_unit_info(active)
        active.weapon_info_set = "tianerx_optimus"
        active.num_weapons = len(OPTIMUS_TIANERX_WEAPONS)
        opponent = UnitState(
            name="Defender",
            unit_info_name="Tianerx Optimus",
            pilot_name="Luke",
            attack_type=1,
        )
        resolve_unit_info(opponent)
        opponent.weapon_info_set = "tianerx_optimus"
        opponent.num_weapons = len(OPTIMUS_TIANERX_WEAPONS)

        own_pilot = PilotState(
            name="Tiana",
            level=20,
            will_power=160,
            unit_name=active.name,
            pp_levels=(0, 0, 0, 0, 3) + (0,) * 10,
            pp_flags=(0,) * 15,
            temp_pp_flags=(0,) * 15,
        )
        resolve_pilot_info(own_pilot)
        own_levels = [0] * 15
        own_levels[4] = 3
        own_pilot.pp_levels = tuple(own_levels)
        own_pilot.pp_flags = (0,) * 15
        own_pilot.temp_pp_flags = (0,) * 15

        opposing_pilot = PilotState(
            name="Luke",
            level=20,
            will_power=120,
            unit_name=opponent.name,
            pp_levels=(2, 1, 1) + (0,) * 12,
            pp_flags=(1, 1, 1) + (0,) * 12,
            temp_pp_flags=(0,) * 15,
        )
        resolve_pilot_info(opposing_pilot)
        opponent_levels = [0] * 15
        opponent_levels[:3] = [2, 1, 1]
        opposing_pilot.pp_levels = tuple(opponent_levels)
        opposing_pilot.pp_flags = (1, 1, 1) + (0,) * 12
        opposing_pilot.temp_pp_flags = (0,) * 15

        state.units[active.name] = active
        state.units[opponent.name] = opponent
        state.pilots[own_pilot.name] = own_pilot
        state.pilots[opposing_pilot.name] = opposing_pilot
        return state, active, opponent, own_pilot, opposing_pilot

class NativeAIVetoTests(AIPsychicsTestCase):
    def test_unit_will_requirement_is_maximum_weapon_word_or_one_hundred(self):
        state, active, _opponent, _own, _other = self.make_state()
        expected = max(100, *(weapon.values[5] for weapon in OPTIMUS_TIANERX_WEAPONS))
        self.assertEqual(unit_will_requirement(state, active.name), expected)

    def test_veto_attack_type_thresholds_use_strict_native_comparisons(self):
        for attack_type, margin_threshold in ((3, 9), (2, 6), (1, 4)):
            with self.subTest(attack_type=attack_type):
                state, active, opponent, pilot, _other = self.make_state(
                    attack_type=attack_type
                )
                requirement = unit_will_requirement(state, active.name)
                pilot.will_power = requirement + margin_threshold
                declined = evaluate_native_ai_use_veto_against_unit(
                    state, active.name, opponent.name
                )
                self.assertEqual(declined.opponent_active_pp_0_2, (2, 1, 1))
                self.assertEqual(declined.overlap_sum, 4)
                self.assertEqual(declined.margin_threshold, margin_threshold)
                self.assertEqual(declined.will_margin, margin_threshold)
                self.assertFalse(declined.native_return_value)
                self.assertEqual(pilot.pp_flags[4], 0)
                self.assertEqual(pilot.temp_pp_flags[4], 0)

                pilot.will_power = requirement + margin_threshold + 1
                accepted = evaluate_native_ai_use_veto_against_unit(
                    state, active.name, opponent.name
                )
                self.assertTrue(accepted.native_return_value)
                self.assertTrue(accepted.temporary_activation_attempted)
                self.assertTrue(accepted.temporary_activation_succeeded)
                self.assertEqual(pilot.pp_flags[4], 1)
                self.assertEqual(pilot.temp_pp_flags[4], 1)
                self.assertEqual(
                    pilot.will_power,
                    requirement + margin_threshold + 1,
                    "tempActPP does not deduct Will",
                )

    def test_veto_doom_pilot_uses_separate_temporary_pp4_branch(self):
        state, active, opponent, pilot, _other = self.make_state()
        pilot.is_doom_pilot = True
        pilot.will_power = 120
        report = evaluate_native_ai_use_veto_against_unit(
            state, active.name, opponent.name
        )
        self.assertTrue(report.doom_pilot)
        self.assertTrue(report.native_return_value)
        self.assertTrue(report.temporary_activation_attempted)
        self.assertTrue(report.temporary_activation_succeeded)
        self.assertEqual(pilot.pp_flags[4], 1)
        self.assertEqual(pilot.temp_pp_flags[4], 1)
        self.assertIsNone(report.overlap_sum)

    def test_veto_returns_no_when_base_pp4_is_zero_and_does_not_read_weapon_policy(self):
        state, active, opponent, pilot, _other = self.make_state()
        levels = [0] * 15
        pilot.pp_levels = tuple(levels)
        pilot.will_power = None

        report = evaluate_native_ai_use_veto_against_unit(
            state, active.name, opponent.name
        )

        self.assertFalse(report.native_return_value)
        self.assertEqual(report.pp4_level, 0)
        self.assertEqual(report.skip_reason, "base ppLevel[4] is not positive")
        self.assertEqual(pilot.pp_flags[4], 0)
        self.assertEqual(pilot.temp_pp_flags[4], 0)

    def test_veto_unpiloted_opponent_contributes_zero_active_pp(self):
        state, active, opponent, pilot, _other = self.make_state()
        opponent.pilot_name = None
        requirement = unit_will_requirement(state, active.name)
        pilot.will_power = requirement + 20

        report = evaluate_native_ai_use_veto_against_unit(
            state, active.name, opponent.name
        )

        self.assertEqual(report.opponent_active_pp_0_2, (0, 0, 0))
        self.assertEqual(report.overlap_sum, 0)
        self.assertTrue(report.native_return_value)

    def test_veto_fails_closed_for_unknown_non_doom_state(self):
        state, active, opponent, pilot, _other = self.make_state()
        pilot.is_doom_pilot = None
        with self.assertRaisesRegex(ValueError, "isDoomPilot is unresolved"):
            evaluate_native_ai_use_veto_against_unit(
                state, active.name, opponent.name
            )
        self.assertEqual(pilot.pp_flags[4], 0)
        self.assertEqual(pilot.temp_pp_flags[4], 0)



class NativeAIStrengthenTests(AIPsychicsTestCase):
    @staticmethod
    def calculation(*, damage: int, hit: int) -> AttackCalculation:
        return AttackCalculation(
            attacker_unit_name="Tianerx",
            defender_unit_name="Defender",
            weapon_index=0,
            counter_weapon=-1,
            normal_damage=damage,
            critical_damage=damage * 5 // 4,
            hit_chance=hit,
            native_word_0x0c=damage,
            native_word_0x10=damage * 5 // 4,
            effective_barrier=0,
            weapon_flag_0x3c=0,
        )

    @staticmethod
    def field_grid() -> FieldTypeGrid:
        return FieldTypeGrid("<strengthen>", 2, 1, (1, 1))

    def test_strengthen_returns_no_before_calculation_when_base_pp2_is_zero(self):
        state, active, opponent, pilot, _other = self.make_state()
        pilot.pp_levels = (0,) * 15
        opponent.current_hp = 100
        with patch("tools.ai_psychics.calculate_attack_with_weapon") as calculate:
            report = evaluate_native_ai_use_strengthen_against_unit(
                state, active.name, opponent.name, 0, self.field_grid()
            )
        calculate.assert_not_called()
        self.assertFalse(report.native_return_value)
        self.assertEqual(report.skip_reason, "base ppLevel[2] is not positive")
        self.assertEqual(pilot.pp_flags[2], 0)
        self.assertEqual(pilot.temp_pp_flags[2], 0)

    def test_strengthen_doom_pilot_directly_leaves_pp2_temporary(self):
        state, active, opponent, pilot, _other = self.make_state()
        pilot.is_doom_pilot = True
        pilot.pp_levels = (0, 0, 2) + (0,) * 12
        pilot.will_power = 120
        opponent.current_hp = 100
        with patch("tools.ai_psychics.calculate_attack_with_weapon") as calculate:
            report = evaluate_native_ai_use_strengthen_against_unit(
                state, active.name, opponent.name, 3, self.field_grid()
            )
        calculate.assert_not_called()
        self.assertTrue(report.native_return_value)
        self.assertTrue(report.doom_pilot)
        self.assertTrue(report.final_temporary_activation_succeeded)
        self.assertEqual(pilot.pp_flags[2], 1)
        self.assertEqual(pilot.temp_pp_flags[2], 1)
        self.assertEqual(pilot.will_power, 120)

    def test_strengthen_skips_probe_when_baseline_is_already_lethal(self):
        state, active, opponent, pilot, _other = self.make_state()
        pilot.pp_levels = (0, 0, 2) + (0,) * 12
        opponent.current_hp = 100
        baseline = self.calculation(damage=100, hit=90)
        with patch(
            "tools.ai_psychics.calculate_attack_with_weapon",
            return_value=baseline,
        ) as calculate:
            report = evaluate_native_ai_use_strengthen_against_unit(
                state, active.name, opponent.name, 1, self.field_grid()
            )
        calculate.assert_called_once()
        self.assertFalse(report.native_return_value)
        self.assertFalse(report.probe_attempted)
        self.assertEqual(report.skip_reason, "baseline damage already reaches opponent HP")
        self.assertEqual(pilot.pp_flags[2], 0)
        self.assertEqual(pilot.temp_pp_flags[2], 0)

    def test_strengthen_nonlethal_thresholds_are_strict_and_leave_only_accepted_probe(self):
        cases = (
            (3, 59, 15 - 2),
            (2, 74, 20 - 2),
            (1, 89, 20 - 1),
        )
        for attack_type, hit_threshold, will_threshold in cases:
            with self.subTest(attack_type=attack_type):
                state, active, opponent, pilot, _other = self.make_state(
                    attack_type=attack_type
                )
                active.attack_type = attack_type
                pilot.pp_levels = (0, 0, 2) + (0,) * 12
                pilot.will_power = unit_will_requirement(state, active.name) + will_threshold
                opponent.current_hp = 100
                baseline = self.calculation(damage=20, hit=20)
                candidate_at_boundary = self.calculation(
                    damage=40, hit=hit_threshold
                )
                with patch(
                    "tools.ai_psychics.calculate_attack_with_weapon",
                    side_effect=(baseline, candidate_at_boundary),
                ):
                    declined = evaluate_native_ai_use_strengthen_against_unit(
                        state, active.name, opponent.name, 0, self.field_grid()
                    )
                self.assertFalse(declined.native_return_value)
                self.assertTrue(declined.probe_succeeded)
                self.assertTrue(declined.probe_cancelled)
                self.assertFalse(declined.final_temporary_activation_succeeded)
                self.assertEqual(pilot.pp_flags[2], 0)
                self.assertEqual(pilot.temp_pp_flags[2], 0)

                pilot.will_power = unit_will_requirement(state, active.name) + will_threshold + 1
                candidate_above_boundary = self.calculation(
                    damage=40, hit=hit_threshold + 1
                )
                will_before = pilot.will_power
                with patch(
                    "tools.ai_psychics.calculate_attack_with_weapon",
                    side_effect=(baseline, candidate_above_boundary),
                ):
                    accepted = evaluate_native_ai_use_strengthen_against_unit(
                        state, active.name, opponent.name, 0, self.field_grid()
                    )
                self.assertTrue(accepted.native_return_value)
                self.assertTrue(accepted.probe_cancelled)
                self.assertTrue(accepted.selection_passed)
                self.assertTrue(accepted.final_temporary_activation_succeeded)
                self.assertEqual(pilot.pp_flags[2], 1)
                self.assertEqual(pilot.temp_pp_flags[2], 1)
                self.assertEqual(pilot.will_power, will_before)

    def test_strengthen_lethal_candidate_uses_attack_type_hit_thresholds_only(self):
        for attack_type, hit_threshold in ((3, 9), (2, 49), (1, 69)):
            with self.subTest(attack_type=attack_type):
                state, active, opponent, pilot, _other = self.make_state(
                    attack_type=attack_type
                )
                active.attack_type = attack_type
                pilot.pp_levels = (0, 0, 2) + (0,) * 12
                pilot.will_power = 50
                opponent.current_hp = 100
                baseline = self.calculation(damage=20, hit=10)
                candidate = self.calculation(damage=100, hit=hit_threshold + 1)
                with patch(
                    "tools.ai_psychics.calculate_attack_with_weapon",
                    side_effect=(baseline, candidate),
                ):
                    report = evaluate_native_ai_use_strengthen_against_unit(
                        state, active.name, opponent.name, 0, self.field_grid()
                    )
                self.assertTrue(report.lethal_candidate)
                self.assertTrue(report.native_return_value)
                self.assertTrue(report.final_temporary_activation_succeeded)
                self.assertIsNone(report.will_margin)
                self.assertEqual(pilot.pp_flags[2], 1)
                self.assertEqual(pilot.temp_pp_flags[2], 1)




if __name__ == "__main__":
    unittest.main()
