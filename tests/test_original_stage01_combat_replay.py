from __future__ import annotations

import hashlib
import json
import os
import unittest
from pathlib import Path

from tools.deterministic_replay import DeterministicReplayRecorder
from tools.eustrath_des import decrypt_scenario_bytes
from tools.headless_runtime import HeadlessScenarioRuntime
from tools.player_action_callbacks import (
    execute_battle_setup_command_engage,
    execute_battle_setup_engage_battle,
    execute_focused_command_attack,
    execute_focused_command_finish_turn,
    execute_focused_command_move,
    execute_player_maybe_do_battle,
    prepare_focused_player_battle_setup,
)
from tools.player_turn_handoff import execute_start_player_turn_handoff
from tools.runtime_state import Position
from tools.scenario_parser import parse_scenario
from tools.validate_maps import parse_field_type_grid


def run_original_stage01_first_battle_replay(archive_root: Path):
    """Replay two original-map player moves and the first real Battle.

    The encrypted commercial Stage01.isn and Stage01.fd are opt-in inputs, not
    committed to the public repository. Player destinations and the attack
    target are explicit inputs. Scheduler decisions, NPC callbacks, map
    reachability, weapon selection, battle calculation, result application,
    kill processing and Section 2 event dispatch use the existing native-
    derived headless implementations.
    """
    scenario_path = archive_root / "Stage01.isn"
    map_path = archive_root / "Stage01.fd"
    if not scenario_path.is_file() or not map_path.is_file():
        raise ValueError("archive_root must contain original Stage01.isn and Stage01.fd")

    scenario_bytes = scenario_path.read_bytes()
    map_bytes = map_path.read_bytes()
    scenario_sha = hashlib.sha256(scenario_bytes).hexdigest()
    map_sha = hashlib.sha256(map_bytes).hexdigest()
    document = parse_scenario(
        decrypt_scenario_bytes(scenario_bytes).decode("utf-8", "strict"),
        "Stage01.isn",
    )
    grid = parse_field_type_grid(map_bytes.decode("utf-8", "strict"), "Stage01.fd")
    if (grid.width, grid.height) != (30, 30):
        raise AssertionError("original Stage01.fd must be 30x30")

    runtime = HeadlessScenarioRuntime(map_directory=archive_root)
    state = runtime.state
    stage = state.stage
    recorder = DeterministicReplayRecorder(
        state,
        metadata={
            "scenario": "original encrypted Stage01 first ordinary player battle",
            "Stage01.isn_sha256": scenario_sha,
            "Stage01.fd_sha256": map_sha,
            "map_dimensions": [grid.width, grid.height],
            "player_inputs": {
                "move_1": [11, 16],
                "move_2": [13, 16],
                "attack_target": "Swordsman",
            },
            "battle_rolls": {"primary_hit": 0, "primary_critical": 99},
            "ui_policy": "selector requests only; no rendering, audio playback or blocking waits",
        },
    )

    def load_opening():
        report = runtime.execute_section(document, "1")
        if report.stopped_at is not None or report.diagnostics:
            raise AssertionError((report.stopped_at, report.diagnostics))
        return {
            "live_units": list(stage.live_units),
            "map_units": list(stage.map_units),
            "event_registrations": len(stage.event_set),
            "swordsman_min_hp_after_init": state.units["Swordsman"].min_hp,
        }

    recorder.record_step(
        "stage01-original-opening-section",
        {"section": "1", "sha256": scenario_sha},
        load_opening,
    )

    def new_game_state():
        stage.is_resuming = False
        stage.is_game_over = False
        stage.stop_command = 0
        return {
            "is_resuming": stage.is_resuming,
            "is_game_over": stage.is_game_over,
            "stop_command": stage.stop_command,
        }

    recorder.record_step("stage01-new-game-state", {}, new_game_state)

    def begin_player_turn():
        selection = runtime.find_next_active_unit()
        if selection.active_unit != "Huben Draknir":
            raise AssertionError(f"expected Huben Draknir, got {selection.active_unit!r}")
        turn = runtime.prepare_active_unit_turn(auto_play_mode=False)
        if turn.dispatch_selector != "startPlayerTurn":
            raise AssertionError(turn.dispatch_selector)
        handoff = execute_start_player_turn_handoff(state, turn)
        if not handoff.input_callback_requested or handoff.input_action_executed:
            raise AssertionError("startPlayerTurn must stop at the input boundary")
        return {
            "active_unit": selection.active_unit,
            "ordered_units": list(selection.ordered_units),
            "pilot": turn.pilot_name,
            "dispatch": turn.dispatch_selector,
            "input_callback_requested": handoff.input_callback_requested,
        }

    def apply_player_move(target: Position, origin: Position):
        unit = state.units["Huben Draknir"]
        if unit.cell_position != origin:
            raise AssertionError(f"unexpected move origin {unit.cell_position}, expected {origin}")
        mobility = runtime.calculate_unit_mobility_map(
            "Huben Draknir", grid.field_types, grid.width, grid.height
        )
        remaining = mobility.remaining_at(target)
        if remaining <= 0:
            raise AssertionError(f"player target {target} is not reachable on Stage01.fd")
        move = execute_focused_command_move(
            runtime, grid.field_types, grid.width, grid.height, target
        )
        if not move.reachable or not move.did_move:
            raise AssertionError(move)
        command_finish = execute_focused_command_finish_turn(state)
        if not command_finish.turn_finished_condition_signaled:
            raise AssertionError(command_finish)
        finish = runtime.finish_turn_before_user_touch(document)
        if finish is None or not finish.completed:
            raise AssertionError(None if finish is None else finish.unsupported_reason)
        runtime.signal_user_touch()
        presentation = runtime.finish_turn_presentation(document)
        if presentation is None or not presentation.event_flush.completed:
            raise AssertionError(presentation)
        return {
            "origin": [origin.x, origin.y],
            "target": [target.x, target.y],
            "remaining_mobility": remaining,
            "movement_path": [[point.x, point.y] for point in move.movement_path],
            "action_gauge_after": unit.action_gauge,
            "finish_turn_completed": finish.completed,
            "presentation_completed": stage.turn_presentation_completed,
        }

    def first_player_move():
        begin = begin_player_turn()
        moved = apply_player_move(Position(11, 16), Position(11, 22))
        return {"begin": begin, "move": moved}

    recorder.record_step(
        "stage01-player-turn-1-move", {"target": [11, 16]}, first_player_move
    )

    def run_npc_cycle_until_player():
        npc_turns: list[str] = []
        for _ in range(24):
            selection = runtime.find_next_active_unit()
            name = selection.active_unit
            unit = state.units[name]
            pilot = state.pilots.get(unit.pilot_name) if unit.pilot_name else None
            turn = runtime.prepare_active_unit_turn(
                auto_play_mode=False if pilot is not None and pilot.player_controlled else None
            )
            if turn.dispatch_selector == "startPlayerTurn":
                if name != "Huben Draknir":
                    raise AssertionError(f"unexpected next player Unit {name!r}")
                handoff = execute_start_player_turn_handoff(state, turn)
                if not handoff.input_callback_requested or handoff.input_action_executed:
                    raise AssertionError("NPC cycle crossed the player input boundary")
                return {
                    "npc_turns": npc_turns,
                    "next_player": name,
                    "stage_time": stage.stage_time,
                    "input_callback_requested": handoff.input_callback_requested,
                }
            if turn.dispatch_selector != "runNonPlayerTurn":
                raise AssertionError((name, turn.dispatch_selector))
            ai = runtime.execute_non_player_turn_area_then_defensive_pp_fallback(
                grid.field_types,
                grid.width,
                grid.height,
                field_grid=grid,
                full_force_random_value=0,
            )
            if ai.post_pp_action and ai.post_pp_action.opponent_unit_name:
                raise AssertionError(f"unexpected NPC Battle during response cycle: {name}")
            if not stage.turn_finished_condition_signaled:
                raise AssertionError(f"NPC {name!r} did not signal turnFinishedCondition")
            finish = runtime.finish_turn_before_user_touch(document)
            if finish is None or not finish.completed:
                raise AssertionError((name, None if finish is None else finish.unsupported_reason))
            runtime.signal_user_touch()
            presentation = runtime.finish_turn_presentation(document)
            if presentation is None or not presentation.event_flush.completed:
                raise AssertionError((name, presentation))
            npc_turns.append(name)
        raise AssertionError("scheduler did not reach Huben Draknir within 24 NPC turns")

    recorder.record_step(
        "stage01-first-native-npc-response-cycle",
        {"expected_next_player": "Huben Draknir"},
        run_npc_cycle_until_player,
    )

    recorder.record_step(
        "stage01-player-turn-2-move",
        {"target": [13, 16]},
        lambda: apply_player_move(Position(13, 16), Position(11, 16)),
    )

    recorder.record_step(
        "stage01-second-native-npc-response-cycle",
        {"expected_next_player": "Huben Draknir"},
        run_npc_cycle_until_player,
    )

    def attack_swordsman_and_finish():
        if stage.active_unit != "Huben Draknir":
            raise AssertionError(f"unexpected active Unit {stage.active_unit!r}")
        command = execute_focused_command_attack(state, "Swordsman")
        setup = prepare_focused_player_battle_setup(state, grid)
        if (
            setup.active_weapon_index != 0
            or setup.opponent_weapon_index != -1
            or not setup.weapon_usable[0]
        ):
            raise AssertionError(setup)
        if state.units["Swordsman"].min_hp != 0:
            raise AssertionError("Unit.initWithIndex: minHP zero initialization was not retained")

        engage = execute_battle_setup_command_engage(state, grid)
        execute_battle_setup_engage_battle(state)
        execute_player_maybe_do_battle(state)
        worker = runtime.process_provoking(document)
        if not worker.completed:
            raise AssertionError(worker)
        handoff = runtime.continue_after_finished_provoking(
            worker,
            grid,
            primary_hit_die_roll=0,
            primary_critical_die_roll=99,
        )
        battle = stage.battle
        if battle is None or handoff.finished_provoking.dispatch_selector != "enterBattle":
            raise AssertionError(handoff)
        result = battle.attack_result
        battle_finish = runtime.finish_battle_scene()
        if not battle_finish.turn_finished_condition_signaled:
            raise AssertionError(battle_finish)
        turn_finish = runtime.finish_turn_before_user_touch(document)
        if turn_finish is None or not turn_finish.completed:
            raise AssertionError(None if turn_finish is None else turn_finish.unsupported_reason)
        runtime.signal_user_touch()
        presentation = runtime.finish_turn_presentation(document)
        if presentation is None or not presentation.event_flush.completed:
            raise AssertionError(presentation)

        event_flush = presentation.event_flush
        return {
            "attack_command_sound_id": command.sound_id,
            "battle_setup": {
                "weapon_index": setup.active_weapon_index,
                "counter_weapon_index": setup.opponent_weapon_index,
                "weapon_usable": list(setup.weapon_usable),
                "normal_damage": engage.psychic_reports[-1].baseline_calculation.normal_damage,
                "hit_chance": engage.psychic_reports[-1].baseline_calculation.hit_chance,
            },
            "battle": {
                "hit": result.hit,
                "critical": result.critical,
                "damage": result.damage,
                "destroyed": result.destroyed,
                "target_hp_before": 2100,
                "target_hp_after": state.units["Swordsman"].current_hp,
                "energy_after_weapon_use": state.units["Huben Draknir"].current_energy,
                "did_attack": battle_finish.did_attack_after,
            },
            "finish_turn": {
                "completed": turn_finish.completed,
                "action_gauge_after": turn_finish.unit_effects.action_gauge_after,
                "resource_costs_verified": turn_finish.combat.resource_costs_verified,
                "turn_presentation_completed": stage.turn_presentation_completed,
            },
            "kill_event": {
                "swordsman_still_live": "Swordsman" in stage.live_units,
                "dispatched_event_arguments": [event["argument"] for event in event_flush.dispatched_events],
                "section_2_commands": [
                    record.command for record in event_flush.target_reports[0].executed
                ] if event_flush.target_reports else [],
            },
            "luke_will_after": state.pilots["Luke"].will_power,
        }

    recorder.record_step(
        "stage01-player-battle-swordsman-through-kill-event",
        {"target": "Swordsman", "hit_roll": 0, "critical_roll": 99},
        attack_swordsman_and_finish,
    )

    def first_npc_response_after_swordsman_kill():
        selection = runtime.find_next_active_unit()
        if selection.active_unit != "Defender":
            raise AssertionError(
                f"expected original Stage01 Defender after the Swordsman kill, got {selection.active_unit!r}"
            )
        turn = runtime.prepare_active_unit_turn()
        event_start = len(state.scene_events)
        if turn.dispatch_selector != "runNonPlayerTurn":
            raise AssertionError(turn.dispatch_selector)
        report = runtime.execute_non_player_turn_area_then_defensive_pp_fallback(
            field_grid.field_types,
            field_grid.width,
            field_grid.height,
            field_grid=field_grid,
            full_force_random_value=0,
        )
        post = report.post_pp_action
        if post is None:
            raise AssertionError("Defender did not reach the native post-PP action")
        if post.action != "move_as_move_pattern":
            raise AssertionError(f"unexpected Defender action after Swordsman kill: {post.action}")
        if stage.opponent_unit is not None or post.opponent_unit_name is not None:
            raise AssertionError(
                f"stale opponentUnit was reused after Swordsman kill: {stage.opponent_unit!r}"
            )
        if not stage.turn_finished_condition_signaled:
            raise AssertionError("targetless Defender turn did not signal turnFinishedCondition")
        if any(
            event.get("type") == "native_background_selector_requested"
            and event.get("selector") == "processProvoking"
            for event in state.scene_events[event_start:]
        ):
            raise AssertionError("targetless Defender turn must not schedule processProvoking")

        finish = runtime.finish_turn_before_user_touch(document)
        if finish is None or not finish.completed:
            raise AssertionError(None if finish is None else finish.unsupported_reason)
        runtime.signal_user_touch()
        presentation = runtime.finish_turn_presentation(document)
        if presentation is None or not presentation.event_flush.completed:
            raise AssertionError(presentation)
        return {
            "active_unit": selection.active_unit,
            "dispatch_selector": turn.dispatch_selector,
            "action": post.action,
            "previous_opponent_cleared": stage.opponent_unit is None,
            "opponent": post.opponent_unit_name,
            "move_pattern": post.movement_pattern_selection.move_pattern,
            "turn_finished": stage.turn_finished_condition_signaled,
            "presentation_completed": stage.turn_presentation_completed,
            "old_battle_reference_retained": stage.battle is not None,
        }

    recorder.record_step(
        "stage01-first-npc-response-after-swordsman-kill",
        {"expected_active_unit": "Defender", "stale_previous_opponent": "Swordsman"},
        first_npc_response_after_swordsman_kill,
    )

    swordsman = state.units["Swordsman"]
    if swordsman.current_hp != 0 or "Swordsman" in stage.live_units:
        raise AssertionError("original Stage01 Swordsman was not killed and removed")
    if not stage.turn_presentation_completed or stage.is_game_over:
        raise AssertionError("Stage01 unexpectedly ended or player turn presentation failed")
    if stage.next_scenario_name is not None:
        raise AssertionError("first Swordsman kill must not fabricate a Stage02 transition")

    return recorder.to_jsonl(), state


class OriginalStage01CombatReplayTests(unittest.TestCase):
    def test_original_stage01_section4_accepts_multiword_specificunit_target(self):
        archive_value = os.environ.get("EUSTRATH_ORIGINAL_ARCHIVE_ROOT")
        if not archive_value:
            self.skipTest(
                "set EUSTRATH_ORIGINAL_ARCHIVE_ROOT to a directory containing original Stage01.isn and Stage01.fd"
            )

        archive_root = Path(archive_value)
        scenario_path = archive_root / "Stage01.isn"
        map_path = archive_root / "Stage01.fd"
        self.assertTrue(scenario_path.is_file(), scenario_path)
        self.assertTrue(map_path.is_file(), map_path)

        scenario_text = decrypt_scenario_bytes(scenario_path.read_bytes()).decode(
            "utf-8", errors="strict"
        )
        document = parse_scenario(scenario_text, str(scenario_path))
        runtime = HeadlessScenarioRuntime(map_directory=archive_root)

        opening = runtime.execute_section(document, "1")
        self.assertIsNone(opening.stopped_at, opening.stopped_at)
        self.assertEqual(opening.diagnostics, [])
        self.assertIn("Defender", runtime.state.units)
        self.assertIn("Huben Draknir", runtime.state.units)

        section = runtime.execute_section(document, "4")
        self.assertIsNone(section.stopped_at, section.stopped_at)
        self.assertEqual(section.diagnostics, [])
        defender = runtime.state.units["Defender"]
        self.assertEqual(defender.attack_preference, 2)
        self.assertEqual(defender.move_pattern, 2)
        self.assertEqual(defender.target.kind, "unit")
        self.assertEqual(defender.target.unit_name, "Huben Draknir")

    def test_original_stage01_defeat_runs_section4_and_stops_scheduler(self):
        archive_value = os.environ.get("EUSTRATH_ORIGINAL_ARCHIVE_ROOT")
        if not archive_value:
            self.skipTest(
                "set EUSTRATH_ORIGINAL_ARCHIVE_ROOT to a directory containing original Stage01.isn and Stage01.fd"
            )

        archive_root = Path(archive_value)
        scenario_path = archive_root / "Stage01.isn"
        map_path = archive_root / "Stage01.fd"
        self.assertTrue(scenario_path.is_file(), scenario_path)
        self.assertTrue(map_path.is_file(), map_path)
        document = parse_scenario(
            decrypt_scenario_bytes(scenario_path.read_bytes()).decode(
                "utf-8", errors="strict"
            ),
            str(scenario_path),
        )
        field_grid = parse_field_type_grid(
            map_path.read_text(encoding="utf-8"), str(map_path)
        )
        runtime = HeadlessScenarioRuntime(map_directory=archive_root)
        opening = runtime.execute_section(document, "1")
        self.assertIsNone(opening.stopped_at, opening.stopped_at)
        self.assertEqual(opening.diagnostics, [])

        # Seed the already-selected NPC Battle and the player's remaining HP.
        # The original primary result is then calculated from Stage01 Unit,
        # Pilot, WeaponInfo and the original map tables, using explicit dice.
        stage = runtime.state.stage
        stage.is_resuming = False
        stage.active_unit = "PyroKnight"
        stage.opponent_unit = "Huben Draknir"
        stage.active_weapon = 0
        stage.opponent_weapon = -1
        stage.did_move = False
        stage.did_attack = False
        stage.did_repair = False
        stage.turn_finished_condition_signaled = False
        runtime.state.units["Huben Draknir"].current_hp = 1065

        entered = runtime.enter_battle()
        self.assertTrue(entered.battle_created)
        scene = runtime.execute_battle_show_battle_scene(
            field_grid,
            primary_hit_die_roll=0,
            primary_critical_die_roll=99,
        )
        battle = stage.battle
        self.assertIsNotNone(battle)
        self.assertTrue(scene.primary_attack.result.destroyed)
        self.assertEqual(scene.primary_attack.result.damage, 1306)
        runtime.finish_battle_scene()
        self.assertEqual(runtime.state.units["Huben Draknir"].current_hp, 0)

        finish = runtime.finish_turn_before_user_touch(document)
        self.assertIsNotNone(finish)
        self.assertTrue(finish.completed, finish.unsupported_reason)
        self.assertTrue(finish.combat.battle_finish.events.completed)
        self.assertIn("Huben Draknir", stage.destroyed_units)
        self.assertNotIn("Huben Draknir", stage.live_units)

        # Original Stage01 Section 4 assigns the multiword specificunit target.
        defender = runtime.state.units["Defender"]
        self.assertEqual(defender.attack_preference, 2)
        self.assertEqual(defender.move_pattern, 2)
        self.assertEqual(defender.target.kind, "unit")
        self.assertEqual(defender.target.unit_name, "Huben Draknir")
        self.assertTrue(any(
            event.get("type") == "event_dispatched"
            and event.get("argument") == "4"
            for event in runtime.state.scene_events
        ))

        runtime.signal_user_touch()
        presentation = runtime.finish_turn_presentation(document)
        self.assertIsNotNone(presentation)
        self.assertTrue(presentation.event_flush.completed)
        self.assertTrue(stage.is_game_over)
        self.assertTrue(stage.turn_presentation_completed)

        selection = runtime.find_next_active_unit()
        self.assertIsNone(selection.active_unit)
        self.assertTrue(selection.game_over)
        self.assertTrue(selection.stage_over)

    def test_original_stage01_first_player_battle_applies_native_kill_and_finish_turn(self):
        archive_value = os.environ.get("EUSTRATH_ORIGINAL_ARCHIVE_ROOT")
        if not archive_value:
            self.skipTest(
                "set EUSTRATH_ORIGINAL_ARCHIVE_ROOT to a directory containing original Stage01.isn and Stage01.fd"
            )

        replay_log, replay_state = run_original_stage01_first_battle_replay(Path(archive_value))
        self.assertEqual(replay_state.units["Swordsman"].current_hp, 0)
        self.assertNotIn("Swordsman", replay_state.stage.live_units)
        self.assertEqual(replay_state.units["Huben Draknir"].cell_position, Position(13, 16))
        self.assertEqual(replay_state.units["Huben Draknir"].current_energy, 138)
        self.assertEqual(replay_state.pilots["Luke"].will_power, 127)
        # Defender's next native turn resets the per-turn didAttack flag.
        self.assertFalse(replay_state.stage.did_attack)
        self.assertTrue(replay_state.stage.turn_finished_condition_signaled)
        self.assertTrue(replay_state.stage.turn_presentation_completed)
        self.assertFalse(replay_state.stage.is_game_over)
        self.assertIsNone(replay_state.stage.next_scenario_name)

        records = [json.loads(line) for line in replay_log.splitlines()]
        self.assertEqual(records[0]["step_count"], 8)
        self.assertEqual(
            [record["label"] for record in records[1:]],
            [
                "stage01-original-opening-section",
                "stage01-new-game-state",
                "stage01-player-turn-1-move",
                "stage01-first-native-npc-response-cycle",
                "stage01-player-turn-2-move",
                "stage01-second-native-npc-response-cycle",
                "stage01-player-battle-swordsman-through-kill-event",
                "stage01-first-npc-response-after-swordsman-kill",
            ],
        )
        self.assertTrue(all(record["error"] is None for record in records[1:]))
        first_npc_cycle = dict(records[4]["result"]["$mapping"])
        second_npc_cycle = dict(records[6]["result"]["$mapping"])
        self.assertEqual(
            first_npc_cycle["npc_turns"],
            ["Scout-2", "Scout-3", "PyroKnight", "Scout-1", "Scout-4"],
        )
        self.assertEqual(
            second_npc_cycle["npc_turns"],
            ["Swordsman", "Defender", "Scout-2", "Scout-3", "PyroKnight", "Scout-1", "Scout-4", "Swordsman"],
        )
        post_kill_npc = dict(records[8]["result"]["$mapping"])
        self.assertEqual(post_kill_npc["active_unit"], "Defender")
        self.assertEqual(post_kill_npc["action"], "move_as_move_pattern")
        self.assertTrue(post_kill_npc["previous_opponent_cleared"])
        self.assertIsNone(post_kill_npc["opponent"])
        self.assertTrue(post_kill_npc["turn_finished"])
        self.assertTrue(post_kill_npc["presentation_completed"])
        self.assertTrue(post_kill_npc["old_battle_reference_retained"])
        battle_result = dict(records[7]["result"]["$mapping"])
        battle = dict(battle_result["battle"]["$mapping"])
        setup = dict(battle_result["battle_setup"]["$mapping"])
        kill_event = dict(battle_result["kill_event"]["$mapping"])
        self.assertEqual((setup["weapon_index"], setup["counter_weapon_index"]), (0, -1))
        self.assertEqual((setup["normal_damage"], setup["hit_chance"]), (3095, 95))
        self.assertEqual(
            (battle["hit"], battle["critical"], battle["damage"], battle["target_hp_after"], battle["did_attack"]),
            (True, False, 3095, 0, True),
        )
        self.assertEqual(kill_event["dispatched_event_arguments"], ["2"])
        self.assertEqual(kill_event["section_2_commands"], ["if", "elseif", "endif"])
        self.assertTrue(records[-1]["events"])
