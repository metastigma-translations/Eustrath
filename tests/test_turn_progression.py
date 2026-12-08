from __future__ import annotations

import struct
import unittest

from tools.runtime_state import Position, RuntimeState
from tools.turn_progression import apply_finish_turn_unit_effects


class FinishTurnUnitEffectsTests(unittest.TestCase):
    def _active_unit_state(self):
        state = RuntimeState()
        unit = state.unit("Scout-1")
        pilot = state.pilot("Luke")
        unit.pilot_name = pilot.name
        pilot.unit_name = unit.name
        pilot.pp_levels = (0,) * 15
        flags = [0] * 15
        flags[10] = 1
        pilot.pp_flags = tuple(flags)
        pilot.all_pp_used = False
        unit.cell_position = Position(2, 3)
        unit.action_gauge = 15000.0
        state.stage.active_unit = unit.name
        state.stage.did_move = True
        state.stage.did_attack = False
        state.stage.did_repair = False
        return state, unit, pilot

    def test_move_dispatches_final_cell_event_clears_pp10_and_spends_action_gauge(self):
        state, unit, pilot = self._active_unit_state()
        event = {
            "condition_id": 0,
            "subject": {"kind": "unit", "value": "Scout-1"},
            "object": {"kind": "pos", "value": "2 3"},
            "source_line": 19,
        }
        state.stage.event_set.append(event)

        report = apply_finish_turn_unit_effects(state)

        self.assertEqual(report.active_unit, "Scout-1")
        self.assertEqual(report.moved_event_lines, (19,))
        self.assertTrue(report.movement_pp_flag_cleared)
        self.assertEqual(pilot.pp_flags[10], 0)
        self.assertEqual(pilot.pp_levels[10], 0)
        self.assertEqual(report.action_gauge_cost, 8000.0)
        self.assertEqual(unit.action_gauge, 7000.0)
        self.assertEqual(len(state.stage.scene_event_queue), 1)
        self.assertEqual(state.stage.scene_event_queue[0], event)

    def test_move_event_is_deduplicated_but_native_pp_and_gauge_effects_still_run(self):
        state, unit, pilot = self._active_unit_state()
        event = {
            "condition_id": 0,
            "subject": {"kind": "unit", "value": "Scout-1"},
            "object": {"kind": "pos", "value": "2 3"},
            "source_line": 20,
        }
        state.stage.event_set.append(event)
        state.stage.scene_event_queue.append(event)
        unit.action_gauge = 12000.0

        report = apply_finish_turn_unit_effects(state)

        self.assertEqual(report.moved_event_lines, ())
        self.assertTrue(report.movement_pp_flag_cleared)
        self.assertEqual(pilot.pp_flags[10], 0)
        self.assertEqual(unit.action_gauge, 4000.0)

    def test_pp13_suppresses_only_action_gauge_decrement(self):
        state, unit, pilot = self._active_unit_state()
        levels = [0] * 15
        flags = list(pilot.pp_flags)
        levels[13] = 1
        flags[13] = 1
        pilot.pp_levels = tuple(levels)
        pilot.pp_flags = tuple(flags)

        report = apply_finish_turn_unit_effects(state)

        self.assertTrue(report.movement_pp_flag_cleared)
        self.assertEqual(pilot.pp_flags[10], 0)
        self.assertTrue(report.action_gauge_suppressed_by_pp13)
        self.assertEqual(report.action_gauge_cost, 8000.0)
        self.assertEqual(unit.action_gauge, 15000.0)

    def test_no_action_uses_native_six_thousand_point_gauge_decrement(self):
        state = RuntimeState()
        unit = state.unit("Scout-1")
        unit.action_gauge = 42.5
        state.stage.active_unit = unit.name
        state.stage.did_move = False
        state.stage.did_attack = False
        state.stage.did_repair = False

        report = apply_finish_turn_unit_effects(state)

        self.assertEqual(report.action_gauge_cost, 6000.0)
        self.assertEqual(unit.action_gauge, -5957.5)
        self.assertFalse(report.action_gauge_suppressed_by_pp13)

    def test_attack_or_repair_also_uses_full_action_gauge_decrement(self):
        for flag_name in ("did_attack", "did_repair"):
            with self.subTest(flag=flag_name):
                state = RuntimeState()
                unit = state.unit("Scout-1")
                unit.action_gauge = 12000.0
                state.stage.active_unit = unit.name
                state.stage.did_move = False
                state.stage.did_attack = flag_name == "did_attack"
                state.stage.did_repair = flag_name == "did_repair"

                report = apply_finish_turn_unit_effects(state)

                self.assertEqual(report.action_gauge_cost, 10000.0)
                self.assertEqual(unit.action_gauge, 2000.0)

    def test_missing_position_does_not_consume_pp_or_gauge(self):
        state, unit, pilot = self._active_unit_state()
        unit.cell_position = None

        with self.assertRaisesRegex(ValueError, "no resolved cellPosition"):
            apply_finish_turn_unit_effects(state)

        self.assertEqual(pilot.pp_flags[10], 1)
        self.assertEqual(unit.action_gauge, 15000.0)
        self.assertEqual(state.stage.scene_event_queue, [])

    def test_unknown_finish_turn_flags_fail_closed(self):
        state, unit, pilot = self._active_unit_state()
        state.stage.did_repair = None

        with self.assertRaisesRegex(ValueError, "known did_move"):
            apply_finish_turn_unit_effects(state)

        self.assertEqual(pilot.pp_flags[10], 1)
        self.assertEqual(unit.action_gauge, 15000.0)

    def test_no_active_unit_is_a_native_noop_for_unit_accounting(self):
        state = RuntimeState()
        report = apply_finish_turn_unit_effects(state)

        self.assertIsNone(report.active_unit)
        self.assertIsNone(report.action_gauge_cost)




    def test_move_finish_turn_calls_native_move_pp_cleanup_and_preserves_other_slots(self):
        state = RuntimeState()
        unit = state.unit("Scout-1")
        pilot = state.pilot("Luke")
        unit.pilot_name = pilot.name
        pilot.pp_levels = (0,) * 15
        pilot.pp_flags = (1,) * 15
        pilot.all_pp_used = False
        unit.cell_position = Position(4, 7)
        unit.action_gauge = 15000.0
        state.stage.active_unit = unit.name
        state.stage.did_move = True
        state.stage.did_attack = False
        state.stage.did_repair = False
        before_levels = pilot.pp_levels

        report = apply_finish_turn_unit_effects(state)

        expected_flags = [1] * 15
        expected_flags[10] = 0
        self.assertEqual(pilot.pp_flags, tuple(expected_flags))
        self.assertEqual(pilot.pp_levels, before_levels)
        self.assertTrue(report.movement_pp_flag_cleared)
        self.assertEqual(unit.action_gauge, 7000.0)

    def test_move_plus_attack_uses_native_full_action_cost(self):
        state, unit, pilot = self._active_unit_state()
        state.stage.did_attack = True
        report = apply_finish_turn_unit_effects(state)
        self.assertEqual(report.action_gauge_cost, 10000.0)
        self.assertEqual(unit.action_gauge, 5000.0)
        self.assertEqual(pilot.pp_flags[10], 0)

    def test_no_action_triggers_native_will_index_ten_before_gauge_decrement(self):
        from tools.battle_finish import pilot_will_delta
        from tools.pilot_info import resolve_pilot_info

        state = RuntimeState()
        unit = state.unit("Scout-1")
        pilot = state.pilot("Luke")
        resolve_pilot_info(pilot)
        pilot.will_power_change = 7
        pilot.pp_levels = (0,) * 15
        pilot.pp_flags = (0,) * 15
        unit.pilot_name = pilot.name
        unit.action_gauge = 12000.0
        state.stage.active_unit = unit.name
        state.stage.did_move = False
        state.stage.did_attack = False
        state.stage.did_repair = False

        report = apply_finish_turn_unit_effects(state)

        delta = pilot_will_delta(pilot, 10)
        self.assertEqual(report.will_trigger_index, 10)
        self.assertEqual(report.will_power_change_delta, delta)
        self.assertEqual(report.will_power_change_before, 7)
        self.assertEqual(report.will_power_change_after, 7 + delta)
        self.assertEqual(pilot.will_power_change, 7 + delta)
        self.assertEqual(report.action_gauge_cost, 6000.0)
        self.assertEqual(unit.action_gauge, 6000.0)

    def test_idle_will_trigger_fails_closed_before_mutating_state(self):
        from tools.pilot_info import resolve_pilot_info

        state = RuntimeState()
        unit = state.unit("Scout-1")
        pilot = state.pilot("Luke")
        resolve_pilot_info(pilot)
        pilot.will_power_change = None
        pilot.pp_levels = (0,) * 15
        pilot.pp_flags = (0,) * 15
        unit.pilot_name = pilot.name
        unit.action_gauge = 12000.0
        state.stage.active_unit = unit.name
        state.stage.did_move = False
        state.stage.did_attack = False
        state.stage.did_repair = False

        with self.assertRaisesRegex(ValueError, "signed 32-bit integer"):
            apply_finish_turn_unit_effects(state)

        self.assertEqual(unit.action_gauge, 12000.0)
        self.assertIsNone(pilot.will_power_change)


class ActiveUnitSelectionTests(unittest.TestCase):
    def _add_unit(
        self,
        state: RuntimeState,
        unit_name: str,
        pilot_name: str | None,
        *,
        agility: int = 100,
        action_gauge: float = 0.0,
        player_controlled: bool = False,
    ):
        unit = state.unit(unit_name)
        unit.pilot_name = pilot_name
        unit.action_gauge = action_gauge
        unit.stay_until_time = 0.0
        if pilot_name is not None:
            pilot = state.pilot(pilot_name)
            pilot.ability.agility = agility
            pilot.player_controlled = player_controlled
            pilot.all_pp_used = False
            pilot.pp_levels = (0,) * 15
            pilot.pp_flags = (0,) * 15
        return unit

    def test_orders_by_remaining_turn_then_name_and_advances_gauges(self):
        from tools.turn_progression import select_next_active_unit

        state = RuntimeState()
        slow = self._add_unit(state, "Zeta", "P-Z", agility=50, player_controlled=True)
        fast_b = self._add_unit(state, "Beta", "P-B", agility=100)
        fast_a = self._add_unit(state, "Alpha", "P-A", agility=100)
        state.stage.live_units = [slow.name, fast_b.name, fast_a.name]

        report = select_next_active_unit(state)

        self.assertEqual(report.active_unit, "Alpha")
        self.assertEqual(report.ordered_units, ("Alpha", "Beta", "Zeta"))
        self.assertEqual(state.stage.live_units, ["Alpha", "Beta", "Zeta"])
        self.assertEqual(state.stage.active_unit, "Alpha")
        self.assertEqual(report.remaining_turn, 100.0)
        self.assertEqual(state.stage.time_tick, 100.0)
        self.assertEqual(state.stage.stage_time, 100.0)
        self.assertEqual(fast_a.action_gauge, 10000.0)
        self.assertEqual(fast_b.action_gauge, 10000.0)
        self.assertEqual(slow.action_gauge, 5000.0)

    def test_pp8_bonus_and_boss_unit_pilot_delegation(self):
        from tools.turn_progression import select_next_active_unit

        state = RuntimeState()
        boss = self._add_unit(state, "Boss", "BossPilot", agility=100)
        boss_pilot = state.pilots["BossPilot"]
        levels = [0] * 15
        flags = [0] * 15
        levels[8] = 1
        flags[8] = 1
        boss_pilot.pp_levels = tuple(levels)
        boss_pilot.pp_flags = tuple(flags)

        body = self._add_unit(state, "Body", "BodyPilot", agility=1)
        body.boss_unit_name = boss.name
        other = self._add_unit(state, "Other", "OtherPilot", agility=110, player_controlled=True)
        state.stage.live_units = [body.name, other.name]

        report = select_next_active_unit(state)

        self.assertEqual(report.active_unit, "Body")
        expected = struct.unpack("<f", struct.pack("<f", 10000.0 / 120.0))[0]
        self.assertEqual(report.remaining_turn, expected)

    def test_no_live_player_controlled_pilot_sets_game_over(self):
        from tools.turn_progression import select_next_active_unit

        state = RuntimeState()
        unit = self._add_unit(state, "Enemy", "EnemyPilot", player_controlled=False)
        state.stage.live_units = [unit.name]

        report = select_next_active_unit(state)

        self.assertIsNone(report.active_unit)
        self.assertTrue(report.game_over)
        self.assertTrue(report.stage_over)
        self.assertTrue(state.stage.is_game_over)

    def test_existing_stage_end_preserves_active_unit(self):
        from tools.turn_progression import select_next_active_unit

        state = RuntimeState()
        unit = self._add_unit(state, "Scout", "Pilot", player_controlled=True)
        state.stage.live_units = [unit.name]
        state.stage.active_unit = "Previous"
        state.stage.next_scenario_name = "Stage02"

        report = select_next_active_unit(state)

        self.assertIsNone(report.active_unit)
        self.assertTrue(report.stage_over)
        self.assertEqual(state.stage.active_unit, "Previous")
        self.assertEqual(unit.action_gauge, 0.0)

    def test_time_elapsed_increases_action_gauge_and_decrements_stay_time(self):
        from tools.turn_progression import select_next_active_unit

        state = RuntimeState()
        active = self._add_unit(state, "Active", "Pilot", agility=100, player_controlled=True)
        waiting = self._add_unit(state, "Waiting", None, action_gauge=2000.0)
        waiting.stay_until_time = 50.0
        waiting.move_pattern = 5
        state.stage.live_units = [waiting.name, active.name]

        report = select_next_active_unit(state)

        self.assertEqual(report.active_unit, "Active")
        self.assertEqual(active.action_gauge, 10000.0)
        self.assertEqual(waiting.action_gauge, 2000.0)
        self.assertEqual(waiting.stay_until_time, 0.0)
        self.assertEqual(waiting.move_pattern, 1)

    def test_positive_stay_time_remains_when_it_exceeds_time_tick(self):
        from tools.turn_progression import select_next_active_unit

        state = RuntimeState()
        active = self._add_unit(state, "Active", "Pilot", agility=100, player_controlled=True)
        waiting = self._add_unit(state, "Waiting", None)
        waiting.stay_until_time = 150.0
        waiting.move_pattern = 5
        state.stage.live_units = [active.name, waiting.name]

        select_next_active_unit(state)

        self.assertEqual(waiting.stay_until_time, 50.0)
        self.assertEqual(waiting.move_pattern, 5)

    def test_unpiloted_unit_has_zero_agility_and_sorts_after_finite_turns(self):
        from tools.turn_progression import select_next_active_unit

        state = RuntimeState()
        player = self._add_unit(state, "Player", "Pilot", agility=100, player_controlled=True)
        unpiloted = self._add_unit(state, "Unpiloted", None)
        state.stage.live_units = [unpiloted.name, player.name]

        report = select_next_active_unit(state)

        self.assertEqual(report.active_unit, "Player")
        self.assertEqual(report.ordered_units, ("Player", "Unpiloted"))
        self.assertEqual(unpiloted.action_gauge, 0.0)


class TurnFinishedWaitHandoffTests(unittest.TestCase):
    def test_wait_is_not_ready_until_native_signal_is_set(self):
        from tools.turn_progression import wait_for_turn_finished_signal

        state = RuntimeState()
        self.assertFalse(wait_for_turn_finished_signal(state))
        state.stage.turn_finished_condition_signaled = True
        self.assertTrue(wait_for_turn_finished_signal(state))

    def test_finish_turn_accounting_does_not_run_before_signal(self):
        from tools.turn_progression import apply_signaled_finish_turn_effects

        state = RuntimeState()
        unit = state.unit("Scout")
        unit.action_gauge = 15000.0
        state.stage.active_unit = unit.name
        state.stage.did_move = False
        state.stage.did_attack = True
        state.stage.did_repair = False

        self.assertIsNone(apply_signaled_finish_turn_effects(state))
        self.assertEqual(unit.action_gauge, 15000.0)

    def test_finish_turn_accounting_runs_after_signal(self):
        from tools.turn_progression import apply_signaled_finish_turn_effects

        state = RuntimeState()
        unit = state.unit("Scout")
        unit.action_gauge = 15000.0
        state.stage.active_unit = unit.name
        state.stage.did_move = False
        state.stage.did_attack = True
        state.stage.did_repair = False
        state.stage.turn_finished_condition_signaled = True

        report = apply_signaled_finish_turn_effects(state)

        self.assertIsNotNone(report)
        self.assertEqual(report.action_gauge_cost, 10000.0)
        self.assertEqual(unit.action_gauge, 5000.0)


class UnitBecameActiveTests(unittest.TestCase):
    def _active_unit(self, *, max_energy=101, current_energy=40, pilot_name=None):
        state = RuntimeState()
        unit = state.unit("Scout-1")
        unit.base_stats.max_energy = max_energy
        unit.current_energy = current_energy
        unit.pilot_name = pilot_name
        state.stage.active_unit = unit.name
        return state, unit

    def test_became_active_recovers_ceil_one_sixteenth_max_energy(self):
        from tools.turn_progression import apply_unit_became_active

        state, unit = self._active_unit(max_energy=101, current_energy=40)
        report = apply_unit_became_active(state, unit.name)

        self.assertEqual(report.max_energy, 101)
        self.assertEqual(report.energy_recovery, 7)
        self.assertEqual(report.current_energy_before, 40)
        self.assertEqual(report.current_energy_after, 47)
        self.assertEqual(unit.current_energy, 47)

    def test_became_active_clamps_energy_at_maximum(self):
        from tools.turn_progression import apply_unit_became_active

        state, unit = self._active_unit(max_energy=101, current_energy=99)
        report = apply_unit_became_active(state, unit.name)

        self.assertEqual(report.energy_recovery, 7)
        self.assertEqual(report.current_energy_after, 101)
        self.assertEqual(unit.current_energy, 101)

    def test_became_active_does_not_change_energy_when_already_at_maximum(self):
        from tools.turn_progression import apply_unit_became_active

        state, unit = self._active_unit(max_energy=96, current_energy=96)
        report = apply_unit_became_active(state, unit.name)

        self.assertEqual(report.energy_recovery, 6)
        self.assertEqual(unit.current_energy, 96)

    def test_became_active_fails_closed_when_current_energy_is_unknown(self):
        from tools.turn_progression import apply_unit_became_active

        state, unit = self._active_unit(current_energy=None)
        with self.assertRaisesRegex(ValueError, "currentEnergy is unknown"):
            apply_unit_became_active(state, unit.name)
        self.assertIsNone(unit.current_energy)


class PlayATurnPreparationTests(unittest.TestCase):
    def _state(self, *, player_controlled=True, is_resuming=False, auto_play_mode=False):
        state = RuntimeState()
        unit = state.unit("Scout-1")
        pilot = state.pilot("Luke")
        unit.pilot_name = pilot.name
        unit.base_stats.max_energy = 101
        unit.current_energy = 90
        pilot.player_controlled = player_controlled
        pilot.pp_levels = tuple(range(15))
        pilot.pp_flags = (1,) * 15
        state.stage.active_unit = unit.name
        state.stage.is_resuming = is_resuming
        state.stage.did_move = True
        state.stage.did_attack = True
        state.stage.did_repair = True
        state.stage.turn_finished_condition_signaled = True
        return state, unit, pilot, auto_play_mode

    def test_play_aturn_native_order_recovers_energy_clears_turn_pp_resets_flags_and_requests_player(self):
        from tools.turn_progression import prepare_active_unit_turn

        state, unit, pilot, auto_play = self._state(
            player_controlled=True, is_resuming=False, auto_play_mode=False
        )
        levels_before = pilot.pp_levels

        report = prepare_active_unit_turn(state, auto_play_mode=auto_play)

        self.assertEqual(report.active_unit, "Scout-1")
        self.assertEqual(report.turn_pp_flags_cleared, (5, 8, 13))
        self.assertEqual(report.dispatch_selector, "startPlayerTurn")
        self.assertTrue(report.player_controlled)
        self.assertEqual(unit.current_energy, 97)
        self.assertEqual(pilot.pp_flags[5], 0)
        self.assertEqual(pilot.pp_flags[8], 0)
        self.assertEqual(pilot.pp_flags[13], 0)
        self.assertEqual(pilot.pp_levels, levels_before)
        self.assertFalse(state.stage.did_move)
        self.assertFalse(state.stage.did_attack)
        self.assertFalse(state.stage.did_repair)
        self.assertFalse(state.stage.turn_finished_condition_signaled)

    def test_autoplay_routes_player_controlled_pilot_to_nonplayer_turn(self):
        from tools.turn_progression import prepare_active_unit_turn

        state, _unit, _pilot, _ = self._state(
            player_controlled=True, is_resuming=False, auto_play_mode=True
        )
        report = prepare_active_unit_turn(state, auto_play_mode=True)

        self.assertEqual(report.dispatch_selector, "runNonPlayerTurn")
        self.assertTrue(report.player_controlled)
        self.assertTrue(report.auto_play_mode)

    def test_enemy_pilot_routes_to_nonplayer_turn_without_autoplay_setting(self):
        from tools.turn_progression import prepare_active_unit_turn

        state, _unit, _pilot, _ = self._state(
            player_controlled=False, is_resuming=False
        )
        report = prepare_active_unit_turn(state)

        self.assertEqual(report.dispatch_selector, "runNonPlayerTurn")
        self.assertFalse(report.player_controlled)
        self.assertIsNone(report.auto_play_mode)

    def test_next_active_turn_consumes_completed_user_touch_phase(self):
        from tools.turn_progression import (
            mark_turn_results_shown,
            prepare_active_unit_turn,
            prepare_waiting_user_touch,
            signal_user_touch,
        )

        state, unit, _pilot, _ = self._state(
            player_controlled=False, is_resuming=False
        )
        state.stage.user_touch_wait_prepared = True
        state.stage.turn_results_shown = True
        state.stage.turn_presentation_completed = True
        state.stage.user_touch_condition_signaled = True
        state.stage.did_move = True
        state.stage.turn_finished_condition_signaled = True

        report = prepare_active_unit_turn(state)

        self.assertEqual(report.dispatch_selector, "runNonPlayerTurn")
        self.assertFalse(state.stage.did_move)
        self.assertFalse(state.stage.did_attack)
        self.assertFalse(state.stage.did_repair)
        self.assertFalse(state.stage.turn_finished_condition_signaled)
        self.assertFalse(state.stage.user_touch_condition_signaled)
        self.assertFalse(state.stage.user_touch_wait_prepared)
        self.assertFalse(state.stage.turn_results_shown)
        self.assertFalse(state.stage.turn_presentation_completed)

        # The next finishTurn starts a new condition/panel lifecycle.
        state.stage.turn_finished_condition_signaled = True
        prepare_waiting_user_touch(state)
        mark_turn_results_shown(state)
        signal_user_touch(state)
        self.assertTrue(state.stage.user_touch_condition_signaled)
        self.assertTrue(state.stage.turn_results_shown)

    def test_next_active_turn_cannot_overtake_pending_user_touch_presentation(self):
        from tools.turn_progression import prepare_active_unit_turn

        state, _unit, _pilot, _ = self._state(
            player_controlled=False, is_resuming=False
        )
        state.stage.user_touch_wait_prepared = True
        state.stage.turn_results_shown = True
        state.stage.turn_presentation_completed = False

        before = (
            state.units["Scout-1"].current_energy,
            state.stage.did_move,
            state.stage.turn_finished_condition_signaled,
        )
        with self.assertRaisesRegex(ValueError, "presentation must complete"):
            prepare_active_unit_turn(state)
        self.assertEqual(
            (
                state.units["Scout-1"].current_energy,
                state.stage.did_move,
                state.stage.turn_finished_condition_signaled,
            ),
            before,
        )

    def test_resuming_skips_pilot_turn_pp_cleanup_but_keeps_other_turn_start_steps(self):
        from tools.turn_progression import prepare_active_unit_turn

        state, unit, pilot, _ = self._state(
            player_controlled=False, is_resuming=True
        )
        flags_before = pilot.pp_flags

        report = prepare_active_unit_turn(state)

        self.assertEqual(report.turn_pp_flags_cleared, ())
        self.assertEqual(pilot.pp_flags, flags_before)
        self.assertEqual(unit.current_energy, 97)
        self.assertFalse(state.stage.did_move)
        self.assertFalse(state.stage.did_attack)
        self.assertFalse(state.stage.did_repair)
        self.assertFalse(state.stage.turn_finished_condition_signaled)

    def test_unpiloted_active_unit_uses_nonplayer_turn(self):
        from tools.turn_progression import prepare_active_unit_turn

        state, unit = RuntimeState(), None
        unit = state.unit("Drone")
        unit.base_stats.max_energy = 80
        unit.current_energy = 10
        state.stage.active_unit = unit.name
        state.stage.is_resuming = False

        report = prepare_active_unit_turn(state)

        self.assertIsNone(report.pilot_name)
        self.assertEqual(report.dispatch_selector, "runNonPlayerTurn")
        self.assertEqual(unit.current_energy, 15)

    def test_unknown_autoplay_mode_fails_before_mutating_turn_state(self):
        from tools.turn_progression import prepare_active_unit_turn

        state, unit, pilot, _ = self._state(
            player_controlled=True, is_resuming=False
        )
        before = (unit.current_energy, pilot.pp_flags, state.stage.did_move,
                  state.stage.did_attack, state.stage.did_repair,
                  state.stage.turn_finished_condition_signaled)

        with self.assertRaisesRegex(ValueError, "autoPlayMode"):
            prepare_active_unit_turn(state)

        after = (unit.current_energy, pilot.pp_flags, state.stage.did_move,
                 state.stage.did_attack, state.stage.did_repair,
                 state.stage.turn_finished_condition_signaled)
        self.assertEqual(after, before)

    def test_unknown_is_resuming_fails_before_mutating_turn_state(self):
        from tools.turn_progression import prepare_active_unit_turn

        state, unit, pilot, auto_play = self._state(
            player_controlled=True, is_resuming=False
        )
        state.stage.is_resuming = None
        before = (unit.current_energy, pilot.pp_flags, state.stage.did_move)

        with self.assertRaisesRegex(ValueError, "isResuming"):
            prepare_active_unit_turn(state, auto_play_mode=auto_play)

        self.assertEqual((unit.current_energy, pilot.pp_flags, state.stage.did_move), before)


class FinishTurnCombatBranchSelectionTests(unittest.TestCase):
    def make_state(self, weapon_index=0):
        state = RuntimeState()
        unit = state.unit("Tianerx")
        unit.unit_info_name = "Tianerx Optimus"
        unit.weapon_info_set = "tianerx_optimus"
        unit.num_weapons = 6
        unit.ammo = (-1,) * 6
        state.stage.active_unit = unit.name
        state.stage.active_weapon = weapon_index
        state.stage.did_attack = True
        return state, unit

    def test_no_attack_skips_battle_finalization_branch(self):
        from tools.turn_progression import select_finish_turn_combat_branch

        state = RuntimeState()
        state.stage.did_attack = False
        report = select_finish_turn_combat_branch(state)

        self.assertIsNone(report.dispatch_selector)
        self.assertTrue(report.supported_here)
        self.assertFalse(report.did_attack)

    def test_ordinary_weapon_selects_battle_finish(self):
        from tools.turn_progression import select_finish_turn_combat_branch

        state, unit = self.make_state(weapon_index=0)
        report = select_finish_turn_combat_branch(state)

        self.assertEqual(report.dispatch_selector, "finishBattle")
        self.assertTrue(report.supported_here)
        self.assertEqual(report.weapon_classification.weapon_name, "Thunder Pulse")
        self.assertFalse(report.weapon_classification.is_area_weapon)

    def test_arch_thunder_selects_reconstructed_area_finish_branch(self):
        from tools.turn_progression import select_finish_turn_combat_branch

        state, unit = self.make_state(weapon_index=5)
        report = select_finish_turn_combat_branch(state)

        self.assertEqual(report.dispatch_selector, "finishAreaAttack")
        self.assertTrue(report.supported_here)
        self.assertIsNone(report.unsupported_reason)
        self.assertTrue(report.weapon_classification.is_area_weapon)

    def test_attacking_unit_without_verified_weapon_table_fails_closed(self):
        from tools.turn_progression import select_finish_turn_combat_branch

        state, unit = self.make_state(weapon_index=0)
        unit.weapon_info_set = None
        with self.assertRaisesRegex(ValueError, "no reconstructed weapon table"):
            select_finish_turn_combat_branch(state)

    def test_did_attack_unknown_does_not_choose_a_branch(self):
        from tools.turn_progression import select_finish_turn_combat_branch

        state, _unit = self.make_state()
        state.stage.did_attack = None
        with self.assertRaisesRegex(ValueError, "didAttack"):
            select_finish_turn_combat_branch(state)



if __name__ == "__main__":
    unittest.main()
