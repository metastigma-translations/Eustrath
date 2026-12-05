from __future__ import annotations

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
