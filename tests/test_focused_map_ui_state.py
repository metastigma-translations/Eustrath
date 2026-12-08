from __future__ import annotations

import unittest

from tools.focused_map_ui_state import (
    FOCUSED_CONTROLLER_CLASS,
    FOCUSED_DEFAULT_STATE_CLASS,
    FOCUSED_UNIT_INFO_STATE_CLASS,
    FOCUSED_UNIT_MENU_STATE_CLASS,
    SOUND_ID_UNIT_MENU_OPEN,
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
        scout = runtime.state.unit("Scout-1")
        scout.cell_position = Position(5, 6)
        runtime.state.stage.active_unit = unit.name
        runtime.state.stage.live_units = [unit.name, "Scout-1"]
        runtime.state.stage.map_units = [unit.name, "Scout-1"]
        runtime.state.stage.is_resuming = False
        dispatch = runtime.prepare_active_unit_turn(auto_play_mode=False)
        execute_start_player_turn_handoff(runtime.state, dispatch)
        return runtime, unit, scout

    def _execute(self, runtime):
        return execute_focused_default_tapped_cell(
            runtime.state,
            controller_class=FOCUSED_CONTROLLER_CLASS,
            current_state_class=FOCUSED_DEFAULT_STATE_CLASS,
        )

    def test_default_tap_selects_active_unit_and_enters_unit_menu(self):
        runtime, _unit, _scout = self._runtime_with_input_handoff()
        report = self._execute(runtime)

        self.assertEqual(report.active_unit, "Hero")
        self.assertEqual(report.pilot_name, "Luke")
        self.assertEqual(report.focus_cell, Position(11, 22))
        self.assertTrue(report.focus_cell_resolved)
        self.assertEqual(report.focused_unit, "Hero")
        self.assertEqual(report.selected_unit, "Hero")
        self.assertEqual(report.next_state, FOCUSED_UNIT_MENU_STATE_CLASS)
        self.assertEqual(report.sound_id, SOUND_ID_UNIT_MENU_OPEN)
        self.assertFalse(report.player_action_executed)
        self.assertEqual(report.requested_selectors[:7], (
            "-[FocusedMapUiController tappedCell:]",
            "-[FocusedMapUiStateDefault tappedCell:withController:]",
            "-[FocusedMapUiController showDefaultMenu]",
            "-[MapUiController selectFocusedUnit]",
            "-[MapUiController focusedUnit]",
            "-[FieldMapScreen focusedUnit]",
            "-[Map unitAtCell:]",
        ))
        self.assertEqual(report.requested_selectors[-1],
                         "-[FocusedMapUiController updateBasicInfoPanels]")

        expected = (
            "+[SoundManager soundManager]",
            "-[SoundManager playSound:]",
            "+[FocusedMapUiState stateUnitMenu]",
            "-[FocusedMapUiController changeToUiState:]",
            "-[FocusedMapUiStateUnitMenu beginWithController:]",
            "-[FocusedMapUiState beginWithController:]",
            "-[FocusedMapUiController centralizeFocusCell]",
            "-[FocusedMapUiController showActionAreaOfSelectedUnit]",
            "-[FocusedMapUiController showBasicUnitMenu]",
            "-[FocusedMapUiController updateUnitMenu]",
        )
        start = report.requested_selectors.index("+[SoundManager soundManager]")
        self.assertEqual(report.requested_selectors[start:start + len(expected)], expected)

        sound_event = next(
            event for event in runtime.state.scene_events
            if event.get("method") == "-[SoundManager playSound:]"
            and event.get("type") == "native_focused_default_tap_step_requested"
        )
        self.assertEqual(sound_event["sound_id"], 0x21)
        change_event = next(
            event for event in runtime.state.scene_events
            if event.get("method") == "-[FocusedMapUiController changeToUiState:]"
        )
        self.assertEqual(change_event["next_state"], FOCUSED_UNIT_MENU_STATE_CLASS)

    def test_map_unit_order_selects_first_occupant_and_enters_unit_info(self):
        runtime, hero, scout = self._runtime_with_input_handoff()
        scout.cell_position = hero.cell_position
        runtime.state.stage.map_units = [scout.name, hero.name]

        report = self._execute(runtime)

        self.assertEqual(report.focused_unit, "Scout-1")
        self.assertEqual(report.selected_unit, "Scout-1")
        self.assertEqual(report.next_state, FOCUSED_UNIT_INFO_STATE_CLASS)
        self.assertIsNone(report.sound_id)
        branch = (
            "+[FocusedMapUiState stateUnitInfo]",
            "-[FocusedMapUiController changeToUiState:]",
            "-[FocusedMapUiStateUnitInfo beginWithController:]",
            "-[FocusedMapUiState beginWithController:]",
            "-[FocusedMapUiController centralizeFocusCell]",
            "-[FocusedMapUiController showActionAreaOfSelectedUnit]",
            "-[FocusedMapUiController disableFieldMenu]",
            "-[FocusedMapUiController showCancelButton]",
        )
        start = report.requested_selectors.index("+[FocusedMapUiState stateUnitInfo]")
        self.assertEqual(report.requested_selectors[start:start + len(branch)], branch)
        self.assertNotIn("-[SoundManager playSound:]", report.requested_selectors)
        self.assertNotIn("-[FocusedMapUiController showBasicUnitMenu]", report.requested_selectors)

    def test_map_unit_lookup_preserves_first_match_order(self):
        runtime, hero, scout = self._runtime_with_input_handoff()
        scout.cell_position = hero.cell_position
        runtime.state.stage.map_units = [hero.name, scout.name]
        report = self._execute(runtime)
        self.assertEqual(report.focused_unit, "Hero")
        self.assertEqual(report.next_state, FOCUSED_UNIT_MENU_STATE_CLASS)

    def test_open_controller_or_other_state_is_never_guessed_as_focused_default(self):
        runtime, _unit, _scout = self._runtime_with_input_handoff()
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
                current_state_class=FOCUSED_UNIT_MENU_STATE_CLASS,
            )
        self.assertEqual(len(runtime.state.scene_events), before)

    def test_requires_the_start_player_turn_input_edge(self):
        runtime = HeadlessScenarioRuntime()
        with self.assertRaisesRegex(ValueError, "no preceding player-turn input handoff"):
            self._execute(runtime)

    def test_tampered_dispatch_reference_fails_closed(self):
        runtime, _unit, _scout = self._runtime_with_input_handoff()
        event = next(event for event in reversed(runtime.state.scene_events)
                     if event.get("type") == "native_player_turn_input_handoff_requested")
        event["dispatch_event_index"] = 1
        before = len(runtime.state.scene_events)
        with self.assertRaisesRegex(ValueError, "no longer matches its startPlayerTurn dispatch"):
            self._execute(runtime)
        self.assertEqual(len(runtime.state.scene_events), before)

    def test_duplicate_state_callback_is_rejected(self):
        runtime, _unit, _scout = self._runtime_with_input_handoff()
        self._execute(runtime)
        before = len(runtime.state.scene_events)
        with self.assertRaisesRegex(ValueError, "already traced"):
            self._execute(runtime)
        self.assertEqual(len(runtime.state.scene_events), before)

    def test_default_state_does_not_mutate_gameplay_actions_or_unit_positions(self):
        runtime, unit, scout = self._runtime_with_input_handoff()
        stage = runtime.state.stage
        before = (
            unit.cell_position, scout.cell_position, stage.did_move, stage.did_attack,
            stage.did_repair, stage.turn_finished_condition_signaled,
            tuple(stage.live_units), tuple(stage.map_units),
        )
        self._execute(runtime)
        after = (
            unit.cell_position, scout.cell_position, stage.did_move, stage.did_attack,
            stage.did_repair, stage.turn_finished_condition_signaled,
            tuple(stage.live_units), tuple(stage.map_units),
        )
        self.assertEqual(after, before)

    def test_unresolved_map_unit_fails_closed_before_recording_menu_steps(self):
        runtime, _unit, _scout = self._runtime_with_input_handoff()
        runtime.state.stage.map_units.append("Unknown")
        before = len(runtime.state.scene_events)
        with self.assertRaisesRegex(ValueError, "references unloaded Unit"):
            self._execute(runtime)
        self.assertEqual(len(runtime.state.scene_events), before)

    def test_map_unit_without_position_fails_closed(self):
        runtime, _unit, scout = self._runtime_with_input_handoff()
        scout.cell_position = None
        before = len(runtime.state.scene_events)
        with self.assertRaisesRegex(ValueError, "unresolved cellPosition"):
            self._execute(runtime)
        self.assertEqual(len(runtime.state.scene_events), before)


if __name__ == "__main__":
    unittest.main()
