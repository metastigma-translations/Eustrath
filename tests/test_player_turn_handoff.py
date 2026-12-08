from __future__ import annotations

import unittest

from tools.headless_runtime import HeadlessScenarioRuntime
from tools.player_turn_handoff import (
    execute_start_player_turn_handoff,
    prepare_start_player_turn_handoff,
)
from tools.runtime_state import Position
from tools.turn_progression import prepare_active_unit_turn


class PlayerTurnHandoffTests(unittest.TestCase):
    def _runtime(self, faction: int = 0):
        runtime = HeadlessScenarioRuntime()
        unit = runtime.state.unit("Hero")
        pilot = runtime.state.pilot("Luke")
        pilot.player_controlled = True
        pilot.faction = faction
        pilot.pp_levels = (0,) * 15
        pilot.pp_flags = (0,) * 15
        unit.pilot_name = pilot.name
        unit.base_stats.max_energy = 96
        unit.current_energy = 96
        unit.cell_position = Position(11, 22)
        runtime.state.unit("Scout-1")
        runtime.state.stage.active_unit = unit.name
        runtime.state.stage.live_units = [unit.name, "Scout-1"]
        runtime.state.stage.is_resuming = False
        return runtime, unit, pilot

    def test_player_dispatch_builds_native_start_player_turn_selector_order(self):
        runtime, unit, pilot = self._runtime(faction=0)
        dispatch = runtime.prepare_active_unit_turn(auto_play_mode=False)

        report = prepare_start_player_turn_handoff(runtime.state, dispatch)

        self.assertEqual(report.active_unit, "Hero")
        self.assertEqual(report.pilot_name, "Luke")
        self.assertTrue(report.is_ally)
        self.assertEqual(report.focus_pointer_style, 1)
        self.assertEqual(report.active_unit_list, ("Hero", "Scout-1"))
        self.assertTrue(report.input_callback_requested)
        self.assertFalse(report.input_action_executed)
        self.assertEqual(report.steps[0].method, "+[DarkTouch darkTouch]")
        self.assertEqual(report.steps[1].method, "-[DarkTouch takeSnapshot]")
        self.assertEqual(report.steps[-1].method, "-[MapUiController tappedCell:]")
        self.assertEqual(
            [step.method for step in report.steps].count("-[FieldMapScreen focusActiveUnit]"),
            2,
        )
        self.assertEqual(
            [step.argument_value for step in report.steps
             if step.method == "-[FieldMapScreen setFocusPointerStyle:]"],
            [1, 1],
        )
        self.assertEqual(
            next(step for step in report.steps
                 if step.method == "-[ActiveUnitList setActiveUnitList:]").argument_source,
            "GameStage.liveUnits",
        )
        self.assertEqual(unit.cell_position, Position(11, 22))
        self.assertEqual(pilot.faction, 0)
        self.assertFalse(runtime.state.stage.did_move)
        self.assertFalse(runtime.state.stage.did_attack)
        self.assertFalse(runtime.state.stage.did_repair)

    def test_non_ally_uses_native_alternate_focus_pointer_style(self):
        runtime, _unit, _pilot = self._runtime(faction=1)
        dispatch = runtime.prepare_active_unit_turn(auto_play_mode=False)

        report = prepare_start_player_turn_handoff(runtime.state, dispatch)

        self.assertFalse(report.is_ally)
        self.assertEqual(report.focus_pointer_style, 2)
        self.assertEqual(
            [step.argument_value for step in report.steps
             if step.method == "-[FieldMapScreen setFocusPointerStyle:]"],
            [2, 2],
        )

    def test_autoplay_dispatch_is_not_a_player_callback(self):
        runtime, _unit, _pilot = self._runtime()
        dispatch = runtime.prepare_active_unit_turn(auto_play_mode=True)
        before = len(runtime.state.scene_events)

        with self.assertRaisesRegex(ValueError, "did not select startPlayerTurn"):
            execute_start_player_turn_handoff(runtime.state, dispatch)
        self.assertEqual(len(runtime.state.scene_events), before)

    def test_stale_dispatch_or_active_unit_absent_from_live_list_fails_closed(self):
        runtime, _unit, _pilot = self._runtime()
        dispatch = runtime.prepare_active_unit_turn(auto_play_mode=False)
        runtime.state.stage.active_unit = "Scout-1"

        with self.assertRaisesRegex(ValueError, "no longer matches GameStage.activeUnit"):
            prepare_start_player_turn_handoff(runtime.state, dispatch)

        runtime.state.stage.active_unit = "Hero"
        runtime.state.stage.live_units = ["Scout-1"]
        with self.assertRaisesRegex(ValueError, "not present in GameStage.liveUnits"):
            prepare_start_player_turn_handoff(runtime.state, dispatch)

    def test_trace_records_the_input_boundary_without_fabricating_player_action(self):
        runtime, unit, _pilot = self._runtime()
        dispatch = runtime.prepare_active_unit_turn(auto_play_mode=False)

        report = execute_start_player_turn_handoff(runtime.state, dispatch)

        steps = [event for event in runtime.state.scene_events
                 if event.get("type") == "native_player_turn_callback_step_requested"]
        self.assertEqual([event["method"] for event in steps],
                         [step.method for step in report.steps])
        self.assertEqual(steps[0]["method"], "+[DarkTouch darkTouch]")
        self.assertEqual(steps[1]["method"], "-[DarkTouch takeSnapshot]")
        self.assertEqual(steps[-1]["method"], "-[MapUiController tappedCell:]")
        active_list_event = next(event for event in steps
                                 if event["method"] == "-[ActiveUnitList setActiveUnitList:]")
        self.assertEqual(active_list_event["unit_names"], ["Hero", "Scout-1"])
        boundary = runtime.state.scene_events[-1]
        self.assertEqual(boundary["type"], "native_player_turn_input_handoff_requested")
        self.assertEqual(boundary["focus_cell_source"], "FieldMapScreen.focusCell")
        self.assertEqual(boundary["focus_cell"], {"x": 11, "y": 22})
        self.assertFalse(boundary["input_action_executed"])
        self.assertEqual(unit.cell_position, Position(11, 22))
        self.assertFalse(runtime.state.stage.did_move)
        self.assertFalse(runtime.state.stage.did_attack)
        self.assertFalse(runtime.state.stage.did_repair)

    def test_trace_requires_latest_dispatch_and_rejects_duplicate_execution(self):
        runtime, _unit, _pilot = self._runtime()
        dispatch = runtime.prepare_active_unit_turn(auto_play_mode=False)
        execute_start_player_turn_handoff(runtime.state, dispatch)
        before = len(runtime.state.scene_events)

        with self.assertRaisesRegex(ValueError, "already traced"):
            execute_start_player_turn_handoff(runtime.state, dispatch)
        self.assertEqual(len(runtime.state.scene_events), before)

    def test_missing_unit_state_or_unprepared_turn_state_fails_closed(self):
        runtime, _unit, _pilot = self._runtime()
        dispatch = runtime.prepare_active_unit_turn(auto_play_mode=False)
        runtime.state.stage.live_units.append("Unknown")
        with self.assertRaisesRegex(ValueError, "references unloaded Units"):
            prepare_start_player_turn_handoff(runtime.state, dispatch)

        runtime.state.stage.live_units.remove("Unknown")
        runtime.state.stage.did_move = True
        with self.assertRaisesRegex(ValueError, "action flags to remain reset"):
            prepare_start_player_turn_handoff(runtime.state, dispatch)

    def test_faction_and_pilot_state_must_be_resolved_before_ui_trace(self):
        runtime, _unit, pilot = self._runtime()
        dispatch = runtime.prepare_active_unit_turn(auto_play_mode=False)
        pilot.faction = None

        with self.assertRaisesRegex(ValueError, "faction is unresolved"):
            prepare_start_player_turn_handoff(runtime.state, dispatch)


if __name__ == "__main__":
    unittest.main()
