from __future__ import annotations

import hashlib
import json
import os
import unittest
from pathlib import Path

from tools.deterministic_replay import (
    DeterministicReplayRecorder,
    runtime_state_sha256,
)
from tools.eustrath_des import decrypt_scenario_bytes
from tools.headless_runtime import HeadlessScenarioRuntime
from tools.player_action_callbacks import (
    execute_focused_command_finish_turn,
    execute_focused_command_move,
)
from tools.player_turn_handoff import execute_start_player_turn_handoff
from tools.runtime_state import Position
from tools.scenario_parser import parse_scenario
from tools.validate_maps import parse_field_type_grid


def run_original_stage01_first_player_move_replay(archive_root: Path):
    """Replay the original Stage01 first player move, from original inputs.

    This is an opt-in test because the encrypted commercial scenario and its
    map are not committed to the public repository. The command target is an
    explicit player input; reachability and the movement route are computed
    from the original Stage01.fd map and the native Unit/Pilot state produced
    by decrypting and executing the original Stage01.isn opening section.
    """
    scenario_path = archive_root / "Stage01.isn"
    map_path = archive_root / "Stage01.fd"
    if not scenario_path.is_file() or not map_path.is_file():
        raise ValueError(
            "archive_root must contain the original Stage01.isn and Stage01.fd"
        )

    scenario_bytes = scenario_path.read_bytes()
    map_bytes = map_path.read_bytes()
    scenario_sha256 = hashlib.sha256(scenario_bytes).hexdigest()
    map_sha256 = hashlib.sha256(map_bytes).hexdigest()
    scenario_text = decrypt_scenario_bytes(scenario_bytes).decode("utf-8", "strict")
    document = parse_scenario(scenario_text, "Stage01.isn")
    field_grid = parse_field_type_grid(
        map_bytes.decode("utf-8", "strict"),
        "Stage01.fd",
    )
    if (field_grid.width, field_grid.height) != (30, 30):
        raise AssertionError("original Stage01.fd is expected to be 30x30")

    runtime = HeadlessScenarioRuntime(map_directory=archive_root)
    state = runtime.state
    recorder = DeterministicReplayRecorder(
        state,
        metadata={
            "scenario": "original encrypted Stage01 first player move",
            "original_stage01_isn_sha256": scenario_sha256,
            "original_stage01_fd_sha256": map_sha256,
            "map_dimensions": [field_grid.width, field_grid.height],
            "new_game_precondition": "GameStage.isResuming = NO",
            "player_input": {
                "actor": "Huben Draknir",
                "requested_cell": [11, 16],
            },
            "ui_policy": "native selector requests recorded; no UI rendering, audio playback or blocking waits",
        },
    )

    def load_original_opening():
        report = runtime.execute_section(document, "1")
        if report.stopped_at is not None or report.diagnostics:
            raise AssertionError((report.stopped_at, report.diagnostics))
        return {
            "executed_commands": len(report.executed),
            "live_unit_order": list(state.stage.live_units),
            "map_unit_order": list(state.stage.map_units),
            "event_registrations": len(state.stage.event_set),
            "stage_title": state.stage.stage_title,
            "map_data_filename": state.stage.map_data_filename,
        }

    recorder.record_step(
        "original-stage01-load-section-1",
        {"source": "Stage01.isn", "section": "1", "sha256": scenario_sha256},
        load_original_opening,
    )

    def initialize_new_game_state():
        state.stage.is_resuming = False
        state.stage.is_game_over = False
        state.stage.stop_command = 0
        return {
            "is_resuming": state.stage.is_resuming,
            "is_game_over": state.stage.is_game_over,
            "stop_command": state.stage.stop_command,
        }

    recorder.record_step("original-stage01-new-game-state", {}, initialize_new_game_state)

    selection = recorder.record_step(
        "original-stage01-find-first-active-unit",
        {"live_unit_order": list(state.stage.live_units)},
        runtime.find_next_active_unit,
    )
    if selection.active_unit != "Huben Draknir":
        raise AssertionError(
            f"original Stage01 first active Unit was {selection.active_unit!r}, expected Huben Draknir"
        )

    turn_start = recorder.record_step(
        "original-stage01-play-a-turn",
        {"auto_play_mode": False},
        lambda: runtime.prepare_active_unit_turn(auto_play_mode=False),
    )
    if turn_start.dispatch_selector != "startPlayerTurn":
        raise AssertionError(
            f"Huben Draknir did not dispatch startPlayerTurn: {turn_start.dispatch_selector}"
        )

    handoff = recorder.record_step(
        "original-stage01-start-player-turn-handoff",
        {"active_unit": selection.active_unit, "pilot": turn_start.pilot_name},
        lambda: execute_start_player_turn_handoff(state, turn_start),
    )

    requested_cell = Position(11, 16)
    mobility = runtime.calculate_unit_mobility_map(
        "Huben Draknir",
        field_grid.field_types,
        field_grid.width,
        field_grid.height,
    )
    remaining_mobility = mobility.remaining_at(requested_cell)
    if remaining_mobility <= 0:
        raise AssertionError(
            f"player input cell {requested_cell} is not reachable on original Stage01.fd"
        )

    move = recorder.record_step(
        "original-stage01-player-command-move",
        {
            "active_unit": "Huben Draknir",
            "origin": [11, 22],
            "requested_cell": [requested_cell.x, requested_cell.y],
            "remaining_mobility_at_target": remaining_mobility,
            "map_sha256": map_sha256,
        },
        lambda: execute_focused_command_move(
            runtime,
            field_grid.field_types,
            field_grid.width,
            field_grid.height,
            requested_cell,
        ),
    )

    def finish_command():
        report = execute_focused_command_finish_turn(state)
        return {
            "turn_finished_condition_signaled": report.turn_finished_condition_signaled,
            "command_selectors": report.requested_selectors,
        }

    recorder.record_step("original-stage01-player-command-finish-turn", {}, finish_command)

    def finish_before_touch():
        report = runtime.finish_turn_before_user_touch(document)
        if report is None or not report.completed:
            raise AssertionError(
                None if report is None else report.unsupported_reason
            )
        return {
            "completed": report.completed,
            "awaiting_user_touch": report.awaiting_user_touch,
            "action_gauge_cost": report.unit_effects.action_gauge_cost,
            "action_gauge_after": report.unit_effects.action_gauge_after,
            "turn_results_shown": state.stage.turn_results_shown,
        }

    recorder.record_step("original-stage01-finish-turn-before-touch", {}, finish_before_touch)
    recorder.record_step(
        "original-stage01-signal-user-touch",
        {},
        lambda: (runtime.signal_user_touch(), {"ready": runtime.wait_for_user_touch()})[1],
    )

    def finish_presentation():
        report = runtime.finish_turn_presentation(document)
        if report is None:
            raise AssertionError("finishTurn presentation did not complete")
        return {
            "event_flush_completed": report.event_flush.completed,
            "battle_screen_cleared": report.battle_screen_cleared,
            "battle_music_stop_requested": report.battle_music_stop_requested,
            "presentation_completed": state.stage.turn_presentation_completed,
        }

    recorder.record_step(
        "original-stage01-finish-turn-presentation",
        {},
        finish_presentation,
    )

    unit = state.units["Huben Draknir"]
    if unit.cell_position != requested_cell:
        raise AssertionError(f"Huben Draknir ended at {unit.cell_position}, expected {requested_cell}")
    if not move.reachable or not move.did_move:
        raise AssertionError("original Stage01 player move was not applied")
    if move.movement_path != tuple(
        Position(11, y) for y in (21, 20, 19, 18, 17, 16)
    ):
        raise AssertionError(f"unexpected original-map backpointer route: {move.movement_path}")
    if not handoff.input_callback_requested or handoff.input_action_executed:
        raise AssertionError("startPlayerTurn handoff crossed its native UI-input boundary")
    if not state.stage.turn_presentation_completed:
        raise AssertionError("original Stage01 player turn presentation did not complete")

    return recorder.to_jsonl(), state


class OriginalStage01PlayerReplayTests(unittest.TestCase):
    def test_original_stage01_first_player_move_replays_byte_identically(self):
        archive_value = os.environ.get("EUSTRATH_ORIGINAL_ARCHIVE_ROOT")
        if not archive_value:
            self.skipTest(
                "set EUSTRATH_ORIGINAL_ARCHIVE_ROOT to a directory containing original Stage01.isn and Stage01.fd"
            )

        archive_root = Path(archive_value)
        first_log, first_state = run_original_stage01_first_player_move_replay(archive_root)
        second_log, second_state = run_original_stage01_first_player_move_replay(archive_root)

        self.assertEqual(first_log, second_log)
        self.assertEqual(runtime_state_sha256(first_state), runtime_state_sha256(second_state))
        self.assertEqual(first_state.units["Huben Draknir"].cell_position, Position(11, 16))
        self.assertEqual(first_state.units["Huben Draknir"].action_gauge, 2000.0)
        self.assertTrue(first_state.stage.did_move)
        self.assertFalse(first_state.stage.did_attack)
        self.assertTrue(first_state.stage.turn_finished_condition_signaled)
        self.assertTrue(first_state.stage.turn_presentation_completed)
        self.assertEqual(first_state.stage.next_scenario_name, None)

        records = [json.loads(line) for line in first_log.splitlines()]
        self.assertEqual(records[0]["step_count"], 10)
        self.assertEqual(
            [record["label"] for record in records[1:]],
            [
                "original-stage01-load-section-1",
                "original-stage01-new-game-state",
                "original-stage01-find-first-active-unit",
                "original-stage01-play-a-turn",
                "original-stage01-start-player-turn-handoff",
                "original-stage01-player-command-move",
                "original-stage01-player-command-finish-turn",
                "original-stage01-finish-turn-before-touch",
                "original-stage01-signal-user-touch",
                "original-stage01-finish-turn-presentation",
            ],
        )
        self.assertTrue(all(record["error"] is None for record in records[1:]))
        self.assertTrue(
            all(
                record["events"]
                for record in records[1:]
                if record["label"] != "original-stage01-new-game-state"
            )
        )


if __name__ == "__main__":
    unittest.main()
