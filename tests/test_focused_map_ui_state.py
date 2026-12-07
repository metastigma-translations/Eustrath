from __future__ import annotations

import unittest

from tools.focused_map_ui_state import (
    FOCUSED_CONTROLLER_CLASS,
    FOCUSED_DEFAULT_STATE_CLASS,
    execute_focused_default_tapped_cell,
)
from tools.headless_runtime import HeadlessScenarioRuntime
from tools.player_turn_handoff import execute_start_player_turn_handoff
from tools.runtime_state import Position


class FocusedMapUiStateTests(unittest.TestCase):
    def _runtime_with_input_handoff(self):
        runtime = HeadlessScenarioRuntime()
        unit = runtime.state.unit("Hero")
        pilot = runtime.state.pilot("Luke")
        pilot.player_controlled = True
        pilot.faction = 0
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
        dispatch = runtime.prepare_active_unit_turn(auto_play_mode=False)
        execute_start_player_turn_handoff(runtime.state, dispatch)
        return runtime, unit

    def _execute(self, runtime):
        return execute_focused_default_tapped_cell(
            runtime.state,
            controller_class=FOCUSED_CONTROLLER_CLASS,
            current_state_class=FOCUSED_DEFAULT_STATE_CLASS,
        )

    def test_focused_default_tap_dispatches_native_selector_order(self):
        runtime, _unit = self._runtime_with_input_handoff()

        report = self._execute(runtime)

        self.assertEqual(report.active_unit, "Hero")
        self.assertEqual(report.pilot_name, "Luke")
        self.assertEqual(report.controller_class, FOCUSED_CONTROLLER_CLASS)
        self.assertEqual(report.state_class, FOCUSED_DEFAULT_STATE_CLASS)
        self.assertEqual(report.focus_cell_source, "FieldMapScreen.focusCell")
        self.assertFalse(report.focus_cell_resolved)
        self.assertFalse(report.player_action_executed)
        self.assertEqual(report.requested_selectors, (
            "-[FocusedMapUiController tappedCell:]",
            "-[FocusedMapUiStateDefault tappedCell:withController:]",
            "-[FocusedMapUiController showDefaultMenu]",
            "-[FocusedMapUiController updateBasicInfoPanels]",
        ))
        steps = [event for event in runtime.state.scene_events
                 if event.get("type") == "native_focused_default_tap_step_requested"]
        self.assertEqual([event["method"] for event in steps], list(report.requested_selectors))
        self.assertEqual([event["ordinal"] for event in steps], [1, 2, 3, 4])

    def test_open_controller_or_other_state_is_never_guessed_as_focused_default(self):
        runtime, _unit = self._runtime_with_input_handoff()
        before = len(runtime.state.scene_events)
        with self.assertRaisesRegex(ValueError, "resolved FocusedMapUiController"):
            execute_focused_default_tapped_cell(
                runtime.state,
                controller_class="OpenMapUiController",
                current_state_class=FOCUSED_DEFAULT_STATE_CLASS,
            )
        with self.assertRaisesRegex(ValueError, "resolved FocusedMapUiStateDefault"):
            execute_focused_default_tapped_cell(
                runtime.state,
                controller_class=FOCUSED_CONTROLLER_CLASS,
                current_state_class="FocusedMapUiStateUnitMenu",
            )
        self.assertEqual(len(runtime.state.scene_events), before)

    def test_requires_the_start_player_turn_input_edge(self):
        runtime = HeadlessScenarioRuntime()
        with self.assertRaisesRegex(ValueError, "no preceding player-turn input handoff"):
            self._execute(runtime)

    def test_tampered_dispatch_reference_fails_closed(self):
        runtime, _unit = self._runtime_with_input_handoff()
        event = next(event for event in reversed(runtime.state.scene_events)
                     if event.get("type") == "native_player_turn_input_handoff_requested")
        event["dispatch_event_index"] = 1
        before = len(runtime.state.scene_events)
        with self.assertRaisesRegex(ValueError, "no longer matches its startPlayerTurn dispatch"):
            self._execute(runtime)
        self.assertEqual(len(runtime.state.scene_events), before)

    def test_duplicate_state_callback_is_rejected(self):
        runtime, _unit = self._runtime_with_input_handoff()
        self._execute(runtime)
        before = len(runtime.state.scene_events)
        with self.assertRaisesRegex(ValueError, "already traced"):
            self._execute(runtime)
        self.assertEqual(len(runtime.state.scene_events), before)

    def test_default_state_requests_menu_and_info_refresh_without_mutating_gameplay(self):
        runtime, unit = self._runtime_with_input_handoff()
        stage = runtime.state.stage
        before = (unit.cell_position, stage.did_move, stage.did_attack, stage.did_repair,
                  stage.turn_finished_condition_signaled, tuple(stage.live_units))

        report = self._execute(runtime)

        after = (unit.cell_position, stage.did_move, stage.did_attack, stage.did_repair,
                 stage.turn_finished_condition_signaled, tuple(stage.live_units))
        self.assertEqual(after, before)
        self.assertEqual(report.requested_selectors[-2:], (
            "-[FocusedMapUiController showDefaultMenu]",
            "-[FocusedMapUiController updateBasicInfoPanels]",
        ))

    def test_tap_handler_does_not_invent_focus_point_or_player_command(self):
        runtime, _unit = self._runtime_with_input_handoff()

        report = self._execute(runtime)

        boundary = next(event for event in reversed(runtime.state.scene_events)
                        if event.get("type") == "native_player_turn_input_handoff_requested")
        self.assertIsNone(boundary["focus_cell"])
        self.assertFalse(boundary["input_action_executed"])
        self.assertFalse(report.focus_cell_resolved)
        self.assertFalse(report.player_action_executed)


if __name__ == "__main__":
    unittest.main()
