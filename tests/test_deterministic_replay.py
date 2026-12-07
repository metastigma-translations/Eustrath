from __future__ import annotations

import hashlib
import json
import unittest
from unittest.mock import patch

from tools.deterministic_replay import (
    DeterministicReplayRecorder,
    canonical_replay_json,
    runtime_state_sha256,
)
from tools.headless_runtime import HeadlessScenarioRuntime
from tools.ai_expectation import (
    NativeBattleExpectation,
    NativeBattleExpectationOfUnitReport,
    NativeMapBattleExpectationReport,
)
from tools.mobility_map import MobilityMap
from tools.pilot_info import resolve_pilot_info
from tools.unit_movement_stats import calculate_max_hp, resolve_unit_info
from tools.runtime_state import Position, Region
from tools.validate_maps import FieldTypeGrid
from tools.runtime_state import RuntimeState, UnitState
from tools.scenario_parser import parse_scenario


STAGE01_EVENT_SLICE = """<begin 1>
#when $unit(any-enemy) isdestroyed, go 2
#when $time(100) timeelapsed, go 7
<end 1>
<begin 2>
#if $unit(PyroKnight), $unit(Scout-1)
#elseif $unit(PyroKnight)
#save $flag(stage01_destroyed_branch)
#endif
<end 2>
<begin 7>
#save $flag(stage01_time_branch)
<end 7>
"""


def run_stage01_event_slice() -> tuple[str, RuntimeState]:
    document = parse_scenario(STAGE01_EVENT_SLICE, "stage01-replay-fixture.txt")
    runtime = HeadlessScenarioRuntime()

    luke_pilot = runtime.state.pilot("Luke")
    resolve_pilot_info(luke_pilot)
    luke_pilot.pilot_id = 1
    luke_pilot.faction = 0

    luke = runtime.state.unit("Huben Draknir")
    luke.pilot_name = luke_pilot.name
    luke_pilot.unit_name = luke.name

    for unit_name in ("PyroKnight", "Scout-1", "Huben Draknir"):
        runtime.state.unit(unit_name)
        runtime.state.stage.live_units.append(unit_name)
    runtime.state.stage.active_unit = "Huben Draknir"

    source_sha256 = hashlib.sha256(STAGE01_EVENT_SLICE.encode("utf-8")).hexdigest()
    recorder = DeterministicReplayRecorder(
        runtime.state,
        metadata={
            "scenario": "Stage01 event lifecycle fixture",
            "source_sha256": source_sha256,
            "seed_policy": "no random inputs; fixed timer delta 100",
        },
    )
    recorder.record_step(
        "register-startup-events",
        {"section": "1"},
        lambda: runtime.execute_section(document, "1"),
    )
    recorder.record_step(
        "destroy-unpiloted-enemy",
        {"unit": "Scout-1"},
        lambda: runtime.killed_unit("Scout-1"),
    )
    recorder.record_step(
        "flush-destroyed-event",
        {"expected_section": "2"},
        lambda: runtime.flush_scene_events(document),
    )
    recorder.record_step(
        "collect-timeelapsed-100",
        {"ticks": 100},
        lambda: runtime.collect_timeelapsed_events(100),
    )
    recorder.record_step(
        "flush-timer-event",
        {"expected_section": "7"},
        lambda: runtime.flush_scene_events(document),
    )

    return recorder.to_jsonl(), runtime.state


def run_npc_area_attack_replay() -> tuple[str, RuntimeState]:
    """Replay the existing native NPC area-weapon branch with fixed rolls."""
    runtime = HeadlessScenarioRuntime()
    attacker = runtime._unit("Legnus")
    attacker.cell_position = Position(10, 10)
    attacker.pilot_name = "Tiana"
    attacker.attack_type = 2
    attacker.attack_preference = 2
    attacker.move_pattern = 1
    attacker.repair_module = 0
    resolve_unit_info(attacker)
    attacker.current_hp = 3000
    attacker.current_energy = 5000
    ammo = list(attacker.ammo)
    ammo[-1] = 2
    attacker.ammo = tuple(ammo)

    pilot = runtime._pilot("Tiana")
    resolve_pilot_info(pilot)
    pilot.unit_name = attacker.name
    pilot.level = 11
    pilot.experience = 0
    pilot.will_power = 300
    pilot.will_power_change = 0
    pilot.faction = 1
    pilot.player_controlled = False
    pilot.pp_levels = (0,) * 15
    pilot.pp_flags = (0,) * 15

    targets = []
    for name, position in (
        ("Inishiard", Position(10, 9)),
        ("PyroKnight", Position(11, 10)),
        ("HydroKnight", Position(10, 11)),
    ):
        unit = runtime._unit(name)
        unit.cell_position = position
        resolve_unit_info(unit)
        unit.current_hp = 3000
        unit.current_energy = 1000
        unit.min_hp = 0
        targets.append(unit)

    stage = runtime.state.stage
    stage.active_unit = attacker.name
    stage.live_units[:] = [attacker.name, *(unit.name for unit in targets)]
    stage.map_units[:] = [attacker.name, *(unit.name for unit in targets)]
    stage.active_weapon = None
    stage.did_attack = False
    stage.attack_area = Region(0, 0, 20, 20)
    stage.turn_finished_condition_signaled = False
    stage.area_attack_results.clear()
    stage.area_attack_resources_consumed = False

    grid = FieldTypeGrid(
        path="<npc-area-replay-fixture>",
        width=21,
        height=21,
        field_types=(1,) * (21 * 21),
    )
    rolls = {unit.name: (0, 99) for unit in targets}
    terrain_costs = {1: (1, 1, 1)}
    recorder = DeterministicReplayRecorder(
        runtime.state,
        metadata={
            "scenario": "NPC area-weapon callback",
            "fixture": "synthetic fixed-state combat slice",
            "random_policy": "explicit per-target rolls; no generated RNG",
        },
    )

    def execute_branch() -> dict[str, object]:
        report = runtime.execute_non_player_turn_area_attack_branch(
            [0] * (grid.width * grid.height),
            grid.width,
            grid.height,
            field_grid=grid,
            rolls_by_target=rolls,
            terrain_costs=terrain_costs,
        )
        return {
            "callback_returned_early": report.callback_returned_early,
            "area_weapon_id": report.area_weapon_id,
            "did_attack": runtime.state.stage.did_attack,
            "turn_finished": runtime.state.stage.turn_finished_condition_signaled,
            "resource_consumed": runtime.state.stage.area_attack_resources_consumed,
            "result_targets": [
                result.unit_name
                for result in runtime.state.stage.area_attack_results
            ],
        }

    recorder.record_step(
        "execute-npc-area-weapon-branch",
        {
            "active_unit": attacker.name,
            "live_unit_order": list(stage.live_units),
            "field_grid": {
                "width": grid.width,
                "height": grid.height,
                "field_types_sha256": hashlib.sha256(
                    bytes(grid.field_types)
                ).hexdigest(),
            },
            "rolls_by_target": [
                [name, list(rolls[name])] for name in sorted(rolls)
            ],
            "terrain_costs": {"1": [1, 1, 1]},
        },
        execute_branch,
    )
    return recorder.to_jsonl(), runtime.state


def run_npc_single_target_battle_replay() -> tuple[str, RuntimeState]:
    """Replay the selected-target NPC ordinary-weapon path through turn finish."""
    runtime = HeadlessScenarioRuntime()
    attacker = runtime._unit("Legnus")
    attacker.cell_position = Position(10, 10)
    attacker.pilot_name = "Tiana"
    attacker.attack_type = 1
    attacker.attack_preference = 1
    attacker.move_pattern = 1
    attacker.repair_module = 0
    resolve_unit_info(attacker)
    attacker.current_energy = 5000
    attacker.action_gauge = 10000.0
    ammo = list(attacker.ammo)
    ammo[0] = 8
    attacker.ammo = tuple(ammo)

    attacker_pilot = runtime._pilot("Tiana")
    resolve_pilot_info(attacker_pilot)
    attacker_pilot.unit_name = attacker.name
    attacker_pilot.level = 11
    attacker_pilot.experience = 0
    attacker_pilot.will_power = 130
    attacker_pilot.will_power_change = 0
    attacker_pilot.faction = 0
    attacker_pilot.player_controlled = False
    attacker_pilot.pp_levels = (0,) * 15
    attacker_pilot.pp_flags = (0,) * 15
    attacker.current_hp = calculate_max_hp(runtime.state, attacker.name)

    opponent = runtime._unit("Inishiard")
    opponent.cell_position = Position(11, 10)
    resolve_unit_info(opponent)
    opponent.current_hp = 100000
    opponent.current_energy = 1000
    opponent.min_hp = 0

    opponent_pilot = runtime._pilot("Luke")
    resolve_pilot_info(opponent_pilot)
    opponent_pilot.unit_name = opponent.name
    opponent_pilot.faction = 1
    opponent_pilot.level = 8
    opponent_pilot.experience = 700
    opponent_pilot.will_power = 91
    opponent_pilot.will_power_change = 0
    opponent_pilot.player_controlled = False
    opponent.pilot_name = opponent_pilot.name

    stage = runtime.state.stage
    stage.active_unit = attacker.name
    stage.live_units[:] = [attacker.name, opponent.name]
    stage.map_units[:] = [attacker.name, opponent.name]
    stage.is_resuming = False
    stage.active_weapon = None
    stage.opponent_unit = None
    stage.opponent_weapon = -1
    stage.did_attack = False
    stage.did_move = False
    stage.did_repair = False
    stage.turn_finished_condition_signaled = False

    grid = FieldTypeGrid(
        path="<npc-single-target-replay-fixture>",
        width=21,
        height=21,
        field_types=(1,) * (21 * 21),
    )
    origin = attacker.cell_position
    assert origin is not None
    mobility_map = MobilityMap(
        width=21,
        height=21,
        cell_mobility=(0,) * (21 * 21),
        backpointers=bytes(21 * 21),
        start=origin,
    )
    selected_target = NativeBattleExpectationOfUnitReport(
        unit_name=attacker.name,
        queried_position=origin,
        moved=False,
        expectation=NativeBattleExpectation(25.0),
        selected_weapon_index=0,
        opponent_unit_name=opponent.name,
        opponent_weapon_index=-1,
        own_attack_score=30.0,
        counter_attack_score=5.0,
    )
    map_report = NativeMapBattleExpectationReport(
        unit_name=attacker.name,
        origin=origin,
        mobility=0,
        movement_type=0,
        mobility_map=mobility_map,
        mobility_occupancy=bytes(21 * 21),
        unit_placed=bytes(21 * 21),
        queue_positions=(origin,),
        evaluated_positions=(origin,),
        selected_position=origin,
        selected_unit_report=selected_target,
        expectation=NativeBattleExpectation(25.0),
    )
    document = parse_scenario(
        "<begin 1>\\n<end 1>\\n",
        "npc-single-target-replay",
    )

    recorder = DeterministicReplayRecorder(
        runtime.state,
        metadata={
            "scenario": "NPC ordinary single-target battle lifecycle",
            "fixture": "synthetic fixed-state combat slice",
            "target_selection": "precomputed native expectation report injected",
            "random_policy": "fixed primary hit=0 and critical=99; no generated RNG",
        },
    )

    def prepare_turn() -> dict[str, object]:
        report = runtime.prepare_active_unit_turn()
        return {
            "dispatch_selector": report.dispatch_selector,
            "player_controlled": report.player_controlled,
            "condition_prepared": report.wait_condition_prepared,
        }

    recorder.record_step(
        "prepare-npc-turn",
        {"active_unit": attacker.name},
        prepare_turn,
    )

    worker_holder: dict[str, object] = {}

    def execute_ai_turn() -> dict[str, object]:
        with patch(
            "tools.headless_runtime.evaluate_native_map_battle_expectation",
            return_value=map_report,
        ) as scorer:
            report = runtime.execute_non_player_turn_area_then_defensive_pp_fallback(
                [0] * (grid.width * grid.height),
                grid.width,
                grid.height,
                field_grid=grid,
                terrain_costs={1: (1, 1, 1)},
                full_force_random_value=0,
            )
        if scorer.call_count != 1:
            raise AssertionError("native Map expectation boundary was not called once")
        post = report.post_pp_action
        if post is None:
            raise AssertionError("selected-target post-PP action was not reached")
        return {
            "area_branch_continued": report.area_branch.ai_policy_continues,
            "selected_opponent": post.opponent_unit_name,
            "selected_position": (
                None if post.selected_position is None
                else [post.selected_position.x, post.selected_position.y]
            ),
            "selected_weapon": post.selected_own_weapon_index,
            "action": post.action,
            "maybe_do_battle": post.maybe_do_battle_requested,
            "provoking_background_requested": post.provoking_background_requested,
            "turn_finished": runtime.state.stage.turn_finished_condition_signaled,
            "did_attack": runtime.state.stage.did_attack,
        }

    recorder.record_step(
        "run-non-player-turn-selected-target",
        {
            "active_unit": attacker.name,
            "live_unit_order": [attacker.name, opponent.name],
            "field_grid": {
                "width": grid.width,
                "height": grid.height,
                "field_types_sha256": hashlib.sha256(
                    bytes(grid.field_types)
                ).hexdigest(),
            },
            "selected_expectation": {
                "position": [origin.x, origin.y],
                "opponent": opponent.name,
                "own_weapon": 0,
                "opponent_weapon": -1,
                "score": 25.0,
            },
            "full_force_random_value": 0,
        },
        execute_ai_turn,
    )

    def run_provoking_worker() -> dict[str, object]:
        worker = runtime.process_provoking(document)
        worker_holder["worker"] = worker
        return {
            "completed": worker.completed,
            "main_thread_callback_requested": worker.main_thread_callback_requested,
            "matched_event_lines": list(worker.matched_event_lines),
        }

    recorder.record_step(
        "process-provoking",
        {"scenario": "empty event slice"},
        run_provoking_worker,
    )

    def enter_battle() -> dict[str, object]:
        worker = worker_holder["worker"]
        handoff = runtime.continue_after_finished_provoking(
            worker,
            grid,
            primary_hit_die_roll=0,
            primary_critical_die_roll=99,
        )
        battle = runtime.state.stage.battle
        return {
            "dispatch_selector": handoff.finished_provoking.dispatch_selector,
            "battle_created": battle is not None,
            "awaiting_battle_scene_finish": handoff.awaiting_battle_scene_finish,
            "attack_weapon": None if battle is None else battle.attack_weapon,
            "counter_weapon": None if battle is None else battle.counter_weapon,
        }

    recorder.record_step(
        "finished-provoking-enter-battle",
        {
            "primary_hit_die_roll": 0,
            "primary_critical_die_roll": 99,
        },
        enter_battle,
    )

    recorder.record_step(
        "battle-scene-finished",
        {},
        lambda: {
            "turn_finished": runtime.finish_battle_scene().turn_finished_condition_signaled,
            "did_attack": runtime.state.stage.did_attack,
            "opponent_hp": opponent.current_hp,
        },
    )

    def finish_turn() -> dict[str, object]:
        report = runtime.finish_turn_before_user_touch(document)
        if report is None:
            raise AssertionError("finishTurn did not produce its report")
        return {
            "completed": report.completed,
            "awaiting_user_touch": report.awaiting_user_touch,
            "turn_results_shown": runtime.state.stage.turn_results_shown,
        }

    recorder.record_step(
        "finish-turn-before-user-touch",
        {},
        finish_turn,
    )
    recorder.record_step(
        "signal-user-touch",
        {},
        lambda: (
            runtime.signal_user_touch(),
            {"user_touch_ready": runtime.wait_for_user_touch()},
        )[1],
    )
    def finish_presentation() -> dict[str, object]:
        report = runtime.finish_turn_presentation(document)
        if report is None:
            raise AssertionError("finishTurn presentation did not produce its report")
        return {
            "battle_screen_cleared": report.battle_screen_cleared,
            "battle_music_stop_requested": report.battle_music_stop_requested,
            "event_flush_completed": report.event_flush.completed,
            "presentation_completed": runtime.state.stage.turn_presentation_completed,
        }

    recorder.record_step(
        "finish-turn-presentation",
        {},
        finish_presentation,
    )

    return recorder.to_jsonl(), runtime.state


class DeterministicReplayTests(unittest.TestCase):
    def test_runtime_hash_sorts_maps_and_sets_but_preserves_native_list_order(self):
        first = RuntimeState()
        first.units["B"] = UnitState(name="B")
        first.units["A"] = UnitState(name="A")
        first.flags.update(("zeta", "alpha"))
        first.scene_events.append({"z": 2, "a": 1})

        second = RuntimeState()
        second.units["A"] = UnitState(name="A")
        second.units["B"] = UnitState(name="B")
        second.flags.update(("alpha", "zeta"))
        second.scene_events.append({"a": 1, "z": 2})

        self.assertEqual(runtime_state_sha256(first), runtime_state_sha256(second))

        first.stage.live_units[:] = ["A", "B"]
        second.stage.live_units[:] = ["B", "A"]
        self.assertNotEqual(runtime_state_sha256(first), runtime_state_sha256(second))

    def test_canonical_json_rejects_unknown_objects_instead_of_using_repr(self):
        with self.assertRaisesRegex(TypeError, "unsupported replay value"):
            canonical_replay_json(object())

    def test_stage01_destroyed_and_timer_slice_replays_byte_identically(self):
        first_log, first_state = run_stage01_event_slice()
        second_log, second_state = run_stage01_event_slice()

        self.assertEqual(first_log, second_log)
        self.assertEqual(
            runtime_state_sha256(first_state),
            runtime_state_sha256(second_state),
        )
        self.assertIn("stage01_destroyed_branch", first_state.flags)
        self.assertIn("stage01_time_branch", first_state.flags)
        self.assertEqual(first_state.stage.destroyed_units, ["Scout-1"])
        self.assertNotIn("Scout-1", first_state.stage.live_units)

        records = [json.loads(line) for line in first_log.splitlines()]
        self.assertEqual(records[0]["record"], "header")
        self.assertEqual(records[0]["schema"], "eustrath-headless-replay/v1")
        self.assertEqual(records[0]["step_count"], 5)
        self.assertEqual(
            [record["label"] for record in records[1:]],
            [
                "register-startup-events",
                "destroy-unpiloted-enemy",
                "flush-destroyed-event",
                "collect-timeelapsed-100",
                "flush-timer-event",
            ],
        )
        self.assertNotEqual(
            records[1]["before_state_sha256"],
            records[1]["after_state_sha256"],
        )
        self.assertTrue(any(record["events"] for record in records[1:]))

    def test_npc_area_attack_slice_replays_byte_identically(self):
        first_log, first_state = run_npc_area_attack_replay()
        second_log, second_state = run_npc_area_attack_replay()

        self.assertEqual(first_log, second_log)
        self.assertEqual(
            runtime_state_sha256(first_state),
            runtime_state_sha256(second_state),
        )
        self.assertTrue(first_state.stage.did_attack)
        self.assertTrue(first_state.stage.turn_finished_condition_signaled)
        self.assertTrue(first_state.stage.area_attack_resources_consumed)
        self.assertEqual(
            [result.unit_name for result in first_state.stage.area_attack_results],
            ["Inishiard", "PyroKnight", "HydroKnight"],
        )

        records = [json.loads(line) for line in first_log.splitlines()]
        self.assertEqual(records[0]["step_count"], 1)
        self.assertEqual(
            records[1]["label"],
            "execute-npc-area-weapon-branch",
        )
        self.assertNotEqual(
            records[1]["before_state_sha256"],
            records[1]["after_state_sha256"],
        )
        self.assertTrue(records[1]["events"])
        self.assertIsNone(records[1]["error"])

    def test_npc_single_target_battle_lifecycle_replays_byte_identically(self):
        first_log, first_state = run_npc_single_target_battle_replay()
        second_log, second_state = run_npc_single_target_battle_replay()

        self.assertEqual(first_log, second_log)
        self.assertEqual(
            runtime_state_sha256(first_state),
            runtime_state_sha256(second_state),
        )
        self.assertTrue(first_state.stage.turn_presentation_completed)
        self.assertTrue(first_state.stage.turn_finished_condition_signaled)
        self.assertLess(first_state.units["Inishiard"].current_hp, 100000)
        self.assertTrue(first_state.stage.turn_results_shown)

        records = [json.loads(line) for line in first_log.splitlines()]
        self.assertEqual(records[0]["step_count"], 8)
        self.assertEqual(
            [record["label"] for record in records[1:]],
            [
                "prepare-npc-turn",
                "run-non-player-turn-selected-target",
                "process-provoking",
                "finished-provoking-enter-battle",
                "battle-scene-finished",
                "finish-turn-before-user-touch",
                "signal-user-touch",
                "finish-turn-presentation",
            ],
        )
        ai_result = dict(records[2]["result"]["$mapping"])
        battle_result = dict(records[5]["result"]["$mapping"])
        self.assertEqual(ai_result["action"], "attack_selected_opponent")
        self.assertEqual(ai_result["selected_opponent"], "Inishiard")
        self.assertTrue(ai_result["provoking_background_requested"])
        self.assertTrue(battle_result["did_attack"])
        self.assertTrue(all(record["error"] is None for record in records[1:]))
        self.assertTrue(all(record["events"] for record in records[1:]))

    def test_failed_callback_is_recorded_and_re_raised_without_fabricated_events(self):
        state = RuntimeState()
        recorder = DeterministicReplayRecorder(state)
        before = runtime_state_sha256(state)

        def fail_closed():
            raise ValueError("required combat input is unresolved")

        with self.assertRaisesRegex(ValueError, "required combat input is unresolved"):
            recorder.record_step(
                "reject-unresolved-combat-input",
                {"opponent_weapon": None},
                fail_closed,
            )

        self.assertEqual(runtime_state_sha256(state), before)
        record = json.loads(recorder.to_jsonl().splitlines()[1])
        self.assertEqual(record["error"]["type"], "builtins.ValueError")
        self.assertEqual(
            record["error"]["message"],
            "required combat input is unresolved",
        )
        self.assertEqual(record["events"], [])


if __name__ == "__main__":
    unittest.main()
