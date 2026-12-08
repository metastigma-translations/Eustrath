from __future__ import annotations

import unittest

from tools.runtime_state import PilotState, RuntimeState
from tools.pilot_info import (
    PILOT_INFOS,
    PILOT_PP_THRESHOLDS,
    find_pilot_info,
    pilot_pp_level,
    resolve_pilot_info,
    set_pilot_level,
    PILOT_BATTLE_PP_USED_INDICES,
    clear_pilot_pp_flags,
    pilot_battle_pp_used,
    PILOT_TURN_PP_USED_INDICES,
    pilot_turn_pp_used,
    PILOT_MOVE_PP_USED_INDICES,
    pilot_move_pp_used,
    PILOT_REPAIR_PP_USED_INDICES,
    pilot_repair_pp_used,
    PILOT_ABILITY_COSTS,
    pilot_ability_cost,
    pilot_consume_temp_act_pps_cost,
    apply_battle_pilot_pp_usage,
    adjust_pilot_will_power,
    flush_pilot_will_power_change,
    pilot_temp_act_pp,
    pilot_cancel_temp_act_pp,
)


class PilotInfoTests(unittest.TestCase):
    def test_extracts_all_34_native_pilot_definitions(self):
        self.assertEqual(len(PILOT_INFOS), 34)
        luke = find_pilot_info("Luke")
        self.assertIsNotNone(luke)
        self.assertEqual(luke.pilot_id, 1)
        self.assertEqual(luke.common_name, "Braferd")
        self.assertEqual(
            (
                luke.ability.offense_power,
                luke.ability.defense_power,
                luke.ability.accuracy,
                luke.ability.dexterity,
                luke.ability.agility,
                luke.ability.wave_power,
                luke.ability.initial_will_power,
                luke.ability.min_critical,
                luke.ability.pilot_exp,
            ),
            (120, 106, 108, 110, 103, 118, 115, 3, 500),
        )
        self.assertIsNone(find_pilot_info("Braferd"))

    def test_resolve_initializes_pilot_id_abilities_will_and_pp_arrays(self):
        pilot = PilotState(name="Luke")
        resolve_pilot_info(pilot)
        self.assertEqual(pilot.pilot_id, 1)
        self.assertEqual(pilot.faction, 1)
        self.assertEqual(pilot.ability.offense_power, 120)
        self.assertEqual(pilot.ability.initial_will_power, 115)
        self.assertEqual(pilot.will_power, 115)
        self.assertEqual(pilot.level, 0)
        self.assertEqual(pilot.experience, 0)
        self.assertEqual(pilot.pp_levels, (0,) * 15)
        self.assertEqual(pilot.pp_flags, (0,) * 15)
        self.assertFalse(pilot.is_doom_pilot)
        self.assertFalse(pilot.is_mad_elemental)

    def test_special_pilot_types_derive_from_native_ids(self):
        doom = PilotState(name="Ascard")
        mad = PilotState(name="Mad Elemental")
        resolve_pilot_info(doom)
        resolve_pilot_info(mad)
        self.assertEqual(doom.pilot_id, 9)
        self.assertTrue(doom.is_doom_pilot)
        self.assertFalse(doom.is_mad_elemental)
        self.assertEqual(mad.pilot_id, 33)
        self.assertFalse(mad.is_doom_pilot)
        self.assertTrue(mad.is_mad_elemental)

    def test_native_pp_unlock_table_and_threshold_search(self):
        self.assertEqual(len(PILOT_PP_THRESHOLDS), 34)
        self.assertEqual(len(PILOT_PP_THRESHOLDS[0]), 15)
        self.assertEqual(PILOT_PP_THRESHOLDS[0][6], (0, 8, 57, 999, 999))
        self.assertEqual(pilot_pp_level(0, 6, 0), 1)
        self.assertEqual(pilot_pp_level(0, 6, 8), 2)
        self.assertEqual(pilot_pp_level(0, 6, 57), 3)
        self.assertEqual(PILOT_PP_THRESHOLDS[1][10], (14, 64, 999, 999, 999))
        self.assertEqual(pilot_pp_level(1, 10, 13), 0)
        self.assertEqual(pilot_pp_level(1, 10, 14), 1)
        self.assertEqual(pilot_pp_level(1, 10, 64), 2)

    def test_set_level_caps_at_99_and_recalculates_all_pp_levels(self):
        pilot = PilotState(name="Luke")
        resolve_pilot_info(pilot)
        pilot.experience = 1234
        set_pilot_level(pilot, 200, clear_experience=True)
        self.assertEqual(pilot.level, 99)
        self.assertEqual(pilot.experience, 0)
        self.assertEqual(pilot.pp_levels[10], 2)
        self.assertEqual(pilot.pp_flags, (0,) * 15)

        set_pilot_level(pilot, 14, clear_experience=False)
        self.assertEqual(pilot.level, 14)
        self.assertEqual(pilot.pp_levels[10], 1)
        self.assertEqual(pilot.experience, 0)

    def test_resolve_is_idempotent_and_does_not_reset_runtime_pp_state(self):
        pilot = PilotState(name="Tiana")
        resolve_pilot_info(pilot)
        pilot.pp_levels = tuple([9] * 15)
        pilot.pp_flags = tuple([1] * 15)
        pilot.level = 8
        pilot.faction = 0
        pilot.player_controlled = True
        resolve_pilot_info(pilot)
        self.assertEqual(pilot.pp_levels, (9,) * 15)
        self.assertEqual(pilot.pp_flags, (1,) * 15)
        self.assertEqual(pilot.level, 8)
        self.assertEqual(pilot.faction, 0)
        self.assertTrue(pilot.player_controlled)

    def test_initialize_with_pilot_id_defaults_player_controlled_false(self):
        pilot = PilotState(name="Officer A")
        resolve_pilot_info(pilot)
        self.assertFalse(pilot.player_controlled)

        # GameStage.pilotJoin: is a separate native transition.
        pilot.player_controlled = True
        resolve_pilot_info(pilot)
        self.assertTrue(pilot.player_controlled)

    def test_known_pilot_id_fills_native_player_controlled_default_only_when_unknown(self):
        pilot = PilotState(name="Luke", pilot_id=1)
        resolve_pilot_info(pilot)
        self.assertFalse(pilot.player_controlled)
        pilot.player_controlled = True
        resolve_pilot_info(pilot)
        self.assertTrue(pilot.player_controlled)

    def test_invalid_ids_and_pp_indices_fail_closed(self):
        with self.assertRaisesRegex(ValueError, "0..33"):
            pilot_pp_level(34, 0, 1)
        with self.assertRaisesRegex(ValueError, "0..14"):
            pilot_pp_level(0, 15, 1)


class PilotWillPowerFlushTests(unittest.TestCase):
    def make_pilot(self, name="Luke"):
        pilot = PilotState(name=name)
        resolve_pilot_info(pilot)
        return pilot

    def test_normal_pilot_flush_clamps_to_native_20_180_range_and_returns_actual_delta(self):
        pilot = self.make_pilot()
        pilot.will_power = 150
        pilot.will_power_change = 80

        report = flush_pilot_will_power_change(pilot)

        self.assertEqual(report.will_power_before, 150)
        self.assertEqual(report.pending_will_change, 80)
        self.assertEqual(report.will_power_after, 180)
        self.assertEqual(report.displayed_change, 30)
        self.assertEqual(pilot.will_power, 180)
        self.assertEqual(pilot.will_power_change, 0)
        self.assertFalse(report.ignored_special_pilot)

    def test_normal_pilot_flush_enforces_minimum_will(self):
        pilot = self.make_pilot()
        pilot.will_power = 40
        pilot.will_power_change = -100

        report = flush_pilot_will_power_change(pilot)

        self.assertEqual(pilot.will_power, 20)
        self.assertEqual(report.displayed_change, -20)
        self.assertEqual(pilot.will_power_change, 0)

    def test_outburst_pilot_uses_native_150_300_will_range(self):
        pilot = self.make_pilot()
        pilot.outburst = True
        pilot.will_power = 220
        pilot.will_power_change = 120

        report = flush_pilot_will_power_change(pilot)

        self.assertEqual(pilot.will_power, 300)
        self.assertEqual(report.displayed_change, 80)
        self.assertEqual(pilot.will_power_change, 0)

    def test_doom_pilot_and_mad_elemental_ignore_pending_will_but_clear_it(self):
        for name in ("Ascard", "Mad Elemental"):
            with self.subTest(pilot=name):
                pilot = self.make_pilot(name)
                before = pilot.will_power
                pilot.will_power_change = 75

                report = flush_pilot_will_power_change(pilot)

                self.assertEqual(pilot.will_power, before)
                self.assertEqual(report.displayed_change, 0)
                self.assertTrue(report.ignored_special_pilot)
                self.assertEqual(pilot.will_power_change, 0)

    def test_adjust_will_power_uses_signed_int32_addition(self):
        pilot = self.make_pilot()
        pilot.will_power = (1 << 31) - 10
        result = adjust_pilot_will_power(pilot, 20)

        # The int32 addition wraps negative, then native minimum clamp applies.
        self.assertEqual(result, 20)
        self.assertEqual(pilot.will_power, (1 << 31) - 10)

    def test_malformed_pending_will_fails_without_clearing_it(self):
        pilot = self.make_pilot()
        pilot.will_power = 100
        pilot.will_power_change = None

        with self.assertRaisesRegex(ValueError, "signed 32-bit integer"):
            flush_pilot_will_power_change(pilot)

        self.assertEqual(pilot.will_power, 100)
        self.assertIsNone(pilot.will_power_change)



class PilotBattlePPUseTests(unittest.TestCase):
    def make_pilot(self):
        pilot = PilotState(name="Tiana")
        resolve_pilot_info(pilot)
        pilot.pp_levels = tuple(range(15))
        pilot.pp_flags = (1,) * 15
        return pilot

    def test_battle_pp_used_clears_exact_native_index_vector_only(self):
        pilot = self.make_pilot()
        levels_before = pilot.pp_levels

        cleared = pilot_battle_pp_used(pilot)

        self.assertEqual(cleared, (0, 1, 2, 3, 4, 6, 9, 12, 14))
        self.assertEqual(cleared, PILOT_BATTLE_PP_USED_INDICES)
        expected = [1] * 15
        for index in cleared:
            expected[index] = 0
        self.assertEqual(pilot.pp_flags, tuple(expected))
        self.assertEqual(pilot.pp_levels, levels_before)

    def test_clear_pp_flags_validates_all_inputs_before_mutating(self):
        pilot = self.make_pilot()
        before = pilot.pp_flags
        with self.assertRaisesRegex(ValueError, "0..14"):
            clear_pilot_pp_flags(pilot, (2, 15))
        self.assertEqual(pilot.pp_flags, before)

    def test_clear_pp_flags_fails_closed_for_missing_or_malformed_native_array(self):
        pilot = self.make_pilot()
        pilot.pp_flags = None
        with self.assertRaisesRegex(ValueError, "15-entry"):
            pilot_battle_pp_used(pilot)
        pilot.pp_flags = (1,) * 14
        with self.assertRaisesRegex(ValueError, "15-entry"):
            pilot_battle_pp_used(pilot)
        pilot.pp_flags = (1,) * 14 + (256,)
        with self.assertRaisesRegex(ValueError, "unsigned byte"):
            pilot_battle_pp_used(pilot)


class PilotTurnPPUseTests(unittest.TestCase):
    def make_pilot(self):
        pilot = PilotState(name="Tiana")
        resolve_pilot_info(pilot)
        pilot.pp_levels = tuple(range(15))
        pilot.pp_flags = (1,) * 15
        return pilot

    def test_turn_pp_used_clears_exact_native_three_index_vector(self):
        pilot = self.make_pilot()
        levels_before = pilot.pp_levels

        cleared = pilot_turn_pp_used(pilot)

        self.assertEqual(PILOT_TURN_PP_USED_INDICES, (5, 8, 13))
        self.assertEqual(cleared, (5, 8, 13))
        expected = [1] * 15
        for index in (5, 8, 13):
            expected[index] = 0
        self.assertEqual(pilot.pp_flags, tuple(expected))
        self.assertEqual(pilot.pp_levels, levels_before)

    def test_turn_pp_used_fails_closed_for_malformed_flags(self):
        pilot = self.make_pilot()
        before_levels = pilot.pp_levels
        pilot.pp_flags = (1,) * 14
        with self.assertRaisesRegex(ValueError, "15-entry"):
            pilot_turn_pp_used(pilot)
        self.assertEqual(pilot.pp_levels, before_levels)
        self.assertEqual(pilot.pp_flags, (1,) * 14)


class PilotMovePPUseTests(unittest.TestCase):
    def make_pilot(self):
        pilot = PilotState(name="Luke")
        resolve_pilot_info(pilot)
        pilot.pp_levels = tuple(range(15))
        pilot.pp_flags = (1,) * 15
        return pilot

    def test_move_pp_used_clears_only_native_pp10_flag(self):
        pilot = self.make_pilot()
        levels_before = pilot.pp_levels

        cleared = pilot_move_pp_used(pilot)

        self.assertEqual(PILOT_MOVE_PP_USED_INDICES, (10,))
        self.assertEqual(cleared, (10,))
        expected = [1] * 15
        expected[10] = 0
        self.assertEqual(pilot.pp_flags, tuple(expected))
        self.assertEqual(pilot.pp_levels, levels_before)

    def test_move_pp_used_fails_closed_for_malformed_flags(self):
        pilot = self.make_pilot()
        pilot.pp_flags = (1,) * 14
        with self.assertRaisesRegex(ValueError, "15-entry"):
            pilot_move_pp_used(pilot)
        self.assertEqual(pilot.pp_flags, (1,) * 14)


class PilotTempActPPConsumptionTests(unittest.TestCase):
    def make_pilot(self):
        pilot = PilotState(name="Tiana")
        resolve_pilot_info(pilot)
        pilot.pp_levels = (0,) * 15
        pilot.pp_flags = (1,) * 15
        pilot.will_power_change = 7
        return pilot

    def test_extracts_all_15_native_ability_costs(self):
        self.assertEqual(
            PILOT_ABILITY_COSTS,
            (1, 1, 2, 2, 2, 5, 3, 4, 3, 2, 2, 5, 4, 9, 5),
        )
        self.assertEqual(tuple(pilot_ability_cost(i) for i in range(15)), PILOT_ABILITY_COSTS)
        with self.assertRaisesRegex(ValueError, "0..14"):
            pilot_ability_cost(15)

    def test_consumes_only_flagged_slots_with_zero_active_pp_level(self):
        pilot = self.make_pilot()
        levels = [0] * 15
        levels[2] = 1
        levels[7] = 2
        pilot.pp_levels = tuple(levels)
        flags_before = pilot.pp_flags
        levels_before = pilot.pp_levels

        report = pilot_consume_temp_act_pps_cost(pilot)

        expected_indices = tuple(i for i in range(15) if i not in (2, 7))
        expected_cost = sum(PILOT_ABILITY_COSTS[i] for i in expected_indices)
        self.assertEqual(report.consumed_indices, expected_indices)
        self.assertEqual(report.total_cost, expected_cost)
        self.assertEqual(report.will_power_change_before, 7)
        self.assertEqual(report.will_power_change_after, 7 - expected_cost)
        expected_flags = list(flags_before)
        for i in expected_indices:
            expected_flags[i] = 0
        self.assertEqual(pilot.pp_flags, tuple(expected_flags))
        self.assertEqual(pilot.pp_levels, levels_before)

    def test_unflagged_or_active_level_slots_are_not_consumed(self):
        pilot = self.make_pilot()
        flags = [0] * 15
        flags[3] = 1
        flags[8] = 1
        levels = [0] * 15
        levels[8] = 1
        pilot.pp_flags = tuple(flags)
        pilot.pp_levels = tuple(levels)

        report = pilot_consume_temp_act_pps_cost(pilot)

        self.assertEqual(report.consumed_indices, (3,))
        self.assertEqual(report.total_cost, PILOT_ABILITY_COSTS[3])
        self.assertEqual(pilot.pp_flags[3], 0)
        self.assertEqual(pilot.pp_flags[8], 1)
        self.assertEqual(pilot.pp_levels, tuple(levels))

    def test_missing_or_malformed_pp_arrays_fail_before_any_mutation(self):
        pilot = self.make_pilot()
        before = (pilot.pp_flags, pilot.pp_levels, pilot.will_power_change)
        pilot.pp_levels = None
        with self.assertRaisesRegex(ValueError, "PP level array"):
            pilot_consume_temp_act_pps_cost(pilot)
        pilot.pp_levels = (0,) * 15
        pilot.pp_flags = (1,) * 14
        with self.assertRaisesRegex(ValueError, "PP flag array"):
            pilot_consume_temp_act_pps_cost(pilot)
        pilot.pp_flags = (1,) * 15
        pilot.will_power_change = 1 << 31
        with self.assertRaisesRegex(ValueError, "signed 32-bit"):
            pilot_consume_temp_act_pps_cost(pilot)
        self.assertEqual(pilot.pp_flags, (1,) * 15)
        self.assertEqual(pilot.pp_levels, (0,) * 15)


class PilotTemporaryPPActivationTests(unittest.TestCase):
    def make_state(self, *, will_power: int = 120, ability_index: int = 9):
        state = RuntimeState()
        pilot = PilotState(
            name="Tiana",
            level=20,
            experience=0,
            will_power=will_power,
        )
        resolve_pilot_info(pilot)
        levels = [0] * 15
        levels[ability_index] = 2
        pilot.pp_levels = tuple(levels)
        pilot.pp_flags = (0,) * 15
        pilot.temp_pp_flags = (0,) * 15
        state.pilots[pilot.name] = pilot
        return state, pilot

    def test_temporary_pp_sets_both_native_flags_and_cancel_restores_them(self):
        state, pilot = self.make_state()
        levels_before = pilot.pp_levels
        will_before = pilot.will_power

        self.assertTrue(pilot_temp_act_pp(state, pilot.name, 9))

        self.assertEqual(pilot.pp_flags[9], 1)
        self.assertEqual(pilot.temp_pp_flags[9], 1)
        self.assertEqual(pilot.pp_levels, levels_before)
        self.assertEqual(pilot.will_power, will_before)

        self.assertTrue(pilot_cancel_temp_act_pp(pilot, 9))

        self.assertEqual(pilot.pp_flags[9], 0)
        self.assertEqual(pilot.temp_pp_flags[9], 0)
        self.assertEqual(pilot.pp_levels, levels_before)
        self.assertEqual(pilot.will_power, will_before)

    def test_temp_activation_is_rejected_for_native_special_pp7_and_pp11(self):
        for index in (7, 11):
            with self.subTest(index=index):
                state, pilot = self.make_state(ability_index=index)

                self.assertFalse(pilot_temp_act_pp(state, pilot.name, index))
                self.assertEqual(pilot.pp_flags[index], 0)
                self.assertEqual(pilot.temp_pp_flags[index], 0)
                self.assertFalse(pilot_cancel_temp_act_pp(pilot, index))

    def test_cannot_temporarily_activate_an_already_used_pp_slot(self):
        state, pilot = self.make_state()
        flags = list(pilot.pp_flags)
        flags[9] = 1
        pilot.pp_flags = tuple(flags)

        self.assertFalse(pilot_temp_act_pp(state, pilot.name, 9))
        self.assertEqual(pilot.pp_flags[9], 1)
        self.assertEqual(pilot.temp_pp_flags[9], 0)

    def test_cancel_only_clears_a_slot_marked_in_temp_pp_flags(self):
        _state, pilot = self.make_state()
        flags = list(pilot.pp_flags)
        flags[5] = 1
        pilot.pp_flags = tuple(flags)

        self.assertFalse(pilot_cancel_temp_act_pp(pilot, 5))
        self.assertEqual(pilot.pp_flags[5], 1)
        self.assertEqual(pilot.temp_pp_flags[5], 0)

    def test_temporary_pp_respects_native_will_and_level_gates(self):
        state, pilot = self.make_state(will_power=49)
        self.assertFalse(pilot_temp_act_pp(state, pilot.name, 9))
        self.assertEqual(pilot.pp_flags[9], 0)
        self.assertEqual(pilot.temp_pp_flags[9], 0)

        pilot.will_power = 120
        levels = list(pilot.pp_levels)
        levels[9] = 0
        pilot.pp_levels = tuple(levels)
        self.assertFalse(pilot_temp_act_pp(state, pilot.name, 9))
        self.assertEqual(pilot.pp_flags[9], 0)
        self.assertEqual(pilot.temp_pp_flags[9], 0)


class BattlePilotPPUsageOrderTests(unittest.TestCase):
    def make_pilot(self, name):
        pilot = PilotState(name=name)
        resolve_pilot_info(pilot)
        pilot.pp_levels = (0,) * 15
        pilot.pp_flags = (1,) * 15
        pilot.will_power_change = 0
        return pilot

    def test_battle_finish_pp_cleanup_uses_native_four_call_order(self):
        attacker = self.make_pilot("Tiana")
        opponent = self.make_pilot("Luke")

        report = apply_battle_pilot_pp_usage(attacker, opponent)

        # battlePPUsed clears the nine native battle slots first. Then
        # consumeTempActPPsCost charges only the six remaining flagged slots.
        self.assertEqual(report.attacker_battle_indices, (0, 1, 2, 3, 4, 6, 9, 12, 14))
        self.assertEqual(report.opponent_battle_indices, report.attacker_battle_indices)
        remaining = (5, 7, 8, 10, 11, 13)
        expected_cost = sum(PILOT_ABILITY_COSTS[i] for i in remaining)
        self.assertEqual(report.attacker_temp_consumption.consumed_indices, remaining)
        self.assertEqual(report.opponent_temp_consumption.consumed_indices, remaining)
        self.assertEqual(attacker.will_power_change, -expected_cost)
        self.assertEqual(opponent.will_power_change, -expected_cost)
        self.assertEqual(attacker.pp_flags, (0,) * 15)
        self.assertEqual(opponent.pp_flags, (0,) * 15)

    def test_repair_pp_used_clears_only_native_slot_six(self):
        pilot = PilotState(name="Evelin")
        resolve_pilot_info(pilot)
        flags = [0] * 15
        flags[5] = 1
        flags[6] = 1
        flags[8] = 1
        pilot.pp_flags = tuple(flags)
        levels_before = pilot.pp_levels

        cleared = pilot_repair_pp_used(pilot)

        self.assertEqual(PILOT_REPAIR_PP_USED_INDICES, (6,))
        self.assertEqual(cleared, (6,))
        self.assertEqual(pilot.pp_flags[5], 1)
        self.assertEqual(pilot.pp_flags[6], 0)
        self.assertEqual(pilot.pp_flags[8], 1)
        self.assertEqual(pilot.pp_levels, levels_before)

    def test_active_level_temp_flags_are_preserved_after_battle_use(self):
        attacker = self.make_pilot("Tiana")
        opponent = self.make_pilot("Luke")
        levels = [0] * 15
        levels[5] = 2
        attacker.pp_levels = tuple(levels)

        report = apply_battle_pilot_pp_usage(attacker, opponent)

        self.assertNotIn(5, report.attacker_temp_consumption.consumed_indices)
        self.assertEqual(attacker.pp_flags[5], 1)
        self.assertEqual(attacker.will_power_change, -sum(
            PILOT_ABILITY_COSTS[i] for i in (7, 8, 10, 11, 13)
        ))

    def test_nil_pilot_messages_are_noops(self):
        opponent = self.make_pilot("Luke")
        flags_before = opponent.pp_flags
        report = apply_battle_pilot_pp_usage(None, opponent)
        self.assertIsNone(report.attacker_pilot_name)
        self.assertIsNone(report.attacker_temp_consumption)
        self.assertEqual(opponent.pp_flags, (0,) * 15)
        self.assertEqual(opponent.will_power_change, -sum(
            PILOT_ABILITY_COSTS[i] for i in (5, 7, 8, 10, 11, 13)
        ))
        self.assertNotEqual(flags_before, opponent.pp_flags)

    def test_same_pilot_in_both_roles_is_processed_in_native_order_without_double_charge(self):
        pilot = self.make_pilot("Tiana")
        report = apply_battle_pilot_pp_usage(pilot, pilot)
        self.assertEqual(report.attacker_battle_indices, report.opponent_battle_indices)
        self.assertEqual(report.attacker_temp_consumption.total_cost, 28)
        self.assertEqual(report.opponent_temp_consumption.total_cost, 0)
        self.assertEqual(pilot.will_power_change, -28)

    def test_invalid_opponent_state_fails_before_attacker_is_mutated(self):
        attacker = self.make_pilot("Tiana")
        opponent = self.make_pilot("Luke")
        before = (attacker.pp_flags, attacker.will_power_change)
        opponent.pp_flags = (1,) * 14
        with self.assertRaisesRegex(ValueError, "15-entry PP flag array"):
            apply_battle_pilot_pp_usage(attacker, opponent)
        self.assertEqual((attacker.pp_flags, attacker.will_power_change), before)


if __name__ == "__main__":
    unittest.main()
