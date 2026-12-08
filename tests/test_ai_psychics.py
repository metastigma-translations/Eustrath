from __future__ import annotations

import unittest
from unittest.mock import patch

from tools.ai_psychics import (
    evaluate_native_ai_use_veto_against_unit,
    evaluate_native_ai_use_aim_against_unit,
    evaluate_native_ai_use_strengthen_against_unit,
    evaluate_native_ai_use_elude_and_fortify_against_unit,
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





class NativeAIAimTests(AIPsychicsTestCase):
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
        return FieldTypeGrid("<aim>", 2, 1, (1, 1))

    def test_aim_returns_no_before_calculation_when_base_pp0_is_zero(self):
        state, active, opponent, pilot, _other = self.make_state()
        pilot.pp_levels = (0,) * 15
        with patch("tools.ai_psychics.calculate_attack_with_weapon") as calculate:
            report = evaluate_native_ai_use_aim_against_unit(
                state, active.name, opponent.name, 0,
                self.field_grid(), is_first=True,
            )
        calculate.assert_not_called()
        self.assertFalse(report.native_return_value)
        self.assertEqual(report.skip_reason, "base ppLevel[0] is not positive")
        self.assertEqual(pilot.pp_flags[0], 0)
        self.assertEqual(pilot.temp_pp_flags[0], 0)

    def test_aim_doom_pilot_selects_only_when_candidate_hit_is_greater(self):
        state, active, opponent, pilot, _other = self.make_state()
        pilot.is_doom_pilot = True
        pilot.pp_levels = (2,) + (0,) * 14
        pilot.will_power = 120
        opponent.current_hp = 100
        baseline = self.calculation(damage=10, hit=60)
        candidate = self.calculation(damage=10, hit=61)
        with patch(
            "tools.ai_psychics.calculate_attack_with_weapon",
            side_effect=(baseline, candidate),
        ):
            report = evaluate_native_ai_use_aim_against_unit(
                state, active.name, opponent.name, 1,
                self.field_grid(), is_first=True,
            )
        self.assertTrue(report.native_return_value)
        self.assertTrue(report.doom_pilot)
        self.assertEqual(report.hit_delta, -1)
        self.assertTrue(report.probe_cancelled)
        self.assertTrue(report.final_temporary_activation_succeeded)
        self.assertEqual(pilot.pp_flags[0], 1)
        self.assertEqual(pilot.temp_pp_flags[0], 1)
        self.assertEqual(pilot.will_power, 120)

    def test_aim_nonlethal_score_uses_hit_delta_times_will_delta_and_strict_threshold(self):
        state, active, opponent, pilot, _other = self.make_state(attack_type=2)
        active.attack_type = 2
        pilot.pp_levels = (2,) + (0,) * 14
        pilot.will_power = 160
        opponent.current_hp = 1000
        baseline = self.calculation(damage=100, hit=79)
        candidate = self.calculation(damage=200, hit=60)
        with (
            patch(
                "tools.ai_psychics.calculate_attack_with_weapon",
                side_effect=(baseline, candidate),
            ),
            patch(
                "tools.ai_psychics.calculate_max_hp",
                return_value=1000,
            ),
            patch(
                "tools.ai_psychics.pilot_will_delta",
                side_effect=lambda _pilot, trigger: {0: 0, 1: 20}[trigger],
            ) as will_delta,
        ):
            accepted = evaluate_native_ai_use_aim_against_unit(
                state, active.name, opponent.name, 0,
                self.field_grid(), is_first=True,
            )
        self.assertTrue(accepted.hit_gate_passed)
        self.assertEqual(accepted.hit_delta, 19)
        self.assertEqual(accepted.will_delta, 20)
        self.assertEqual(accepted.native_score, 60 * 19 * 20)
        self.assertTrue(accepted.native_return_value)
        self.assertTrue(accepted.probe_cancelled)
        self.assertTrue(accepted.final_temporary_activation_succeeded)
        self.assertEqual(will_delta.call_args_list[0].args[1], 1)
        self.assertEqual(will_delta.call_args_list[1].args[1], 0)
        self.assertEqual(pilot.pp_flags[0], 1)
        self.assertEqual(pilot.temp_pp_flags[0], 1)
        self.assertEqual(pilot.will_power, 160)

        # Type 1 permits this candidate but the exact product is 20,000;
        # native cmp / ble rejects it rather than selecting on equality.
        active.attack_type = 1
        baseline = self.calculation(damage=100, hit=70)
        candidate = self.calculation(damage=200, hit=50)
        pilot.pp_flags = (0,) * 15
        pilot.temp_pp_flags = (0,) * 15
        with (
            patch(
                "tools.ai_psychics.calculate_attack_with_weapon",
                side_effect=(baseline, candidate),
            ),
            patch("tools.ai_psychics.calculate_max_hp", return_value=1000),
            patch(
                "tools.ai_psychics.pilot_will_delta",
                side_effect=lambda _pilot, trigger: {0: 0, 1: 20}[trigger],
            ),
        ):
            boundary = evaluate_native_ai_use_aim_against_unit(
                state, active.name, opponent.name, 0,
                self.field_grid(), is_first=True,
            )
        self.assertEqual(boundary.native_score, 20000)
        self.assertFalse(boundary.native_return_value)
        self.assertFalse(boundary.final_temporary_activation_succeeded)
        self.assertEqual(pilot.pp_flags[0], 0)
        self.assertEqual(pilot.temp_pp_flags[0], 0)

    def test_aim_damaged_target_penalty_is_exactly_twenty_thousand(self):
        state, active, opponent, pilot, _other = self.make_state(attack_type=2)
        active.attack_type = 2
        pilot.pp_levels = (2,) + (0,) * 14
        opponent.current_hp = 999
        baseline = self.calculation(damage=100, hit=79)
        candidate = self.calculation(damage=200, hit=60)
        with (
            patch(
                "tools.ai_psychics.calculate_attack_with_weapon",
                side_effect=(baseline, candidate),
            ),
            patch("tools.ai_psychics.calculate_max_hp", return_value=1000),
            patch(
                "tools.ai_psychics.pilot_will_delta",
                side_effect=lambda _pilot, trigger: {0: 0, 1: 20}[trigger],
            ),
        ):
            report = evaluate_native_ai_use_aim_against_unit(
                state, active.name, opponent.name, 0,
                self.field_grid(), is_first=True,
            )
        self.assertEqual(report.damaged_target_penalty, 20000)
        self.assertEqual(report.native_score, 60 * 19 * 20 - 20000)
        self.assertFalse(report.native_return_value)
        self.assertEqual(pilot.pp_flags[0], 0)

    def test_aim_lethal_first_use_trigger5_is_mls_adjustment_after_hit_will_product(self):
        state, active, opponent, pilot, _other = self.make_state(attack_type=1)
        active.attack_type = 1
        pilot.pp_levels = (2,) + (0,) * 14
        opponent.current_hp = 1000
        baseline = self.calculation(damage=1000, hit=89)
        candidate = self.calculation(damage=1000, hit=50)
        values = {0: 0, 7: 10, 5: -2}
        with (
            patch(
                "tools.ai_psychics.calculate_attack_with_weapon",
                side_effect=(baseline, candidate),
            ),
            patch("tools.ai_psychics.calculate_max_hp", return_value=1000),
            patch(
                "tools.ai_psychics.pilot_will_delta",
                side_effect=lambda _pilot, trigger: values[trigger],
            ) as will_delta,
        ):
            report = evaluate_native_ai_use_aim_against_unit(
                state, active.name, opponent.name, 0,
                self.field_grid(), is_first=True,
            )
        # 50 * ((89 - 50) * (10 + 3 - 0) - 60 * -2) = 31,350.
        self.assertEqual(report.will_delta, 13)
        self.assertEqual(report.trigger5_delta, -2)
        self.assertEqual(report.trigger5_multiplier, 60)
        self.assertEqual(report.native_score, 31350)
        self.assertTrue(report.native_return_value)
        self.assertEqual(
            [call.args[1] for call in will_delta.call_args_list],
            [7, 0, 5],
        )

        pilot.pp_flags = (0,) * 15
        pilot.temp_pp_flags = (0,) * 15
        with (
            patch(
                "tools.ai_psychics.calculate_attack_with_weapon",
                side_effect=(baseline, candidate),
            ),
            patch("tools.ai_psychics.calculate_max_hp", return_value=1000),
            patch(
                "tools.ai_psychics.pilot_will_delta",
                side_effect=lambda _pilot, trigger: values[trigger],
            ) as will_delta_not_first,
        ):
            not_first = evaluate_native_ai_use_aim_against_unit(
                state, active.name, opponent.name, 0,
                self.field_grid(), is_first=False,
            )
        self.assertIsNone(not_first.trigger5_delta)
        self.assertEqual(not_first.trigger5_multiplier, 0)
        self.assertEqual(not_first.native_score, 50 * 39 * 13)
        self.assertEqual(
            [call.args[1] for call in will_delta_not_first.call_args_list],
            [7, 0],
        )

    def test_aim_attack_type_hit_gates_match_native_strict_boundaries(self):
        cases = (
            (3, 51, 60, False),
            (2, 80, 60, False),
            (2, 79, 59, False),
            (1, 89, 49, False),
        )
        for attack_type, baseline_hit, candidate_hit, expected in cases:
            with self.subTest(attack_type=attack_type, baseline_hit=baseline_hit,
                              candidate_hit=candidate_hit):
                state, active, opponent, pilot, _other = self.make_state(
                    attack_type=attack_type
                )
                active.attack_type = attack_type
                pilot.pp_levels = (2,) + (0,) * 14
                opponent.current_hp = 1000
                baseline = self.calculation(damage=100, hit=baseline_hit)
                candidate = self.calculation(damage=200, hit=candidate_hit)
                with (
                    patch(
                        "tools.ai_psychics.calculate_attack_with_weapon",
                        side_effect=(baseline, candidate),
                    ),
                    patch("tools.ai_psychics.calculate_max_hp", return_value=1000),
                    patch(
                        "tools.ai_psychics.pilot_will_delta",
                        side_effect=lambda _pilot, trigger: {0: 0, 1: 20}[trigger],
                    ),
                ):
                    report = evaluate_native_ai_use_aim_against_unit(
                        state, active.name, opponent.name, 0,
                        self.field_grid(), is_first=True,
                    )
                self.assertEqual(report.hit_gate_passed, expected)
                self.assertFalse(report.native_return_value)
                self.assertEqual(pilot.pp_flags[0], 0)
                self.assertEqual(pilot.temp_pp_flags[0], 0)




class NativeAIEludeFortifyTests(AIPsychicsTestCase):
    @staticmethod
    def calculation(*, damage: int, hit: int) -> AttackCalculation:
        return AttackCalculation(
            attacker_unit_name="Defender",
            defender_unit_name="Tianerx",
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
        return FieldTypeGrid("<elude-fortify>", 2, 1, (1, 1))

    def enable_elude_fortify(
        self,
        pilot: PilotState,
        *,
        pp1: int = 2,
        pp3: int = 3,
    ) -> None:
        levels = [0] * 15
        levels[1] = pp1
        levels[3] = pp3
        pilot.pp_levels = tuple(levels)
        pilot.pp_flags = (0,) * 15
        pilot.temp_pp_flags = (0,) * 15
        pilot.will_power = 160
        pilot.is_doom_pilot = False

    def test_elude_fortify_returns_before_calculation_when_neither_pp_is_learned(self):
        state, active, opponent, pilot, _other = self.make_state()
        pilot.pp_levels = (0,) * 15
        with patch("tools.ai_psychics.calculate_attack_with_weapon") as calculate:
            report = evaluate_native_ai_use_elude_and_fortify_against_unit(
                state, active.name, opponent.name, 1, self.field_grid()
            )
        calculate.assert_not_called()
        self.assertEqual(report.branch, "no_elude_or_fortify")
        self.assertEqual(report.selected_pp_indices, ())
        self.assertEqual(pilot.pp_flags, (0,) * 15)
        self.assertEqual(pilot.temp_pp_flags, (0,) * 15)

    def test_doom_pilot_can_select_elude_and_fortify_together(self):
        state, active, opponent, pilot, _other = self.make_state()
        self.enable_elude_fortify(pilot)
        pilot.is_doom_pilot = True
        active.current_hp = 900
        baseline = self.calculation(damage=500, hit=80)
        pp1_candidate = self.calculation(damage=500, hit=60)
        pp3_candidate = self.calculation(damage=400, hit=80)
        with patch(
            "tools.ai_psychics.calculate_attack_with_weapon",
            side_effect=(baseline, pp1_candidate, pp3_candidate),
        ) as calculate:
            report = evaluate_native_ai_use_elude_and_fortify_against_unit(
                state, active.name, opponent.name, 1, self.field_grid()
            )
        self.assertEqual(calculate.call_count, 3)
        self.assertEqual(report.selected_pp_indices, (1, 3))
        self.assertTrue(report.pp1_probe_cancelled)
        self.assertTrue(report.pp3_probe_cancelled)
        self.assertEqual(report.final_activation_results, ((1, True), (3, True)))
        self.assertEqual(pilot.pp_flags[1], 1)
        self.assertEqual(pilot.pp_flags[3], 1)
        self.assertEqual(pilot.temp_pp_flags[1], 1)
        self.assertEqual(pilot.temp_pp_flags[3], 1)
        self.assertEqual(pilot.will_power, 160)

    def test_attack_type3_fortify_uses_strict_residual_hp_and_current_hp_half(self):
        state, active, opponent, pilot, _other = self.make_state(attack_type=3)
        active.attack_type = 3
        self.enable_elude_fortify(pilot, pp1=1, pp3=2)
        active.current_hp = 800
        baseline = self.calculation(damage=500, hit=60)
        pp1_candidate = self.calculation(damage=500, hit=50)
        pp3_candidate = self.calculation(damage=400, hit=60)
        with (
            patch("tools.ai_psychics.calculate_attack_with_weapon",
                  side_effect=(baseline, pp1_candidate, pp3_candidate)),
            patch("tools.ai_psychics.calculate_max_hp", return_value=1000),
        ):
            boundary = evaluate_native_ai_use_elude_and_fortify_against_unit(
                state, active.name, opponent.name, 1, self.field_grid()
            )
        # 800 - 500 == 300, exactly 30% of maxHP; native comparison is strict.
        self.assertEqual(boundary.selected_pp_indices, ())

        active.current_hp = 801
        baseline = self.calculation(damage=502, hit=60)
        pp1_candidate = self.calculation(damage=502, hit=50)
        pp3_candidate = self.calculation(damage=400, hit=60)
        with (
            patch("tools.ai_psychics.calculate_attack_with_weapon",
                  side_effect=(baseline, pp1_candidate, pp3_candidate)),
            patch("tools.ai_psychics.calculate_max_hp", return_value=1000),
        ):
            accepted = evaluate_native_ai_use_elude_and_fortify_against_unit(
                state, active.name, opponent.name, 1, self.field_grid()
            )
        self.assertEqual(accepted.selected_pp_indices, (3,))
        self.assertTrue(accepted.final_activation_results[0][1])

    def test_attack_type2_uses_two_thirds_max_hp_and_pp_level_tiebreak(self):
        state, active, opponent, pilot, _other = self.make_state(attack_type=2)
        active.attack_type = 2
        self.enable_elude_fortify(pilot, pp1=2, pp3=3)
        active.current_hp = 900
        pilot.will_power = unit_will_requirement(state, active.name) + 10
        # Both PP candidates are eligible: PP1 cuts hit chance by 30;
        # PP3 lowers damage. The higher learned PP level chooses Fortify.
        baseline = self.calculation(damage=700, hit=90)
        pp1_candidate = self.calculation(damage=700, hit=60)
        pp3_candidate = self.calculation(damage=600, hit=90)
        with (
            patch("tools.ai_psychics.calculate_attack_with_weapon",
                  side_effect=(baseline, pp1_candidate, pp3_candidate)),
            patch("tools.ai_psychics.calculate_max_hp", return_value=1000),
        ):
            fortify = evaluate_native_ai_use_elude_and_fortify_against_unit(
                state, active.name, opponent.name, 1, self.field_grid()
            )
        self.assertEqual(fortify.selected_pp_indices, (3,))

        self.enable_elude_fortify(pilot, pp1=3, pp3=3)
        pilot.will_power = unit_will_requirement(state, active.name) + 10
        with (
            patch("tools.ai_psychics.calculate_attack_with_weapon",
                  side_effect=(baseline, pp1_candidate, pp3_candidate)),
            patch("tools.ai_psychics.calculate_max_hp", return_value=1000),
        ):
            elude = evaluate_native_ai_use_elude_and_fortify_against_unit(
                state, active.name, opponent.name, 1, self.field_grid()
            )
        self.assertEqual(elude.selected_pp_indices, (1,))

    def test_attack_type1_uses_max_hp_half_residual_and_current_hp_third(self):
        state, active, opponent, pilot, _other = self.make_state(attack_type=1)
        active.attack_type = 1
        self.enable_elude_fortify(pilot, pp1=1, pp3=2)
        active.current_hp = 700
        baseline = self.calculation(damage=400, hit=30)
        pp1_candidate = self.calculation(damage=400, hit=30)
        pp3_candidate = self.calculation(damage=300, hit=30)
        # 700 - 200 == 500, exactly half maxHP; native comparison is strict.
        baseline = self.calculation(damage=200, hit=30)
        pp1_candidate = self.calculation(damage=200, hit=30)
        pp3_candidate = self.calculation(damage=150, hit=30)
        with (
            patch("tools.ai_psychics.calculate_attack_with_weapon",
                  side_effect=(baseline, pp1_candidate, pp3_candidate)),
            patch("tools.ai_psychics.calculate_max_hp", return_value=1000),
        ):
            declined = evaluate_native_ai_use_elude_and_fortify_against_unit(
                state, active.name, opponent.name, 1, self.field_grid()
            )
        self.assertEqual(declined.selected_pp_indices, ())

        # 700 - 501 = 199 (<500), with damage >= currentHP/3.
        active.current_hp = 700
        baseline = self.calculation(damage=501, hit=30)
        pp1_candidate = self.calculation(damage=501, hit=30)
        pp3_candidate = self.calculation(damage=400, hit=30)
        with (
            patch("tools.ai_psychics.calculate_attack_with_weapon",
                  side_effect=(baseline, pp1_candidate, pp3_candidate)),
            patch("tools.ai_psychics.calculate_max_hp", return_value=1000),
        ):
            accepted = evaluate_native_ai_use_elude_and_fortify_against_unit(
                state, active.name, opponent.name, 1, self.field_grid()
            )
        self.assertEqual(accepted.selected_pp_indices, (3,))



    def test_elude_fortify_noop_does_not_require_counter_weapon_when_no_pp_learned(self):
        state, active, opponent, pilot, _other = self.make_state()
        pilot.pp_levels = (0,) * 15
        with patch("tools.ai_psychics.calculate_attack_with_weapon") as calculate:
            report = evaluate_native_ai_use_elude_and_fortify_against_unit(
                state, active.name, opponent.name, -1, self.field_grid()
            )
        calculate.assert_not_called()
        self.assertEqual(report.opponent_weapon_index, -1)
        self.assertEqual(report.branch, "no_elude_or_fortify")
        self.assertEqual(report.selected_pp_indices, ())


if __name__ == "__main__":
    unittest.main()
