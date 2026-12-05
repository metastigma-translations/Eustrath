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
        self.assertEqual(report.action_gauge_cost, 10000.0)
        self.assertEqual(unit.action_gauge, 5000.0)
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
        self.assertEqual(unit.action_gauge, 2000.0)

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
        self.assertEqual(report.action_gauge_cost, 10000.0)
        self.assertEqual(unit.action_gauge, 15000.0)

    def test_no_action_uses_native_ten_point_gauge_decrement(self):
        state = RuntimeState()
        unit = state.unit("Scout-1")
        unit.action_gauge = 42.5
        state.stage.active_unit = unit.name
        state.stage.did_move = False
        state.stage.did_attack = False
        state.stage.did_repair = False

        report = apply_finish_turn_unit_effects(state)

        self.assertEqual(report.action_gauge_cost, 10.0)
        self.assertEqual(unit.action_gauge, 32.5)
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


if __name__ == "__main__":
    unittest.main()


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
