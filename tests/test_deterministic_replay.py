from __future__ import annotations

import hashlib
import json
import unittest

from tools.deterministic_replay import (
    DeterministicReplayRecorder,
    canonical_replay_json,
    runtime_state_sha256,
)
from tools.headless_runtime import HeadlessScenarioRuntime
from tools.pilot_info import resolve_pilot_info
from tools.unit_movement_stats import resolve_unit_info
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
