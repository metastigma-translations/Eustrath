import os
import unittest
import tempfile
from pathlib import Path

from tools.headless_runtime import HeadlessScenarioRuntime, state_summary
from tools.ai_move_pattern import (
    build_native_ai_move_pattern_map,
    select_native_ai_move_pattern_target,
    route_native_ai_move_pattern,
)
from tools.runtime_state import Position, RuntimeState, AttackResult, BattleState, PilotState, UnitState
from tools.pilot_info import resolve_pilot_info
from tools.scenario_parser import parse_file, parse_scenario
from tools.eustrath_des import decrypt_scenario_bytes
from tools.unit_movement_stats import calculate_max_energy, calculate_max_hp, resolve_unit_info
from tools.validate_maps import FieldTypeGrid, parse_field_type_grid


class HeadlessRuntimeTests(unittest.TestCase):
    def test_full_stage01_opening_resolves_native_unit_and_pilot_definitions(self):
        source = """<begin 1>
#join $pilot(Luke)
#join $pilot(Tiana)
#mount $unit(Huben Draknir) $pilot(Luke)
#mount $unit(PyroKnight) $pilot(Officer A)
#mount $unit(Scout-1) $pilot(Scout)
#mount $unit(Scout-2) $pilot(Scout)
#mount $unit(Scout-3) $pilot(Scout)
#mount $unit(Scout-4) $pilot(Scout)
#mount $unit(Defender) $pilot(Defender)
#mount $unit(Swordsman) $pilot(Swordsman)
#set $unit(PyroKnight) $pos(23 10) $attr(attackpreference=passive) $attr(movepattern=specificregion 6 25 2 2) $attr(ablevel=10) $item(Fire Jewel)
#set $unit(Scout-1) $pos(22 7) $attr(ablevel=8) $attr(bossunit=PyroKnight)
#set $unit(Scout-2) $pos(26 13) $attr(ablevel=8)
#set $unit(Scout-3) $pos(20 7) $attr(ablevel=8)
#set $unit(Scout-4) $pos(26 11) $attr(ablevel=8) $attr(bossunit=PyroKnight)
#set $unit(Defender) $pos(18 17) $attr(attackpreference=passive) $attr(movepattern=specificregion 6 25 2 2) $attr(ablevel=9)
#set $unit(Swordsman) $pos(16 15) $attr(ablevel=9)
#set $unit(Huben Draknir) $pos(11 22) $attr(ablevel=8)
#appear $unit(PyroKnight)
#appear $unit(Scout-1)
#appear $unit(Scout-2)
#appear $unit(Scout-3)
#appear $unit(Scout-4)
#appear $unit(Defender)
#appear $unit(Swordsman)
#endchat
#appear $unit(Huben Draknir)
#set $unit(Huben Draknir) $attr(actcount=7000)
#endchat
#ignite $unit(Huben Draknir)
#set $unit(Huben Draknir) $attr(will=10)
#when $unit(any-enemy) isdestroyed, go 2
#when $unit(Huben Draknir) attacked $unit(PyroKnight), go 3
#when $unit(Huben Draknir) killing $unit(PyroKnight), go 4
#when $unit(any-enemy) moved $region(6 25 2 2), go 5
#when $time(100) timeelapsed, go 7
#when $unit(all-enemies) isdestroyed, go 100
<end 1>
"""
        runtime = HeadlessScenarioRuntime()
        report = runtime.execute_section(parse_scenario(source, "Stage01.txt"), "1")
        self.assertIsNone(report.stopped_at)
        self.assertEqual(report.diagnostics, [])
        self.assertEqual(len(report.executed), 37)
        partial_sets = [
            record for record in report.executed
            if record.command == "set" and record.status == "partial"
        ]
        self.assertEqual(partial_sets, [])
        self.assertEqual(len(runtime.state.pilots), 9)
        self.assertEqual(len(runtime.state.stage.live_units), 8)
        self.assertEqual(len(runtime.state.stage.map_units), 8)
        self.assertEqual(runtime.state.stage.off_stage_units, [])
        self.assertEqual(len(runtime.state.stage.event_set), 6)

        expected_models = {
            "Huben Draknir": "Huben Draknir",
            "PyroKnight": "PyroKnight",
            "Scout-1": "Scout",
            "Scout-2": "Scout",
            "Scout-3": "Scout",
            "Scout-4": "Scout",
            "Defender": "Defender",
            "Swordsman": "Swordsman",
        }
        for instance_name, model_name in expected_models.items():
            unit = runtime.state.units[instance_name]
            self.assertFalse(unit.is_placeholder, instance_name)
            self.assertEqual(unit.model_name, model_name)
            self.assertIsNotNone(unit.base_stats.max_hp)
            self.assertIsNotNone(unit.base_stats.mobility)
            self.assertIsNotNone(unit.base_movement_type)

        huben = runtime.state.units["Huben Draknir"]
        self.assertEqual(huben.current_hp, huben.base_stats.max_hp)
        self.assertEqual(huben.current_energy, huben.base_stats.max_energy)
        self.assertEqual(huben.action_gauge, 7000.0)
        self.assertEqual(huben.pilot_name, "Luke")
        self.assertEqual(runtime.state.pilots["Luke"].will_power, 125)
        self.assertEqual(runtime.state.pilots["Luke"].level, 8)
        self.assertEqual(runtime.state.units["PyroKnight"].stored_item, "Fire Jewel")
        self.assertEqual(runtime.state.units["PyroKnight"].stored_item_id, 2)
        self.assertEqual(runtime.state.units["Scout-1"].boss_unit_name, "PyroKnight")
        self.assertEqual(runtime.state.units["Scout-4"].boss_unit_name, "PyroKnight")

        for pilot in runtime.state.pilots.values():
            self.assertFalse(pilot.is_placeholder, pilot.name)
            self.assertIsNotNone(pilot.pilot_id)
            self.assertIsNotNone(pilot.ability.offense_power)
            self.assertEqual(len(pilot.pp_levels), 15)
            self.assertEqual(len(pilot.pp_flags), 15)

    def test_stage01_destroyed_enemy_and_timer_events_dispatch_real_section_targets(self):
        source = """<begin 1>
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
        document = parse_scenario(source, "stage01-event-lifecycle-fixture.txt")
        runtime = HeadlessScenarioRuntime()

        # Reproduce the Stage01 start predicates: a living allied Luke,
        # live PyroKnight and a live enemy Scout-1. The Scout is deliberately
        # unpiloted here, which follows native Unit.isEnemyUnit:nil behavior.
        luke_pilot = runtime.state.pilot("Luke")
        resolve_pilot_info(luke_pilot)
        luke_pilot.pilot_id = 1
        luke_pilot.faction = 0
        luke = runtime.state.unit("Huben Draknir")
        luke.pilot_name = luke_pilot.name
        luke_pilot.unit_name = luke.name

        for unit_name in ("PyroKnight", "Scout-1", "Huben Draknir"):
            unit = runtime.state.unit(unit_name)
            runtime.state.stage.live_units.append(unit_name)
        runtime.state.stage.active_unit = "Huben Draknir"

        registered = runtime.execute_section(document, "1")
        self.assertTrue(registered.completed, registered.diagnostics)
        self.assertEqual(len(runtime.state.stage.event_set), 2)
        self.assertEqual(luke_pilot.faction, 0)
        self.assertFalse(runtime.state.stage.is_game_over)

        runtime.killed_unit("Scout-1")
        first_flush = runtime.flush_scene_events(document)
        self.assertTrue(first_flush.completed, first_flush.diagnostics)
        self.assertEqual(len(first_flush.dispatched_events), 1)
        self.assertEqual(first_flush.dispatched_events[0]["argument"], "2")
        self.assertEqual(len(first_flush.target_reports), 1)
        self.assertIn("stage01_destroyed_branch", runtime.state.flags)
        self.assertNotIn("stage01_time_branch", runtime.state.flags)
        self.assertFalse(runtime.state.stage.is_game_over)
        self.assertEqual(runtime.state.stage.destroyed_units, ["Scout-1"])
        self.assertNotIn("Scout-1", runtime.state.stage.live_units)
        self.assertIn("Huben Draknir", runtime.state.stage.live_units)

        runtime.collect_timeelapsed_events(100)
        timer_flush = runtime.flush_scene_events(document)
        self.assertTrue(timer_flush.completed, timer_flush.diagnostics)
        self.assertEqual(len(timer_flush.dispatched_events), 1)
        self.assertEqual(timer_flush.dispatched_events[0]["argument"], "7")
        self.assertEqual(len(timer_flush.target_reports), 1)
        self.assertIn("stage01_time_branch", runtime.state.flags)
        self.assertFalse(runtime.state.stage.is_game_over)


    def test_find_next_active_unit_collects_and_flushes_native_timeelapsed_events(self):
        document = parse_scenario(
            """<begin 1>
#when $time(5) timeelapsed, go 2
<end 1>
<begin 2>
#save $flag(time_elapsed_scheduler_dispatch)
<end 2>
""",
            "timeelapsed-scheduler-integration.txt",
        )
        runtime = HeadlessScenarioRuntime()
        unit = runtime.state.unit("Huben Draknir")
        resolve_unit_info(unit)
        pilot = runtime.state.pilot("Luke")
        resolve_pilot_info(pilot)
        unit.pilot_name = pilot.name
        pilot.unit_name = unit.name
        pilot.player_controlled = True
        pilot.faction = 0
        pilot.pp_levels = (0,) * 15
        pilot.pp_flags = (0,) * 15
        pilot.temp_pp_flags = (0,) * 15

        unit.current_energy = calculate_max_energy(runtime.state, unit.name)
        unit.action_gauge = 0.0
        unit.stay_until_time = 0.0

        stage = runtime.state.stage
        stage.active_unit = unit.name
        stage.live_units[:] = [unit.name]
        stage.map_units[:] = [unit.name]
        stage.is_game_over = False
        stage.stage_over = False
        stage.stage_time = 0.0
        stage.time_tick = 0.0
        stage.stop_command = 0

        registered = runtime.execute_section(document, "1")
        self.assertTrue(registered.completed, registered.diagnostics)
        self.assertEqual(len(stage.event_set), 1)
        self.assertEqual(stage.scene_event_queue, [])

        # The selected Unit's computed remainingTurn becomes a nonzero
        # timeTick. Native findNextActiveUnit sends GameStage.timeElapsed
        # before returning; the wrapper must collect and dispatch the event
        # without requiring an external manual collect/flush call.
        selection = runtime.find_next_active_unit()

        self.assertEqual(selection.active_unit, unit.name)
        self.assertGreater(selection.time_tick, 5.0)
        self.assertGreater(selection.stage_time, 5.0)
        self.assertIn("time_elapsed_scheduler_dispatch", runtime.state.flags)
        self.assertEqual(stage.event_set, [])
        self.assertEqual(stage.scene_event_queue, [])
        self.assertEqual(stage.stage_time, selection.stage_time)

        event_types = [event["type"] for event in runtime.state.scene_events]
        self.assertIn("game_stage_time_elapsed_completed", event_types)
        self.assertIn("time_elapsed_scene_events_flushed", event_types)
        self.assertLess(
            event_types.index("game_stage_time_elapsed_completed"),
            event_types.index("time_elapsed_scene_events_flushed"),
        )
        self.assertIn("event_dispatched", event_types)

        # The timer registration is removed once. A later scheduling pass
        # cannot dispatch the same #when again.
        stage.turn_finished_condition_signaled = True
        second = runtime.find_next_active_unit()
        self.assertEqual(second.active_unit, unit.name)
        self.assertEqual(
            sum(event.get("argument") == "2" for event in stage.event_set),
            0,
        )
        self.assertEqual(runtime.state.flags, {"time_elapsed_scheduler_dispatch"})

    def test_external_stage01_original_isn_and_map_drive_starting_unit_mobility(self):
        bundle_value = os.environ.get("EUSTRATH_ORIGINAL_ARCHIVE_ROOT")
        if not bundle_value:
            self.skipTest(
                "set EUSTRATH_ORIGINAL_ARCHIVE_ROOT to the extracted original Eustrath HD "
                "archive root containing Stage01.isn and Stage01.fd"
            )

        archive_root = Path(bundle_value)
        scenario_path = archive_root / "Stage01.isn"
        map_path = archive_root / "Stage01.fd"
        self.assertTrue(scenario_path.is_file(), scenario_path)
        self.assertTrue(map_path.is_file(), map_path)

        # Exercise the original encrypted scenario file directly. Do not load
        # Stage01.txt from the derived recovery bundle: the native game loads
        # .isn through the DES reader, so this test follows that same boundary.
        decoded_scenario = decrypt_scenario_bytes(scenario_path.read_bytes())
        scenario_text = decoded_scenario.decode("utf-8", errors="strict")
        document = parse_scenario(scenario_text, str(scenario_path))

        runtime = HeadlessScenarioRuntime(map_directory=archive_root)
        report = runtime.execute_section(document, "1")
        self.assertIsNone(report.stopped_at, report.stopped_at)
        self.assertEqual(report.diagnostics, [])

        stage = runtime.state.stage
        self.assertEqual(stage.stage_title, "An Encounter")
        self.assertEqual(stage.map_data_filename, "Stage01")
        self.assertEqual(len(stage.live_units), 8)
        self.assertEqual(len(stage.map_units), 8)
        self.assertEqual(len(runtime.state.pilots), 9)
        self.assertEqual(len(stage.event_set), 6)

        expected_positions = {
            "PyroKnight": Position(23, 10),
            "Scout-1": Position(22, 7),
            "Scout-2": Position(26, 13),
            "Scout-3": Position(20, 7),
            "Scout-4": Position(26, 11),
            "Defender": Position(18, 17),
            "Swordsman": Position(16, 15),
            "Huben Draknir": Position(11, 22),
        }
        self.assertEqual(set(stage.map_units), set(expected_positions))

        grid = parse_field_type_grid(
            map_path.read_text(encoding="utf-8"),
            str(map_path),
        )
        self.assertEqual((grid.width, grid.height), (30, 30))
        self.assertEqual(len(grid.field_types), 900)

        mobility_maps = {}
        for unit_name, expected_position in expected_positions.items():
            unit = runtime.state.units[unit_name]
            self.assertEqual(unit.cell_position, expected_position)
            self.assertFalse(unit.is_placeholder, unit_name)
            self.assertTrue(0 <= expected_position.x < grid.width, unit_name)
            self.assertTrue(0 <= expected_position.y < grid.height, unit_name)

            mobility_map = runtime.calculate_unit_mobility_map(
                unit_name,
                grid.field_types,
                grid.width,
                grid.height,
            )
            self.assertEqual(mobility_map.start, expected_position)
            self.assertEqual(len(mobility_map.cell_mobility), grid.width * grid.height)
            self.assertGreater(mobility_map.remaining_at(expected_position), 0)
            self.assertGreater(
                sum(value > 0 for value in mobility_map.cell_mobility),
                0,
            )
            mobility_maps[unit_name] = mobility_map

        self.assertEqual(set(mobility_maps), set(expected_positions))

        # MovePattern routing is not a general open-space pathfinder. Native
        # Map.placeAllUnits marks all Map.unitList cells occupied; moveAsMovePattern:
        # only expands through reachable orthogonal neighbours that are occupied.
        # With the exact original Stage01 opening formation, every NPC has four
        # empty cardinal neighbours, so the FIFO correctly contains only origin.
        map_positions = {
            runtime.state.units[name].cell_position for name in stage.map_units
        }
        npc_names = (
            "PyroKnight", "Scout-1", "Scout-2", "Scout-3",
            "Scout-4", "Defender", "Swordsman",
        )
        for unit_name in npc_names:
            stage.active_unit = unit_name
            unit = runtime.state.units[unit_name]
            origin = unit.cell_position
            self.assertIsInstance(origin, Position)
            cardinal_neighbours = (
                Position(origin.x + 1, origin.y),
                Position(origin.x, origin.y + 1),
                Position(origin.x - 1, origin.y),
                Position(origin.x, origin.y - 1),
            )
            self.assertFalse(
                any(position in map_positions for position in cardinal_neighbours),
                unit_name,
            )

            actor_map = build_native_ai_move_pattern_map(runtime.state, grid)
            selection = select_native_ai_move_pattern_target(
                runtime.state, grid, mobility_map=actor_map
            )
            self.assertIsNotNone(selection.selected_position, unit_name)
            route = route_native_ai_move_pattern(runtime.state, selection)
            self.assertEqual(route.queue_positions, (origin,), unit_name)
            self.assertEqual(route.selected_approach_position, origin, unit_name)
            self.assertIsNone(route.move_unit_requested_position, unit_name)
            self.assertIsNone(route.resolved_destination, unit_name)
            self.assertEqual(route.movement_waypoints, (), unit_name)

        # Native Pilot.initializeWithPilotId: starts a new Pilot in faction 1;
        # the two #join commands change Luke and Tiana to faction 0.
        scout_pilot = runtime.state.pilots[
            runtime.state.units["Scout-1"].pilot_name
        ]
        self.assertEqual(scout_pilot.faction, 1)
        self.assertEqual(runtime.state.pilots["Luke"].faction, 0)
        self.assertEqual(runtime.state.pilots["Tiana"].faction, 0)

        # First actual Stage01 destroyed event: killing Scout-1 should dispatch
        # section 2, whose first #if is false (Scout-1 is no longer live) and
        # whose #elseif remains true (PyroKnight is still live). The living
        # ally Luke must not incorrectly complete the stage.
        runtime.killed_unit("Scout-1")
        self.assertFalse(stage.is_game_over)
        first_flush = runtime.flush_scene_events(document)
        self.assertTrue(first_flush.completed, first_flush.diagnostics)
        self.assertEqual(len(first_flush.dispatched_events), 1)
        self.assertEqual(first_flush.dispatched_events[0]["action"], 0)
        self.assertEqual(first_flush.dispatched_events[0]["argument"], "2")
        self.assertEqual(len(first_flush.target_reports), 1)
        self.assertEqual(
            [record.command for record in first_flush.target_reports[0].executed],
            ["if", "elseif", "endif"],
        )
        self.assertFalse(stage.is_game_over)

        # The actual Stage01 $time(100) registration also passes through the
        # native timer collector and event dispatcher without synthetic data.
        runtime.collect_timeelapsed_events(100)
        timer_flush = runtime.flush_scene_events(document)
        self.assertTrue(timer_flush.completed, timer_flush.diagnostics)
        self.assertEqual(len(timer_flush.dispatched_events), 1)
        self.assertEqual(timer_flush.dispatched_events[0]["argument"], "7")
        self.assertEqual(len(timer_flush.target_reports), 1)

        # Stage01's final all-enemies callback should dispatch the real section
        # 100, but the original damage/combat sequence is deliberately not
        # simulated here. Establish only the native post-kill collections:
        # destroyed Units leave liveUnits and Map.unitList before collectDestroyed.
        for unit_name in (
            "PyroKnight", "Scout-2", "Scout-3", "Scout-4",
            "Defender", "Swordsman",
        ):
            runtime.killed_unit(unit_name)
            stage.map_units.remove(unit_name)
        stage.map_units.remove("Scout-1")

        final_flush = runtime.flush_scene_events(document)
        self.assertTrue(final_flush.completed, final_flush.diagnostics)
        self.assertEqual(len(final_flush.dispatched_events), 1)
        self.assertEqual(final_flush.dispatched_events[0]["argument"], "100")
        self.assertEqual(len(final_flush.target_reports), 1)
        final_section = final_flush.target_reports[0]
        self.assertTrue(final_section.completed, final_section.diagnostics)
        self.assertEqual(stage.next_scenario_name, "Stage02")
        self.assertIsNone(stage.ending_name)
        self.assertFalse(stage.is_game_over)
        self.assertEqual(stage.live_units, ["Huben Draknir"])
        self.assertEqual(stage.map_units, ["Huben Draknir"])
        self.assertEqual(runtime.state.units["Huben Draknir"].passenger_name, "Tiana")
        self.assertEqual(runtime.state.pilots["Tiana"].unit_name, "Huben Draknir")
        self.assertIn("Fire Ingot", stage.item_bag)
        self.assertIn("Water Ingot", stage.item_bag)
        self.assertIn("Air Ingot", stage.item_bag)
        self.assertIn("Earth Ingot", stage.item_bag)
        self.assertIn("Divine Ingot", stage.item_bag)

        transition = next(
            event for event in runtime.state.scene_events
            if event["type"] == "stage_transition_requested"
        )
        self.assertEqual(transition["stage_name"], "Stage02")
        self.assertFalse(transition["scenario_loaded"])
        self.assertTrue(
            any(event["type"] == "unit_move_processed" for event in runtime.state.scene_events)
        )
        self.assertTrue(
            any(event["type"] == "scene_visual_add_requested" for event in runtime.state.scene_events)
        )
        self.assertTrue(
            any(event["type"] == "scene_visual_remove_requested" for event in runtime.state.scene_events)
        )

    def test_set_movepattern_specificunit_accepts_multiword_original_unit_name(self):
        runtime = HeadlessScenarioRuntime()
        runtime.state.unit("Huben Draknir")
        source = """<begin 4>
#set $unit(Defender) $attr(attackpreference=allout) $attr(movepattern=specificunit Huben Draknir)
<end 4>
"""
        report = runtime.execute_section(parse_scenario(source, "specificunit-multiword.txt"), "4")

        self.assertIsNone(report.stopped_at)
        self.assertEqual(report.diagnostics, [])
        defender = runtime.state.units["Defender"]
        self.assertEqual(defender.attack_preference, 2)
        self.assertEqual(defender.move_pattern, 2)
        self.assertEqual(defender.target.kind, "unit")
        self.assertEqual(defender.target.unit_name, "Huben Draknir")

    def test_setup_commands_execute_verified_subset_without_faking_state(self):
        source = """<begin header>
#stage: Synthetic Opening
#mapimage: TestMap
#mapfield: TestMap
#bgm: 08
#win: Test win
#lose: Test lose
<end header>
<begin 1>
#join $pilot(Luke)
#mount $unit(Hero) $pilot(Luke)
#mount $unit(Scout-1) $pilot(Scout)
#mount $unit(Scout-2) $pilot(Scout)
#set $unit(Hero) $pos(11 22) $attr(ablevel=8) $attr(movepattern=specificregion 2 4 3 3) $item(Fire Jewel)
#appear $unit(Hero)
#appear $unit(Scout-1)
#appear $unit(Scout-2)
#ignite $unit(Hero)
#set $unit(Hero) $attr(will=10)
<end 1>
"""
        runtime = HeadlessScenarioRuntime()
        report = runtime.execute_section(parse_scenario(source, "fixture.txt"), "1")

        self.assertEqual(len(report.executed), 10)
        self.assertIsNone(report.stopped_at)
        self.assertEqual(report.diagnostics, [])

        stage = runtime.state.stage
        self.assertEqual(stage.stage_title, "Synthetic Opening")
        self.assertEqual(stage.map_data_filename, "TestMap")
        self.assertEqual(set(stage.live_units), {"Hero", "Scout-1", "Scout-2"})
        self.assertEqual(set(stage.map_units), {"Hero", "Scout-1", "Scout-2"})
        self.assertEqual(stage.off_stage_units, [])
        self.assertEqual(stage.ally_pilots, ["Luke"])
        self.assertEqual(stage.ally_units, ["Hero"])

        hero = runtime.state.units["Hero"]
        self.assertEqual(hero.pilot_name, "Luke")
        self.assertEqual(hero.cell_position, Position(11, 22))
        self.assertEqual(hero.stored_item, "Fire Jewel")
        self.assertEqual(hero.script_attributes, {
            "ablevel": "8",
            "movepattern": "specificregion 2 4 3 3",
            "will": "10",
        })
        self.assertTrue(hero.visible)
        self.assertEqual(hero.reset_invocations, 1)

        # createPilot: creates distinct pilot objects for repeated template
        # mounts; their display/template name remains "Scout".
        scout1_key = runtime.state.units["Scout-1"].pilot_name
        scout2_key = runtime.state.units["Scout-2"].pilot_name
        self.assertNotEqual(scout1_key, scout2_key)
        scout1 = runtime.state.pilots[scout1_key]
        scout2 = runtime.state.pilots[scout2_key]
        self.assertEqual((scout1.template_name, scout1.unit_name), ("Scout", "Scout-1"))
        self.assertEqual((scout2.template_name, scout2.unit_name), ("Scout", "Scout-2"))
        self.assertTrue(scout1.all_pp_used)
        self.assertTrue(scout2.all_pp_used)

    def test_mount_calls_fill_hp_and_energy_only_when_base_stats_are_known(self):
        state = RuntimeState()
        unit = state.unit("Hero")
        unit.base_stats.max_hp = 120
        unit.base_stats.max_energy = 60
        runtime = HeadlessScenarioRuntime(state)
        doc = parse_scenario("<begin 1>\n#mount $unit(Hero) $pilot(Luke)\n<end 1>\n")
        report = runtime.execute_section(doc, "1")
        self.assertEqual(report.stopped_at, None)
        self.assertEqual(unit.current_hp, 120)
        self.assertEqual(unit.current_energy, 60)

    def test_unknown_stats_remain_unknown_for_placeholders(self):
        runtime = HeadlessScenarioRuntime()
        doc = parse_scenario("<begin 1>\n#mount $unit(Hero) $pilot(Luke)\n<end 1>\n")
        runtime.execute_section(doc, "1")
        unit = runtime.state.units["Hero"]
        self.assertIsNone(unit.base_stats.max_hp)
        self.assertIsNone(unit.current_hp)
        self.assertIsNone(unit.base_stats.max_energy)
        self.assertIsNone(unit.current_energy)

    def test_duplicate_appear_is_reported_without_second_collection_insert(self):
        runtime = HeadlessScenarioRuntime()
        doc = parse_scenario("<begin 1>\n#appear $unit(Hero)\n#appear $unit(Hero)\n<end 1>\n")
        report = runtime.execute_section(doc, "1")
        self.assertEqual(len(report.executed), 1)
        self.assertIn("already in GameStage.liveUnits", report.diagnostics[0])
        self.assertEqual(runtime.state.stage.live_units, ["Hero"])
        self.assertEqual(runtime.state.stage.map_units, ["Hero"])

    def test_disappear_removes_unit_from_map_and_live_collections(self):
        runtime = HeadlessScenarioRuntime()
        doc = parse_scenario(
            "<begin 1>\n#appear $unit(Hero)\n#disappear $unit(Hero)\n<end 1>\n"
        )
        report = runtime.execute_section(doc, "1")
        self.assertIsNone(report.stopped_at)
        self.assertEqual(runtime.state.stage.live_units, [])
        self.assertEqual(runtime.state.stage.map_units, [])
        self.assertEqual(runtime.state.stage.off_stage_units, ["Hero"])
        self.assertFalse(runtime.state.units["Hero"].visible)
        self.assertEqual(
            [event["type"] for event in runtime.state.scene_events
             if event["type"].startswith("map_")],
            ["map_appear_requested", "map_disappear_requested"],
        )

    def test_ignite_records_effect_request_without_faking_animation(self):
        runtime = HeadlessScenarioRuntime()
        doc = parse_scenario("<begin 1>\n#mount $unit(Hero) $pilot(Luke)\n#ignite $unit(Hero)\n<end 1>\n")
        report = runtime.execute_section(doc, "1")
        self.assertIsNone(report.stopped_at)
        self.assertEqual([r.command for r in report.executed], ["mount", "ignite"])
        event = runtime.state.scene_events[-1]
        self.assertEqual(event["type"], "unit_ignite_requested")
        self.assertEqual(event["effect_id"], 19)
        self.assertFalse(event["native_execution_gate_simulated"])
        self.assertFalse(event["effect_rendered"])
        self.assertIsNone(runtime.state.units["Hero"].visible)
        self.assertEqual(report.executed[-1].status, "partial")

    def test_ignite_can_resolve_a_mounted_pilot_reference(self):
        runtime = HeadlessScenarioRuntime()
        doc = parse_scenario("<begin 1>\n#mount $unit(RobinUnit) $pilot(Robin)\n#ignite $pilot(Robin)\n<end 1>\n")
        report = runtime.execute_section(doc, "1")
        self.assertIsNone(report.stopped_at)
        self.assertEqual(runtime.state.scene_events[-1]["unit"], "RobinUnit")

    def test_when_registers_event_descriptor_but_does_not_evaluate_it(self):
        runtime = HeadlessScenarioRuntime()
        doc = parse_scenario("<begin 1>\n#when $unit(Hero) attacked $unit(Enemy), go 2\n<end 1>\n<begin 2>\n<end 2>\n")
        report = runtime.execute_section(doc, "1")
        self.assertIsNone(report.stopped_at)
        self.assertEqual(len(runtime.state.stage.event_set), 1)
        event = runtime.state.stage.event_set[0]
        self.assertEqual(event["predicate"], "attacked")
        self.assertEqual(event["target_section"], "2")
        self.assertFalse(event["condition_evaluated"])
        self.assertEqual(report.executed[0].status, "partial")

    def test_unknown_when_predicates_are_preserved_without_native_condition_ids(self):
        runtime = HeadlessScenarioRuntime()
        doc = parse_scenario(
            "<begin 1>\\n"
            "#when $unit(any-enemy) foughtwithdb $unit(Yudenthile), go 9\\n"
            "#when $unit(any-ally) isdestoryed, go 18\\n"
            "<end 1>\\n"
        )
        report = runtime.execute_section(doc, "1")
        self.assertIsNone(report.stopped_at)
        self.assertEqual(len(runtime.state.stage.event_set), 2)
        self.assertEqual(
            [event["predicate"] for event in runtime.state.stage.event_set],
            ["foughtwithdb", "isdestoryed"],
        )
        for event in runtime.state.stage.event_set:
            self.assertIsNone(event["condition_id"])
            self.assertIsNone(event["runtime_handler"])
            self.assertFalse(event["condition_evaluated"])
        self.assertTrue(all(record.status == "partial" for record in report.executed))

    def test_when_go_action_is_parsed_and_dispatched_to_target_section(self):
        source = "<begin 1>\n#when $unit(Hero) isdestroyed, go 2\n<end 1>\n<begin 2>\n#save $flag(target_ran)\n<end 2>\n"
        doc = parse_scenario(source, "flush-go.txt")
        runtime = HeadlessScenarioRuntime()
        runtime.state.units["Hero"] = runtime.state.unit("Hero")
        registration = runtime.execute_section(doc, "1")
        self.assertIsNone(registration.stopped_at)
        event = runtime.state.stage.event_set[0]
        self.assertEqual(event["action"], 0)
        self.assertEqual(event["argument"], "2")
        runtime.state.stage.scene_event_queue.append(event)
        flushed = runtime.flush_scene_events(doc)
        self.assertTrue(flushed.completed, flushed.diagnostics)
        self.assertEqual(len(flushed.dispatched_events), 1)
        self.assertEqual(flushed.dispatched_events[0]["action"], 0)
        self.assertEqual(len(flushed.target_reports), 1)
        self.assertIn("target_ran", runtime.state.flags)
        self.assertEqual(runtime.state.stage.event_set, [])

    def test_when_save_action_is_queued_and_sets_flag(self):
        doc = parse_scenario("<begin 1>\n#when $unit(Hero) isdestroyed, save $flag(triggered)\n<end 1>\n")
        runtime = HeadlessScenarioRuntime()
        runtime.state.units["Hero"] = runtime.state.unit("Hero")
        runtime.execute_section(doc, "1")
        event = runtime.state.stage.event_set[0]
        self.assertEqual(event["action"], 1)
        self.assertEqual(event["argument"], "triggered")
        runtime.state.stage.scene_event_queue.append(event)
        flushed = runtime.flush_scene_events(doc)
        self.assertTrue(flushed.completed, flushed.diagnostics)
        self.assertIn("triggered", runtime.state.flags)
        self.assertEqual(runtime.state.stage.event_set, [])

    def test_sys_preserveevent_keeps_registration_after_go_section(self):
        source = "<begin 1>\n#when $unit(Hero) isdestroyed, go 2\n<end 1>\n<begin 2>\n#save $flag(sys_preserveevent)\n#save $flag(branch_ran)\n<end 2>\n"
        doc = parse_scenario(source, "preserve-event.txt")
        runtime = HeadlessScenarioRuntime()
        runtime.state.units["Hero"] = runtime.state.unit("Hero")
        runtime.execute_section(doc, "1")
        event = runtime.state.stage.event_set[0]
        runtime.state.stage.scene_event_queue.append(event)
        flushed = runtime.flush_scene_events(doc)
        self.assertTrue(flushed.completed, flushed.diagnostics)
        self.assertIn("branch_ran", runtime.state.flags)
        self.assertIn("sys_preserveevent", runtime.state.flags)
        self.assertEqual(runtime.state.stage.event_set, [event])

    def test_sys_preserveevent_is_reset_before_the_next_event_dispatch(self):
        source = "<begin 1>\n#when $unit(Hero) attacked $unit(A), go 2\n#when $unit(Hero) attacked $unit(B), go 3\n<end 1>\n<begin 2>\n#save $flag(sys_preserveevent)\n#save $flag(first_branch)\n<end 2>\n<begin 3>\n#save $flag(second_branch)\n<end 3>\n"
        doc = parse_scenario(source, "preserve-reset.txt")
        runtime = HeadlessScenarioRuntime()
        runtime.state.units["Hero"] = runtime.state.unit("Hero")
        runtime.execute_section(doc, "1")
        first, second = runtime.state.stage.event_set
        runtime.state.stage.scene_event_queue.extend([first, second])
        flushed = runtime.flush_scene_events(doc)
        self.assertTrue(flushed.completed, flushed.diagnostics)
        self.assertIn("first_branch", runtime.state.flags)
        self.assertIn("second_branch", runtime.state.flags)
        self.assertNotIn("sys_preserveevent", runtime.state.flags)
        self.assertEqual(runtime.state.stage.event_set, [first])
    def test_resolved_movement_updates_waypoints_and_collects_final_position_at_finish_turn(self):
        source = (
            "<begin 1>\n"
            "#when $unit(Hero) moved $pos(1 0), save $flag(intermediate_seen)\n"
            "#when $unit(Hero) moved $pos(2 0), save $flag(final_seen)\n"
            "<end 1>\n"
        )
        doc = parse_scenario(source, "resolved-movement.txt")
        runtime = HeadlessScenarioRuntime()
        hero = runtime.state.unit("Hero")
        hero.cell_position = Position(0, 0)
        runtime.state.stage.live_units = ["Hero"]
        runtime.state.stage.map_units = ["Hero"]
        runtime.state.stage.active_unit = "Hero"

        registered = runtime.execute_section(doc, "1")
        self.assertIsNone(registered.stopped_at)
        self.assertEqual(len(runtime.state.stage.event_set), 2)

        applied = runtime.apply_resolved_movement_path("Hero", [(1, 0), Position(2, 0)])
        self.assertEqual(applied, [Position(1, 0), Position(2, 0)])
        self.assertEqual(hero.cell_position, Position(2, 0))
        # Position setters run for each route cell, but visual animation is external.
        position_updates = [
            event for event in runtime.state.scene_events
            if event.get("type") == "unit_position_updated"
        ]
        self.assertEqual([event["position"] for event in position_updates], [
            {"x": 1, "y": 0}, {"x": 2, "y": 0},
        ])
        self.assertTrue(all(not event["visual_animation_simulated"] for event in position_updates))
        self.assertEqual(runtime.state.stage.scene_event_queue, [])

        # finishTurn supplies the active Unit's final cellPosition to the moved collector.
        matches = runtime.collect_moved_events_for_active_unit()
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0]["object"], {"kind": "pos", "value": "2 0"})
        self.assertEqual(runtime.state.stage.scene_event_queue, matches)

        flushed = runtime.flush_scene_events(doc)
        self.assertTrue(flushed.completed, flushed.diagnostics)
        self.assertIn("final_seen", runtime.state.flags)
        self.assertNotIn("intermediate_seen", runtime.state.flags)

    def test_native_backpointer_grid_decodes_and_applies_route(self):
        runtime = HeadlessScenarioRuntime()
        hero = runtime.state.unit("Hero")
        hero.cell_position = Position(0, 1)
        runtime.state.stage.live_units = ["Hero"]
        runtime.state.stage.map_units = ["Hero"]

        grid = bytearray(4 * 3)
        grid[1 * 4 + 0] = 1
        grid[1 * 4 + 1] = 2
        grid[1 * 4 + 2] = 2
        grid[2 * 4 + 2] = 3

        applied = runtime.apply_backpointer_movement_path(
            "Hero", grid, 4, 3, Position(2, 2)
        )
        self.assertEqual(applied, [
            Position(1, 1), Position(2, 1), Position(2, 2),
        ])
        self.assertEqual(hero.cell_position, Position(2, 2))

    def test_calculated_mobility_map_uses_all_current_map_units_as_occupants(self):
        runtime = HeadlessScenarioRuntime()
        hero = runtime.state.unit("Hero")
        enemy = runtime.state.unit("Enemy")
        hero.cell_position = Position(0, 0)
        enemy.cell_position = Position(1, 0)
        runtime.state.stage.map_units = ["Hero", "Enemy"]
        # Both units are map members; liveUnits is not the native movement gate.
        runtime.state.stage.live_units = []

        result = runtime.calculate_unit_mobility_map(
            "Hero", [1, 1, 1], 3, 1, mobility=4, movement_type=0
        )
        self.assertEqual(result.remaining_at((0, 0)), 5)
        self.assertEqual(result.remaining_at((1, 0)), 0)
        self.assertEqual(result.remaining_at((2, 0)), 0)

    def test_calculated_mobility_map_fails_closed_for_unknown_map_unit_position(self):
        runtime = HeadlessScenarioRuntime()
        hero = runtime.state.unit("Hero")
        enemy = runtime.state.unit("Enemy")
        hero.cell_position = Position(0, 0)
        runtime.state.stage.map_units = ["Hero", "Enemy"]
        with self.assertRaisesRegex(ValueError, "no cellPosition"):
            runtime.calculate_unit_mobility_map(
                "Hero", [1, 1], 2, 1, mobility=2, movement_type=0
            )

    def test_apply_mobility_map_path_requires_reachable_destination(self):
        runtime = HeadlessScenarioRuntime()
        hero = runtime.state.unit("Hero")
        hero.cell_position = Position(0, 0)
        runtime.state.stage.map_units = ["Hero"]
        mobility = runtime.calculate_unit_mobility_map(
            "Hero", [1, 1, 1], 3, 1, mobility=1, movement_type=0
        )
        blocked = runtime.apply_mobility_map_path("Hero", mobility, (2, 0))
        self.assertEqual(blocked, [])
        moved = runtime.apply_mobility_map_path("Hero", mobility, (1, 0))
        self.assertEqual(moved, [Position(1, 0)])
        self.assertEqual(hero.cell_position, Position(1, 0))
        with self.assertRaisesRegex(ValueError, "different starting cell"):
            runtime.apply_mobility_map_path("Hero", mobility, (2, 0))

    def test_mobility_map_derives_unit_info_stats_when_inputs_are_omitted(self):
        runtime = HeadlessScenarioRuntime()
        hero = runtime.state.unit("Huben Draknir")
        hero.cell_position = Position(0, 0)
        runtime.state.stage.map_units = [hero.name]

        result = runtime.calculate_unit_mobility_map(
            hero.name, [1, 1, 1], 3, 1
        )
        self.assertEqual(result.cell_mobility, (7, 6, 5))
        self.assertEqual(hero.base_stats.mobility, 6)
        self.assertEqual(hero.base_movement_type, 0)

    def test_mobility_map_uses_pilot_pp_mobility_and_equipment_fly_mode(self):
        runtime = HeadlessScenarioRuntime()
        hero = runtime.state.unit("Huben Draknir")
        pilot = runtime.state.pilot("Luke")
        hero.cell_position = Position(0, 0)
        hero.pilot_name = pilot.name
        runtime.state.stage.map_units = [hero.name]
        levels = [0] * 15
        flags = [0] * 15
        levels[10] = 2
        flags[10] = 1
        pilot.pp_levels = tuple(levels)
        pilot.pp_flags = tuple(flags)
        pilot.all_pp_used = False
        hero.equipped_item = "Celestial Wing"

        # Mobility includes pilot PP ability 10; movementType comes from
        # equipment ability 4. Cliff costs 128 for Walk/Hover but 1 for Fly.
        result = runtime.calculate_unit_mobility_map(
            hero.name, [1, 29], 2, 1
        )
        self.assertEqual(result.remaining_at((1, 0)), 8)

    def test_equipped_item_with_unknown_native_mobility_bonus_fails_closed(self):
        runtime = HeadlessScenarioRuntime()
        hero = runtime.state.unit("Huben Draknir")
        hero.cell_position = Position(0, 0)
        hero.equipped_item = "Unknown Equipment"
        runtime.state.stage.map_units = [hero.name]
        with self.assertRaisesRegex(ValueError, "does not match the decoded native item table"):
            runtime.calculate_unit_mobility_map(
                hero.name, [1, 1], 2, 1
            )

    def test_appear_mirrors_native_pilot_all_pp_used_array_changes(self):
        runtime = HeadlessScenarioRuntime()
        pilot = runtime.state.pilot("Luke")
        pilot.pp_levels = tuple([9] + [4] * 14)
        pilot.pp_flags = (1,) * 15
        doc = parse_scenario(
            "<begin 1>\n#join $pilot(Luke)\n#mount $unit(Hero) $pilot(Luke)\n#appear $unit(Hero)\n<end 1>\n"
        )
        report = runtime.execute_section(doc, "1")
        self.assertIsNone(report.stopped_at)
        self.assertTrue(pilot.all_pp_used)
        self.assertEqual(pilot.pp_levels[0], 0)
        self.assertEqual(pilot.pp_levels[10], 4)
        self.assertEqual(pilot.pp_flags[0], 1)
        self.assertEqual(pilot.pp_flags[1:], (0,) * 14)

    def test_mount_seeds_exact_native_unit_info_before_refilling_hp(self):
        runtime = HeadlessScenarioRuntime()
        doc = parse_scenario(
            "<begin 1>\n#mount $unit(Huben Draknir) $pilot(Luke)\n<end 1>\n"
        )
        report = runtime.execute_section(doc, "1")
        self.assertIsNone(report.stopped_at)
        unit = runtime.state.units["Huben Draknir"]
        self.assertEqual(unit.base_stats.max_hp, 2300)
        self.assertEqual(unit.current_hp, 2300)
        self.assertEqual(unit.base_stats.mobility, 6)
        self.assertEqual(unit.base_movement_type, 0)
        self.assertEqual(unit.upgrades.mobility, 0)

    def test_resolved_movement_is_ignored_for_units_outside_map_unit_list(self):
        runtime = HeadlessScenarioRuntime()
        hero = runtime.state.unit("Hero")
        hero.cell_position = Position(0, 0)
        runtime.state.stage.live_units = ["Hero"]
        # Native movement wrapper checks Map.includesUnit:, not liveUnits.
        self.assertEqual(runtime.apply_resolved_movement_path("Hero", [(1, 1)]), [])
        self.assertEqual(hero.cell_position, Position(0, 0))
        self.assertEqual(runtime.state.scene_events, [])

    def test_process_kill_uses_native_event_order_and_updates_unit_collections(self):
        source = "<begin 1>\n#when $unit(Enemy) killing $unit(Hero), save $flag(killing_seen)\n#when $unit(Enemy) killed $unit(Hero), save $flag(killed_seen)\n#when $unit(Enemy) isdestroyed, save $flag(destroyed_seen)\n<end 1>\n"
        doc = parse_scenario(source, "process-kill.txt")
        runtime = HeadlessScenarioRuntime()
        runtime.state.unit("Hero")
        runtime.state.unit("Enemy")
        runtime.state.stage.live_units = ["Hero", "Enemy"]
        registration = runtime.execute_section(doc, "1")
        self.assertIsNone(registration.stopped_at)

        killed = runtime.process_kill_with_subject_object(doc, "Hero", "Enemy")
        self.assertTrue(killed.completed, killed.pre_kill_flush.diagnostics)
        self.assertIn("killing_seen", runtime.state.flags)
        self.assertNotIn("killed_seen", runtime.state.flags)
        self.assertEqual(runtime.state.stage.destroyed_units, ["Enemy"])
        self.assertEqual(runtime.state.stage.live_units, ["Hero"])
        self.assertEqual([event["predicate"] for event in runtime.state.stage.scene_event_queue], ["killed"])
        self.assertEqual([event["predicate"] for event in runtime.state.scene_events if event.get("type") == "event_matched"], ["killing", "killed"])
        self.assertEqual([event["unit"] for event in runtime.state.scene_events if event.get("type") == "native_effect_requested"], ["Enemy"])

        post_kill_flush = runtime.flush_scene_events(doc)
        self.assertTrue(post_kill_flush.completed, post_kill_flush.diagnostics)
        self.assertIn("killed_seen", runtime.state.flags)
        self.assertIn("destroyed_seen", runtime.state.flags)
        self.assertEqual(runtime.state.stage.event_set, [])
    def test_stage_over_clears_scene_event_queue_without_dispatch(self):
        doc = parse_scenario("<begin 1>\n<end 1>\n")
        runtime = HeadlessScenarioRuntime()
        event = {"source_line": 1, "action": 1, "argument": "should_not_be_set"}
        runtime.state.stage.event_set.append(event)
        runtime.state.stage.scene_event_queue.append(event)
        runtime.state.stage.stop_command = 1
        flushed = runtime.flush_scene_events(doc)
        self.assertEqual(flushed.stopped_reason, "stage_over")
        self.assertEqual(flushed.dispatched_events, [])
        self.assertEqual(runtime.state.stage.scene_event_queue, [])
        self.assertNotIn("should_not_be_set", runtime.state.flags)

    def test_flag_save_and_delete_commands_mutate_stage_flag_set(self):
        doc = parse_scenario("<begin 1>\n#save $flag(alpha)\n#delete $flag(alpha)\n<end 1>\n")
        runtime = HeadlessScenarioRuntime()
        report = runtime.execute_section(doc, "1")
        self.assertIsNone(report.stopped_at)
        self.assertEqual(runtime.state.flags, set())
        self.assertEqual([record.command for record in report.executed], ["save", "delete"])
    def test_when_go_action_is_dispatched_to_target_section(self):
        source = "<begin 1>\n#when $unit(Hero) isdestroyed, go 2\n<end 1>\n<begin 2>\n#save $flag(target_ran)\n<end 2>\n"
        doc = parse_scenario(source, "flush-go.txt")
        runtime = HeadlessScenarioRuntime()
        runtime.state.units["Hero"] = runtime.state.unit("Hero")
        runtime.execute_section(doc, "1")
        event = runtime.state.stage.event_set[0]
        self.assertEqual(event["action"], 0)
        self.assertEqual(event["argument"], "2")
        runtime.state.stage.scene_event_queue.append(event)
        flushed = runtime.flush_scene_events(doc)
        self.assertTrue(flushed.completed, flushed.diagnostics)
        self.assertEqual(len(flushed.dispatched_events), 1)
        self.assertEqual(len(flushed.target_reports), 1)
        self.assertIn("target_ran", runtime.state.flags)
        self.assertEqual(runtime.state.stage.event_set, [])

    def test_when_save_action_sets_flag(self):
        doc = parse_scenario("<begin 1>\n#when $unit(Hero) isdestroyed, save $flag(triggered)\n<end 1>\n")
        runtime = HeadlessScenarioRuntime()
        runtime.state.units["Hero"] = runtime.state.unit("Hero")
        runtime.execute_section(doc, "1")
        event = runtime.state.stage.event_set[0]
        self.assertEqual(event["action"], 1)
        self.assertEqual(event["argument"], "triggered")
        runtime.state.stage.scene_event_queue.append(event)
        flushed = runtime.flush_scene_events(doc)
        self.assertTrue(flushed.completed, flushed.diagnostics)
        self.assertIn("triggered", runtime.state.flags)
        self.assertEqual(runtime.state.stage.event_set, [])

    def test_set_maxhp_uses_pilot_level_and_updates_upgrade_record(self):
        runtime = HeadlessScenarioRuntime()
        doc = parse_scenario(
            "<begin 1>\n"
            "#mount $unit(Tianerx) $pilot(Luke)\n"
            "#set $unit(Tianerx) $attr(ablevel=8) $attr(maxhp=100)\n"
            "<end 1>\n"
        )
        report = runtime.execute_section(doc, "1")
        self.assertIsNone(report.stopped_at)
        self.assertEqual(report.diagnostics, [])
        unit = runtime.state.units["Tianerx"]
        self.assertEqual(unit.base_stats.max_hp, 2100)
        self.assertEqual(unit.upgrades.max_hp, 100)
        self.assertEqual(unit.current_hp, 2280)

    def test_upgrade_command_advances_to_adjacent_unitinfo_record(self):
        runtime = HeadlessScenarioRuntime()
        doc = parse_scenario(
            "<begin 1>\n"
            "#mount $unit(Tianerx) $pilot(Luke)\n"
            "#upgrade $unit(Tianerx)\n"
            "<end 1>\n"
        )
        report = runtime.execute_section(doc, "1")
        self.assertIsNone(report.stopped_at)
        self.assertEqual(report.diagnostics, [])
        unit = runtime.state.units["Tianerx"]
        self.assertEqual(unit.name, "Tianerx")
        self.assertEqual(unit.model_name, "Super Tianerx")
        self.assertEqual(unit.unit_info_name, "Super Tianerx")
        self.assertEqual(unit.unit_info_index, 1)
        self.assertEqual(unit.base_stats.max_hp, 3200)
        self.assertEqual(unit.base_movement_type, 2)
        self.assertEqual(unit.power_up, 2)
        self.assertEqual(report.executed[-1].status, "partial")

    def test_enhance_command_transforms_tianerx_and_decrements_known_weapon_count(self):
        runtime = HeadlessScenarioRuntime()
        runtime.state.unit("Tianerx").num_weapons = 6
        doc = parse_scenario(
            "<begin 1>\n"
            "#mount $unit(Tianerx) $pilot(Luke)\n"
            "#enhance $unit(Tianerx)\n"
            "<end 1>\n"
        )
        report = runtime.execute_section(doc, "1")
        self.assertIsNone(report.stopped_at)
        transformed = runtime.state.units["Tianerx"]
        self.assertEqual(transformed.model_name, "Super Tianerx")
        self.assertEqual(transformed.power_up, 1)
        self.assertEqual(transformed.num_weapons, 5)

    def test_optimus_applies_special_unitinfo_six_weapon_table_and_ammo(self):
        runtime = HeadlessScenarioRuntime()
        doc = parse_scenario(
            "<begin 1>\n"
            "#mount $unit(Tianerx) $pilot(Tiana)\n"
            "#optimus $unit(Tianerx)\n"
            "<end 1>\n"
        )
        report = runtime.execute_section(doc, "1")
        self.assertIsNone(report.stopped_at)
        self.assertEqual(report.diagnostics, [])
        unit = runtime.state.units["Tianerx"]
        self.assertEqual(unit.name, "Tianerx")
        self.assertEqual(unit.model_name, "Tianerx Optimus")
        self.assertEqual(unit.unit_info_name, "Tianerx Optimus")
        self.assertEqual(unit.unit_info_index, 43)
        self.assertEqual(
            (
                unit.base_stats.max_hp, unit.base_stats.max_energy, unit.base_stats.armor,
                unit.base_stats.barrier, unit.base_stats.power, unit.base_stats.mobility,
                unit.base_movement_type,
            ),
            (7000, 300, 150, 700, 40, 9, 2),
        )
        self.assertEqual(unit.power_up, 3)
        self.assertEqual(unit.num_weapons, 6)
        self.assertEqual(unit.weapon_info_set, "tianerx_optimus")
        self.assertEqual(unit.ammo, (-1, -1, -1, -1, -1, -1))
        event = next(e for e in runtime.state.scene_events if e.get("type") == "unit_optimus_applied")
        self.assertEqual(event["from_unit_id"], 0)
        self.assertEqual(event["to_unit_id"], 1)

    def test_optimus_accepts_upgraded_tianerx_but_rejects_other_unit_ids(self):
        runtime = HeadlessScenarioRuntime()
        doc = parse_scenario(
            "<begin 1>\n"
            "#mount $unit(Tianerx) $pilot(Tiana)\n"
            "#upgrade $unit(Tianerx)\n"
            "#optimus $unit(Tianerx)\n"
            "#mount $unit(Huben Draknir) $pilot(Luke)\n"
            "#optimus $unit(Huben Draknir)\n"
            "<end 1>\n"
        )
        report = runtime.execute_section(doc, "1")
        self.assertIsNone(report.stopped_at)
        self.assertEqual(report.diagnostics, [])
        tianerx = runtime.state.units["Tianerx"]
        self.assertEqual(tianerx.model_name, "Tianerx Optimus")
        self.assertEqual(tianerx.power_up, 3)
        huben = runtime.state.units["Huben Draknir"]
        self.assertEqual(huben.model_name, "Huben Draknir")
        self.assertEqual(huben.power_up, 0)
        optimus_events = [
            event for event in runtime.state.scene_events
            if event.get("type") == "unit_optimus_applied"
        ]
        self.assertEqual(len(optimus_events), 1)

    def test_upgrade_transforms_all_three_native_eligible_unitinfo_ids(self):
        for unit_name, expected_model, expected_index in (
            ("Tianerx", "Super Tianerx", 1),
            ("Huben Draknir", "Super Huben Draknir", 3),
            ("Legnus", "Legnus Optimus", 13),
        ):
            with self.subTest(unit=unit_name):
                runtime = HeadlessScenarioRuntime()
                doc = parse_scenario(
                    "<begin 1>\n"
                    f"#mount $unit({unit_name}) $pilot(Luke)\n"
                    f"#upgrade $unit({unit_name})\n"
                    "<end 1>\n"
                )
                report = runtime.execute_section(doc, "1")
                self.assertIsNone(report.stopped_at)
                self.assertEqual(report.diagnostics, [])
                unit = runtime.state.units[unit_name]
                self.assertEqual(unit.model_name, expected_model)
                self.assertEqual(unit.unit_info_index, expected_index)
                self.assertEqual(unit.power_up, 2)

    def test_upgrade_rejects_non_native_id_and_repeat_without_stopping_section(self):
        runtime = HeadlessScenarioRuntime()
        doc = parse_scenario(
            "<begin 1>\n"
            "#mount $unit(Scout-1) $pilot(Scout)\n"
            "#upgrade $unit(Scout-1)\n"
            "#mount $unit(Tianerx) $pilot(Luke)\n"
            "#upgrade $unit(Tianerx)\n"
            "#upgrade $unit(Tianerx)\n"
            "<end 1>\n"
        )
        report = runtime.execute_section(doc, "1")
        self.assertIsNone(report.stopped_at)
        self.assertEqual(report.diagnostics, [])
        self.assertEqual(runtime.state.units["Scout-1"].model_name, "Scout")
        self.assertEqual(runtime.state.units["Tianerx"].model_name, "Super Tianerx")
        self.assertEqual(runtime.state.units["Tianerx"].power_up, 2)
        self.assertEqual(
            [event["type"] for event in runtime.state.scene_events if event.get("type") == "unit_model_transformed"],
            ["unit_model_transformed"],
        )

    def test_move_to_position_uses_native_map_path_and_updates_logical_cell_positions(self):
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, "StageTest.fd").write_text(
                ("pl pl pl pl pl pl pl\n" * 5), encoding="utf-8"
            )
            runtime = HeadlessScenarioRuntime(map_directory=Path(directory))
            doc = parse_scenario(
                "<begin header>\n#mapfield: StageTest\n<end header>\n"
                "<begin 1>\n"
                "#set $unit(Tianerx) $pos(1 2)\n"
                "#appear $unit(Tianerx)\n"
                "#move $unit(Tianerx) $pos(5 2)\n"
                "<end 1>\n",
                "move-position.txt",
            )
            report = runtime.execute_section(doc, "1")

        self.assertIsNone(report.stopped_at)
        self.assertEqual(report.diagnostics, [])
        self.assertEqual(runtime.state.units["Tianerx"].cell_position, Position(5, 2))
        move_record = next(
            event for event in runtime.state.scene_events
            if event.get("type") == "unit_move_processed"
        )
        self.assertEqual(move_record["method"], "GameStage.unit:moveToCell:")
        self.assertEqual(move_record["requested_cell"], {"x": 5, "y": 2})
        self.assertEqual(move_record["resolved_empty_cell"], {"x": 5, "y": 2})
        self.assertTrue(move_record["movement_applied"])
        self.assertFalse(move_record["visual_animation_simulated"])
        move_execution = next(record for record in report.executed if record.command == "move")
        self.assertEqual(move_execution.status, "partial")

    def test_move_to_unit_resolves_first_native_empty_cell_near_target(self):
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, "StageTest.fd").write_text(
                ("pl pl pl pl pl pl pl\n" * 5), encoding="utf-8"
            )
            runtime = HeadlessScenarioRuntime(map_directory=Path(directory))
            doc = parse_scenario(
                "<begin header>\n#mapfield: StageTest\n<end header>\n"
                "<begin 1>\n"
                "#set $unit(Tianerx) $pos(1 2)\n"
                "#set $unit(Huben Draknir) $pos(4 2)\n"
                "#appear $unit(Tianerx)\n"
                "#appear $unit(Huben Draknir)\n"
                "#move $unit(Tianerx) $unit(Huben Draknir)\n"
                "<end 1>\n",
                "move-unit.txt",
            )
            report = runtime.execute_section(doc, "1")

        self.assertIsNone(report.stopped_at)
        self.assertEqual(report.diagnostics, [])
        # The target cell is occupied, so Map.emptyCellNearCell: chooses the
        # first empty radius-1 candidate (top, then right, bottom, left).
        self.assertEqual(runtime.state.units["Tianerx"].cell_position, Position(4, 1))
        move_record = next(
            event for event in runtime.state.scene_events
            if event.get("type") == "unit_move_processed"
        )
        self.assertEqual(move_record["method"], "GameStage.unit:moveToUnit:")
        self.assertEqual(move_record["requested_cell"], {"x": 4, "y": 2})
        self.assertEqual(move_record["resolved_empty_cell"], {"x": 4, "y": 1})
        self.assertTrue(move_record["movement_applied"])

    def test_move_obeys_native_map_unit_list_gate_before_loading_map_data(self):
        runtime = HeadlessScenarioRuntime()
        unit = runtime.state.unit("Tianerx")
        unit.cell_position = Position(1, 1)
        runtime.state.stage.live_units.append("Tianerx")
        doc = parse_scenario(
            "<begin header>\n#mapfield: MissingMap\n<end header>\n"
            "<begin 1>\n#move $unit(Tianerx) $pos(3 3)\n<end 1>\n",
            "move-map-gate.txt",
        )
        report = runtime.execute_section(doc, "1")

        self.assertIsNone(report.stopped_at)
        self.assertEqual(report.diagnostics, [])
        self.assertEqual(unit.cell_position, Position(1, 1))
        ignored = next(
            event for event in runtime.state.scene_events
            if event.get("type") == "unit_move_ignored"
        )
        self.assertTrue(ignored["native_map_membership_gate"])

    def test_outburst_applies_native_logical_effect_and_pilot_state(self):
        runtime = HeadlessScenarioRuntime()
        doc = parse_scenario(
            "<begin 1>\n"
            "#mount $unit(Tianerx) $pilot(Luke)\n"
            "#appear $unit(Tianerx)\n"
            "#outburst $unit(Tianerx)\n"
            "<end 1>\n",
            "outburst.txt",
        )
        report = runtime.execute_section(doc, "1")

        self.assertIsNone(report.stopped_at)
        self.assertEqual(report.diagnostics, [])
        unit = runtime.state.units["Tianerx"]
        pilot = runtime.state.pilots["Luke"]
        self.assertTrue(unit.visible)
        self.assertTrue(pilot.outburst)
        request = next(
            event for event in runtime.state.scene_events
            if event.get("type") == "unit_outburst_requested"
        )
        self.assertEqual(request["effect_id"], 20)
        self.assertTrue(request["pilot_outburst_set"])
        self.assertFalse(request["effect_rendered"])
        self.assertEqual(next(r for r in report.executed if r.command == "outburst").status, "partial")

    def test_outburst_is_ignored_when_unit_is_not_in_native_map_list(self):
        runtime = HeadlessScenarioRuntime()
        unit = runtime.state.unit("Tianerx")
        unit.visible = False
        pilot = runtime.state.pilot("Luke")
        unit.pilot_name = pilot.name
        doc = parse_scenario(
            "<begin 1>\n#outburst $unit(Tianerx)\n<end 1>\n",
            "outburst-map-gate.txt",
        )
        report = runtime.execute_section(doc, "1")

        self.assertIsNone(report.stopped_at)
        self.assertEqual(report.diagnostics, [])
        self.assertFalse(unit.visible)
        self.assertIsNone(pilot.outburst)
        ignored = next(
            event for event in runtime.state.scene_events
            if event.get("type") == "unit_outburst_ignored"
        )
        self.assertTrue(ignored["native_map_membership_gate"])

    def test_outburst_without_pilot_still_makes_unit_visible_and_requests_effect(self):
        runtime = HeadlessScenarioRuntime()
        doc = parse_scenario(
            "<begin 1>\n"
            "#set $unit(Tianerx) $pos(1 1)\n"
            "#appear $unit(Tianerx)\n"
            "#outburst $unit(Tianerx)\n"
            "<end 1>\n",
            "outburst-unpiloted.txt",
        )
        report = runtime.execute_section(doc, "1")

        self.assertIsNone(report.stopped_at)
        self.assertEqual(report.diagnostics, [])
        unit = runtime.state.units["Tianerx"]
        self.assertTrue(unit.visible)
        request = next(
            event for event in runtime.state.scene_events
            if event.get("type") == "unit_outburst_requested"
        )
        self.assertIsNone(request["pilot"])
        self.assertFalse(request["pilot_outburst_set"])

    def test_dismount_clears_main_pilot_reciprocal_unit_links(self):
        runtime = HeadlessScenarioRuntime()
        doc = parse_scenario(
            "<begin 1>\n"
            "#mount $unit(Tianerx) $pilot(Luke)\n"
            "#dismount $pilot(Luke)\n"
            "<end 1>\n",
            "dismount-main-pilot.txt",
        )
        report = runtime.execute_section(doc, "1")

        self.assertIsNone(report.stopped_at)
        self.assertEqual(report.diagnostics, [])
        self.assertIsNone(runtime.state.pilots["Luke"].unit_name)
        self.assertIsNone(runtime.state.units["Tianerx"].pilot_name)
        self.assertTrue(any(
            event.get("type") == "pilot_dismounted"
            and event.get("detached_from") == "pilot"
            for event in runtime.state.scene_events
        ))

    def test_dismount_clears_passenger_reciprocal_unit_links(self):
        runtime = HeadlessScenarioRuntime()
        pilot = runtime.state.pilot("Luke")
        unit = runtime.state.unit("Tianerx")
        pilot.unit_name = unit.name
        unit.passenger_name = pilot.name
        doc = parse_scenario(
            "<begin 1>\n#dismount $pilot(Luke)\n<end 1>\n",
            "dismount-passenger.txt",
        )
        report = runtime.execute_section(doc, "1")

        self.assertIsNone(report.stopped_at)
        self.assertEqual(report.diagnostics, [])
        self.assertIsNone(pilot.unit_name)
        self.assertIsNone(unit.passenger_name)

    def test_resurrect_moves_destroyed_unit_to_off_stage_until_appear(self):
        runtime = HeadlessScenarioRuntime()
        unit = runtime.state.unit("Tianerx")
        runtime.state.stage.destroyed_units.append(unit.name)
        doc = parse_scenario(
            "<begin 1>\n#resurrect $unit(Tianerx)\n<end 1>\n",
            "resurrect.txt",
        )
        report = runtime.execute_section(doc, "1")

        self.assertIsNone(report.stopped_at)
        self.assertEqual(report.diagnostics, [])
        self.assertEqual(runtime.state.stage.destroyed_units, [])
        self.assertEqual(runtime.state.stage.off_stage_units, ["Tianerx"])
        self.assertEqual(runtime.state.stage.live_units, [])
        self.assertEqual(runtime.state.stage.map_units, [])
        self.assertTrue(any(
            event.get("type") == "unit_resurrected"
            and event.get("added_to_off_stage_units") is True
            and event.get("live_units_changed") is False
            and event.get("map_unit_list_changed") is False
            for event in runtime.state.scene_events
        ))

    def test_resurrected_unit_enters_live_and_map_collections_only_after_appear(self):
        runtime = HeadlessScenarioRuntime()
        unit = runtime.state.unit("Tianerx")
        runtime.state.stage.destroyed_units.append(unit.name)
        doc = parse_scenario(
            "<begin 1>\n"
            "#resurrect $unit(Tianerx)\n"
            "#appear $unit(Tianerx)\n"
            "<end 1>\n",
            "resurrect-then-appear.txt",
        )
        report = runtime.execute_section(doc, "1")

        self.assertIsNone(report.stopped_at)
        self.assertEqual(report.diagnostics, [])
        self.assertEqual(runtime.state.stage.destroyed_units, [])
        self.assertEqual(runtime.state.stage.off_stage_units, [])
        self.assertEqual(runtime.state.stage.live_units, ["Tianerx"])
        self.assertEqual(runtime.state.stage.map_units, ["Tianerx"])

    def test_resurrect_is_ignored_when_unit_is_not_in_destroyed_collection(self):
        runtime = HeadlessScenarioRuntime()
        runtime.state.unit("Tianerx")
        doc = parse_scenario(
            "<begin 1>\n#resurrect $unit(Tianerx)\n<end 1>\n",
            "resurrect-not-destroyed.txt",
        )
        report = runtime.execute_section(doc, "1")

        self.assertIsNone(report.stopped_at)
        self.assertEqual(report.diagnostics, [])
        self.assertEqual(runtime.state.stage.live_units, [])
        ignored = next(
            event for event in runtime.state.scene_events
            if event.get("type") == "unit_resurrect_ignored"
        )
        self.assertEqual(ignored["reason"], "unit is not in destroyedUnits")

    def test_board_sets_passenger_links_and_joins_ally_when_host_pilot_is_ally(self):
        runtime = HeadlessScenarioRuntime()
        doc = parse_scenario(
            "<begin 1>\n"
            "#join $pilot(Luke)\n"
            "#mount $unit(Tianerx) $pilot(Luke)\n"
            "#board $unit(Tianerx) $pilot(Evelin)\n"
            "<end 1>\n",
            "board-ally-host.txt",
        )
        report = runtime.execute_section(doc, "1")

        self.assertIsNone(report.stopped_at)
        self.assertEqual(report.diagnostics, [])
        self.assertEqual(runtime.state.units["Tianerx"].passenger_name, "Evelin")
        self.assertEqual(runtime.state.pilots["Evelin"].unit_name, "Tianerx")
        self.assertIn("Evelin", runtime.state.stage.ally_pilots)

    def test_board_replaces_existing_passenger_and_detaches_old_passenger(self):
        runtime = HeadlessScenarioRuntime()
        host = runtime.state.unit("Tianerx")
        first = runtime.state.pilot("Evelin")
        second = runtime.state.pilot("Luke")
        host.passenger_name = first.name
        first.unit_name = host.name
        doc = parse_scenario(
            "<begin 1>\n#board $unit(Tianerx) $pilot(Luke)\n<end 1>\n",
            "board-replace-passenger.txt",
        )
        report = runtime.execute_section(doc, "1")

        self.assertIsNone(report.stopped_at)
        self.assertEqual(report.diagnostics, [])
        self.assertEqual(host.passenger_name, "Luke")
        self.assertIsNone(first.unit_name)
        self.assertEqual(second.unit_name, "Tianerx")

    def test_board_moves_passenger_from_previous_host(self):
        runtime = HeadlessScenarioRuntime()
        first_host = runtime.state.unit("Tianerx")
        second_host = runtime.state.unit("Huben Draknir")
        pilot = runtime.state.pilot("Evelin")
        first_host.passenger_name = pilot.name
        pilot.unit_name = first_host.name
        doc = parse_scenario(
            "<begin 1>\n#board $unit(Huben Draknir) $pilot(Evelin)\n<end 1>\n",
            "board-change-host.txt",
        )
        report = runtime.execute_section(doc, "1")

        self.assertIsNone(report.stopped_at)
        self.assertEqual(report.diagnostics, [])
        self.assertIsNone(first_host.passenger_name)
        self.assertEqual(second_host.passenger_name, "Evelin")
        self.assertEqual(pilot.unit_name, second_host.name)

    def test_board_does_not_add_passenger_to_ally_roster_for_enemy_host(self):
        runtime = HeadlessScenarioRuntime()
        host = runtime.state.unit("Tianerx")
        host_pilot = runtime.state.pilot("Luke")
        host.pilot_name = host_pilot.name
        passenger = runtime.state.pilot("Evelin")
        doc = parse_scenario(
            "<begin 1>\n#board $unit(Tianerx) $pilot(Evelin)\n<end 1>\n",
            "board-enemy-host.txt",
        )
        report = runtime.execute_section(doc, "1")

        self.assertIsNone(report.stopped_at)
        self.assertEqual(report.diagnostics, [])
        self.assertEqual(host.passenger_name, "Evelin")
        self.assertNotIn("Evelin", runtime.state.stage.ally_pilots)

    def test_retreat_moves_unpiloted_enemies_and_faction_enemy_units_off_stage(self):
        runtime = HeadlessScenarioRuntime()
        unpiloted = runtime.state.unit("Tianerx")
        enemy = runtime.state.unit("Huben Draknir")
        enemy_pilot = runtime.state.pilot("EnemyPilot")
        enemy_pilot.faction = 1
        enemy.pilot_name = enemy_pilot.name
        ally = runtime.state.unit("PyroKnight")
        ally_pilot = runtime.state.pilot("AllyPilot")
        ally_pilot.faction = 0
        ally.pilot_name = ally_pilot.name

        runtime.state.stage.live_units.extend([unpiloted.name, enemy.name, ally.name])
        runtime.state.stage.map_units.extend([unpiloted.name, enemy.name, ally.name])
        for unit in (unpiloted, enemy, ally):
            unit.visible = True

        report = runtime.execute_section(
            parse_scenario("<begin 1>\n#retreat\n<end 1>\n", "retreat-enemies.txt"),
            "1",
        )

        self.assertIsNone(report.stopped_at)
        self.assertEqual(report.diagnostics, [])
        self.assertEqual(runtime.state.stage.live_units, ["PyroKnight"])
        self.assertEqual(
            runtime.state.stage.off_stage_units,
            ["Tianerx", "Huben Draknir"],
        )
        self.assertEqual(runtime.state.stage.map_units, ["PyroKnight"])
        self.assertFalse(unpiloted.visible)
        self.assertFalse(enemy.visible)
        self.assertTrue(ally.visible)
        summary = next(
            event for event in runtime.state.scene_events
            if event.get("type") == "enemies_retreated"
        )
        self.assertEqual(summary["units"], ["Tianerx", "Huben Draknir"])
        self.assertEqual(summary["map_units_removed"], 2)

    def test_retreat_does_not_remove_units_with_unknown_pilot_faction_partially(self):
        runtime = HeadlessScenarioRuntime()
        enemy = runtime.state.unit("Tianerx")
        unknown_pilot = runtime.state.pilot("UnknownFactionPilot")
        enemy.pilot_name = unknown_pilot.name
        runtime.state.stage.live_units.append(enemy.name)
        runtime.state.stage.map_units.append(enemy.name)

        report = runtime.execute_section(
            parse_scenario("<begin 1>\n#retreat\n<end 1>\n", "retreat-unknown-faction.txt"),
            "1",
        )

        self.assertIsNotNone(report.stopped_at)
        self.assertEqual(report.stopped_at.command, "retreat")
        self.assertEqual(runtime.state.stage.live_units, ["Tianerx"])
        self.assertEqual(runtime.state.stage.off_stage_units, [])
        self.assertEqual(runtime.state.stage.map_units, ["Tianerx"])

    def test_retreat_with_no_enemies_keeps_allies_live(self):
        runtime = HeadlessScenarioRuntime()
        ally = runtime.state.unit("Tianerx")
        pilot = runtime.state.pilot("AllyPilot")
        pilot.faction = 0
        ally.pilot_name = pilot.name
        runtime.state.stage.live_units.append(ally.name)
        runtime.state.stage.map_units.append(ally.name)

        report = runtime.execute_section(
            parse_scenario("<begin 1>\n#retreat\n<end 1>\n", "retreat-no-enemies.txt"),
            "1",
        )

        self.assertIsNone(report.stopped_at)
        self.assertEqual(runtime.state.stage.live_units, ["Tianerx"])
        self.assertEqual(runtime.state.stage.off_stage_units, [])
        self.assertEqual(runtime.state.stage.map_units, ["Tianerx"])

    def test_depart_moves_allied_pilot_and_unit_to_departed_collections_without_map_removal(self):
        runtime = HeadlessScenarioRuntime()
        doc = parse_scenario(
            "<begin 1>\n"
            "#join $pilot(Luke)\n"
            "#mount $unit(Tianerx) $pilot(Luke)\n"
            "#appear $unit(Tianerx)\n"
            "<end 1>\n",
            "depart-setup.txt",
        )
        setup = runtime.execute_section(doc, "1")
        self.assertIsNone(setup.stopped_at)
        unit = runtime.state.units["Tianerx"]
        pilot = runtime.state.pilots["Luke"]
        unit.equipped_item = "Fire Jewel"
        unit.equipped_item_id = 2
        unit.current_hp = 1
        unit.current_energy = 1
        runtime.state.stage.destroyed_units.append(unit.name)

        report = runtime.execute_section(
            parse_scenario("<begin 2>\n#depart $pilot(Luke)\n<end 2>\n", "depart.txt"),
            "2",
        )

        self.assertIsNone(report.stopped_at)
        self.assertEqual(report.diagnostics, [])
        self.assertNotIn("Luke", runtime.state.stage.ally_pilots)
        self.assertIn("Luke", runtime.state.stage.departed_pilots)
        self.assertNotIn("Tianerx", runtime.state.stage.ally_units)
        self.assertNotIn("Tianerx", runtime.state.stage.live_units)
        self.assertNotIn("Tianerx", runtime.state.stage.destroyed_units)
        self.assertNotIn("Tianerx", runtime.state.stage.off_stage_units)
        self.assertIn("Tianerx", runtime.state.stage.departed_units)
        # Native pilotDepart: does not call Map.removeUnit: or Pilot.dismount.
        self.assertIn("Tianerx", runtime.state.stage.map_units)
        self.assertEqual(unit.pilot_name, pilot.name)
        self.assertEqual(pilot.unit_name, unit.name)
        self.assertIsNone(unit.equipped_item)
        self.assertIsNone(unit.equipped_item_id)
        self.assertEqual(unit.current_hp, calculate_max_hp(runtime.state, unit.name))
        self.assertEqual(unit.current_energy, calculate_max_energy(runtime.state, unit.name))
        departed = next(
            event for event in runtime.state.scene_events
            if event.get("type") == "pilot_departed"
        )
        self.assertFalse(departed["map_unit_list_changed"])
        self.assertFalse(departed["pilot_unit_link_cleared"])

    def test_depart_without_mounted_unit_moves_only_pilot_roster(self):
        runtime = HeadlessScenarioRuntime()
        pilot = runtime.state.pilot("Luke")
        runtime.state.stage.ally_pilots.append(pilot.name)
        doc = parse_scenario(
            "<begin 1>\n#depart $pilot(Luke)\n<end 1>\n",
            "depart-no-unit.txt",
        )
        report = runtime.execute_section(doc, "1")

        self.assertIsNone(report.stopped_at)
        self.assertEqual(runtime.state.stage.ally_pilots, [])
        self.assertEqual(runtime.state.stage.departed_pilots, ["Luke"])
        self.assertEqual(runtime.state.stage.departed_units, [])

    def test_depart_is_a_noop_for_pilot_not_in_ally_roster(self):
        runtime = HeadlessScenarioRuntime()
        pilot = runtime.state.pilot("Luke")
        unit = runtime.state.unit("Tianerx")
        unit.pilot_name = pilot.name
        pilot.unit_name = unit.name
        runtime.state.stage.live_units.append(unit.name)
        runtime.state.stage.map_units.append(unit.name)
        doc = parse_scenario(
            "<begin 1>\n#depart $pilot(Luke)\n<end 1>\n",
            "depart-not-ally.txt",
        )
        report = runtime.execute_section(doc, "1")

        self.assertIsNone(report.stopped_at)
        self.assertEqual(report.diagnostics, [])
        self.assertEqual(runtime.state.stage.ally_pilots, [])
        self.assertEqual(runtime.state.stage.departed_pilots, [])
        self.assertEqual(runtime.state.stage.live_units, ["Tianerx"])
        self.assertEqual(runtime.state.stage.map_units, ["Tianerx"])
        self.assertIsNone(unit.equipped_item)

    def test_place_positions_actor_at_native_empty_cell_near_target(self):
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, "StageTest.fd").write_text(
                ("pl pl pl\n" * 3), encoding="utf-8"
            )
            runtime = HeadlessScenarioRuntime(map_directory=Path(directory))
            doc = parse_scenario(
                "<begin header>\n#mapfield: StageTest\n<end header>\n"
                "<begin 1>\n"
                "#set $unit(Target) $pos(1 1)\n"
                "#set $unit(Actor) $pos(0 0)\n"
                "#appear $unit(Target)\n"
                "#appear $unit(Actor)\n"
                "#place $unit(Actor) $unit(Target)\n"
                "<end 1>\n",
                "place-near-target.txt",
            )
            report = runtime.execute_section(doc, "1")

        self.assertIsNone(report.stopped_at)
        self.assertEqual(report.diagnostics, [])
        self.assertEqual(runtime.state.units["Actor"].cell_position, Position(1, 0))
        self.assertEqual(runtime.state.units["Actor"].map_name, "StageTest")
        place_record = next(
            event for event in runtime.state.scene_events
            if event.get("type") == "unit_place_processed"
        )
        self.assertEqual(place_record["method"], "GameStage.unit:placeNearUnit:")
        self.assertEqual(place_record["near_unit"], "Target")
        self.assertEqual(place_record["target_cell"], {"x": 1, "y": 1})
        self.assertEqual(place_record["resolved_empty_cell"], {"x": 1, "y": 0})
        self.assertTrue(place_record["actor_in_map_unit_list"])
        self.assertFalse(place_record["movement_path_simulated"])
        execution = next(record for record in report.executed if record.command == "place")
        self.assertEqual(execution.status, "partial")
        self.assertFalse(any(
            event.get("type") == "unit_move_processed"
            for event in runtime.state.scene_events
        ))

    def test_place_uses_actor_map_reference_without_map_unit_list_gate(self):
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, "StageTest.fd").write_text(
                ("pl pl pl\n" * 3), encoding="utf-8"
            )
            runtime = HeadlessScenarioRuntime(map_directory=Path(directory))
            doc = parse_scenario(
                "<begin header>\n#mapfield: StageTest\n<end header>\n"
                "<begin 1>\n"
                "#set $unit(Target) $pos(1 1)\n"
                "#appear $unit(Target)\n"
                "#set $unit(Actor) $pos(0 0)\n"
                "#place $unit(Actor) $unit(Target)\n"
                "<end 1>\n",
                "place-off-map-list-actor.txt",
            )
            report = runtime.execute_section(doc, "1")

        self.assertIsNone(report.stopped_at)
        self.assertEqual(report.diagnostics, [])
        self.assertEqual(runtime.state.units["Actor"].cell_position, Position(1, 0))
        self.assertNotIn("Actor", runtime.state.stage.map_units)
        place_record = next(
            event for event in runtime.state.scene_events
            if event.get("type") == "unit_place_processed"
        )
        self.assertFalse(place_record["actor_in_map_unit_list"])

    def test_place_fails_closed_when_target_position_is_unknown(self):
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, "StageTest.fd").write_text(
                ("pl pl pl\n" * 3), encoding="utf-8"
            )
            runtime = HeadlessScenarioRuntime(map_directory=Path(directory))
            doc = parse_scenario(
                "<begin header>\n#mapfield: StageTest\n<end header>\n"
                "<begin 1>\n"
                "#set $unit(Actor) $pos(0 0)\n"
                "#appear $unit(Target)\n"
                "#place $unit(Actor) $unit(Target)\n"
                "<end 1>\n",
                "place-missing-target-position.txt",
            )
            report = runtime.execute_section(doc, "1")

        self.assertIsNotNone(report.stopped_at)
        self.assertEqual(report.stopped_at.command, "place")
        self.assertIn("no resolved cellPosition", report.diagnostics[-1])
        self.assertFalse(any(
            event.get("type") == "unit_place_processed"
            for event in runtime.state.scene_events
        ))

    def test_bluewing_commands_record_world_map_show_and_move_requests(self):
        runtime = HeadlessScenarioRuntime()
        doc = parse_scenario(
            "<begin 1>\n"
            "#bluewing $pos(141 165)\n"
            "#movebluewing $pos(162 225)\n"
            "<end 1>\n",
            "bluewing-ui.txt",
        )
        report = runtime.execute_section(doc, "1")

        self.assertIsNone(report.stopped_at)
        self.assertEqual(report.diagnostics, [])
        self.assertEqual(
            [record.command for record in report.executed],
            ["bluewing", "movebluewing"],
        )
        show, move = [
            event for event in runtime.state.scene_events
            if event.get("type") in {"bluewing_show_requested", "bluewing_move_requested"}
        ]
        self.assertEqual(show["position"], {"x": 141, "y": 165})
        self.assertEqual(show["game_stage_method"], "GameStage.showBlueWingAt:")
        self.assertEqual(
            show["world_map_methods"],
            ["setBlueWingPosition:", "showBlueWing"],
        )
        self.assertFalse(show["position_applied_to_game_unit"])
        self.assertFalse(show["ui_rendered"])

        self.assertEqual(move["position"], {"x": 162, "y": 225})
        self.assertEqual(move["game_stage_method"], "GameStage.moveBlueWingTo:")
        self.assertEqual(
            move["world_map_methods"],
            ["moveBlueWingTo:", "showBlueWing"],
        )
        self.assertTrue(move["native_wait_invoked"])
        self.assertFalse(move["animation_simulated"])
        self.assertFalse(move["native_wait_simulated"])
        self.assertFalse(move["position_applied_to_game_unit"])
        self.assertFalse(move["ui_rendered"])
        self.assertEqual([record.status for record in report.executed], ["partial", "partial"])

    def test_bluewing_command_rejects_malformed_position_without_recording_ui_request(self):
        runtime = HeadlessScenarioRuntime()
        doc = parse_scenario(
            "<begin 1>\n#bluewing $pos(141 east)\n<end 1>\n",
            "bluewing-invalid-position.txt",
        )
        report = runtime.execute_section(doc, "1")

        self.assertIsNotNone(report.stopped_at)
        self.assertEqual(report.stopped_at.command, "bluewing")
        self.assertTrue(report.diagnostics)
        self.assertFalse(any(
            event.get("type") == "bluewing_show_requested"
            for event in runtime.state.scene_events
        ))

    def test_require_definitions_accepts_embedded_native_unit_and_pilot_records(self):
        runtime = HeadlessScenarioRuntime(allow_placeholders=False)
        doc = parse_scenario(
            "<begin 1>\n"
            "#join $pilot(Luke)\n"
            "#mount $unit(Scout-1) $pilot(Scout)\n"
            "#mount $unit(Scout-2) $pilot(Scout)\n"
            "<end 1>\n"
        )
        report = runtime.execute_section(doc, "1")
        self.assertIsNone(report.stopped_at)
        self.assertEqual(report.diagnostics, [])
        for name in ("Scout-1", "Scout-2"):
            unit = runtime.state.units[name]
            self.assertFalse(unit.is_placeholder)
            self.assertEqual(unit.model_name, "Scout")
            self.assertTrue(unit.pilot_name)
            pilot = runtime.state.pilots[unit.pilot_name]
            self.assertFalse(pilot.is_placeholder)
            self.assertEqual(pilot.pilot_id, 32)
        self.assertNotEqual(
            runtime.state.units["Scout-1"].pilot_name,
            runtime.state.units["Scout-2"].pilot_name,
        )

    def test_require_definitions_still_rejects_unknown_names(self):
        runtime = HeadlessScenarioRuntime(allow_placeholders=False)
        doc = parse_scenario("<begin 1>\n#mount $unit(UnknownUnit) $pilot(UnknownPilot)\n<end 1>\n")
        report = runtime.execute_section(doc, "1")
        self.assertEqual(report.executed, [])
        self.assertIn("no loaded or native definition", report.diagnostics[0])

    def test_dialogue_is_not_printed_or_executed_by_headless_runner(self):
        runtime = HeadlessScenarioRuntime()
        doc = parse_scenario("<begin 1>\nNarrator-calm: private dialogue payload\n#join $pilot(Luke)\n<end 1>\n")
        report = runtime.execute_section(doc, "1")
        self.assertEqual(len(report.executed), 1)
        self.assertNotIn("private dialogue", str(report.summary(runtime.state)))


    def test_native_unit_info_is_resolved_when_scenario_first_creates_instance(self):
        runtime = HeadlessScenarioRuntime()
        doc = parse_scenario(
            "<begin 1>\n#appear $unit(Scout-2)\n<end 1>\n",
            "unit-create.txt",
        )
        report = runtime.execute_section(doc, "1")
        self.assertIsNone(report.stopped_at)
        unit = runtime.state.units["Scout-2"]
        self.assertFalse(unit.is_placeholder)
        self.assertEqual(unit.name, "Scout-2")
        self.assertEqual(unit.model_name, "Scout")
        self.assertEqual(unit.unit_info_name, "Scout")
        self.assertEqual(unit.unit_info_index, 42)
        self.assertEqual(unit.base_stats.max_hp, 1400)
        self.assertEqual(
            (
                unit.upgrades.max_hp, unit.upgrades.max_energy, unit.upgrades.armor,
                unit.upgrades.barrier, unit.upgrades.power, unit.upgrades.mobility,
            ),
            (0, 0, 0, 0, 0, 0),
        )

    def test_remounting_same_pilot_template_detaches_previous_instance(self):
        runtime = HeadlessScenarioRuntime()
        doc = parse_scenario(
            "<begin 1>\n"
            "#mount $unit(Scout-1) $pilot(Scout)\n"
            "#mount $unit(Scout-2) $pilot(Scout)\n"
            "#mount $unit(Scout-1) $pilot(Scout)\n"
            "<end 1>\n",
            "remount-template.txt",
        )
        report = runtime.execute_section(doc, "1")
        self.assertIsNone(report.stopped_at)
        self.assertEqual(report.diagnostics, [])

        first_unit = runtime.state.units["Scout-1"]
        second_unit = runtime.state.units["Scout-2"]
        old_first_pilot = runtime.state.pilots["Scout"]
        second_pilot = runtime.state.pilots[second_unit.pilot_name]
        new_first_pilot = runtime.state.pilots[first_unit.pilot_name]

        self.assertEqual(first_unit.pilot_name, "Scout#3")
        self.assertIsNone(old_first_pilot.unit_name)
        self.assertEqual(second_pilot.unit_name, "Scout-2")
        self.assertEqual(new_first_pilot.unit_name, "Scout-1")
        self.assertEqual(second_unit.pilot_name, "Scout#2")


    def test_earn_stacks_consumables_and_divine_blessing_but_deduplicates_equipment(self):
        runtime = HeadlessScenarioRuntime()
        doc = parse_scenario(
            "<begin 1>\n"
            "#earn $item(Fire Ingot) $item(Fire Ingot) "
            "$item(Celerity Drive) $item(Celerity Drive) "
            "$item(Divine Blessing) $item(Divine Blessing)\n"
            "<end 1>\n"
        )
        report = runtime.execute_section(doc, "1")
        self.assertIsNone(report.stopped_at)
        self.assertEqual(report.diagnostics, [])
        self.assertEqual(
            runtime.state.stage.item_bag,
            ["Fire Ingot", "Fire Ingot", "Celerity Drive", "Divine Blessing"],
        )
        self.assertEqual(report.executed[0].status, "partial")
        self.assertIn("2 duplicate equipment", report.executed[0].detail)
        self.assertEqual(state_summary(runtime.state)["item_bag"], runtime.state.stage.item_bag)
        event = next(e for e in runtime.state.scene_events if e.get("type") == "items_earned")
        self.assertEqual(
            event["item_ids"],
            [1, 1, 15, 29],
        )
        self.assertEqual(event["duplicate_equipment_ignored"], ["Celerity Drive", "Divine Blessing"])

    def test_earn_unknown_name_terminates_native_getitem_loop_after_valid_prefix(self):
        runtime = HeadlessScenarioRuntime()
        doc = parse_scenario(
            "<begin 1>\n"
            "#earn $item(Fire Ingot) $item(Repair Unit) $item(Earth Ingot)\n"
            "#save $flag(after_earn)\n"
            "<end 1>\n"
        )
        report = runtime.execute_section(doc, "1")
        self.assertIsNone(report.stopped_at)
        self.assertEqual(report.diagnostics, [])
        self.assertEqual(runtime.state.stage.item_bag, ["Fire Ingot"])
        self.assertIn("after_earn", runtime.state.flags)
        self.assertEqual([r.command for r in report.executed], ["earn", "save"])
        self.assertEqual(report.executed[0].status, "partial")
        self.assertIn("Repair Unit", report.executed[0].detail)
        event = next(e for e in runtime.state.scene_events if e.get("type") == "items_earned")
        self.assertEqual(event["items"], ["Fire Ingot"])
        self.assertEqual(event["unresolved_terminator"], "Repair Unit")

    def test_earn_without_recognized_items_is_a_nonfatal_noop(self):
        runtime = HeadlessScenarioRuntime()
        doc = parse_scenario(
            "<begin 1>\n"
            "#earn $item(Repair Unit)\n"
            "#save $flag(after_noop)\n"
            "<end 1>\n"
        )
        report = runtime.execute_section(doc, "1")
        self.assertIsNone(report.stopped_at)
        self.assertEqual(report.diagnostics, [])
        self.assertEqual(runtime.state.stage.item_bag, [])
        self.assertIn("after_noop", runtime.state.flags)
        self.assertEqual(report.executed[0].status, "partial")
        self.assertEqual(
            [e for e in runtime.state.scene_events if e.get("type") == "items_earned"],
            [],
        )

    def test_set_stored_item_resolves_the_special_divine_blessing_id_without_equipping(self):
        runtime = HeadlessScenarioRuntime()
        doc = parse_scenario(
            "<begin 1>\n"
            "#set $unit(Tianerx) $item(Divine Blessing)\n"
            "<end 1>\n"
        )
        report = runtime.execute_section(doc, "1")
        self.assertIsNone(report.stopped_at)
        unit = runtime.state.units["Tianerx"]
        self.assertEqual(unit.stored_item, "Divine Blessing")
        self.assertEqual(unit.stored_item_id, 29)
        self.assertIsNone(unit.equipped_item)



class StageTransitionCommandTests(unittest.TestCase):
    @staticmethod
    def execute(source: str):
        runtime = HeadlessScenarioRuntime()
        document = parse_scenario(source, "stage-transition-command-tests.txt")
        report = runtime.execute_section(document, "1")
        return runtime, report

    def test_gostage_regular_name_sets_next_scenario_only(self):
        runtime, report = self.execute(
            "<begin 1>\n#gostage Stage02\n<end 1>\n"
        )

        self.assertTrue(report.completed, report.diagnostics)
        stage = runtime.state.stage
        self.assertEqual(stage.next_scenario_name, "Stage02")
        self.assertIsNone(stage.ending_name)
        self.assertIsNone(stage.is_final_stage)

        transition = next(
            event for event in runtime.state.scene_events
            if event["type"] == "stage_transition_requested"
        )
        self.assertEqual(transition["method"], "GameStage.goStage:")
        self.assertEqual(transition["transition_kind"], "next_scenario")
        self.assertEqual(transition["stage_name"], "Stage02")
        self.assertFalse(transition["scenario_loaded"])
        self.assertTrue(runtime._is_stage_over())

    def test_gostage_ending_prefix_sets_ending_name(self):
        runtime, report = self.execute(
            "<begin 1>\n#gostage EndingVictory\n<end 1>\n"
        )

        self.assertTrue(report.completed, report.diagnostics)
        stage = runtime.state.stage
        self.assertEqual(stage.ending_name, "EndingVictory")
        self.assertIsNone(stage.next_scenario_name)
        self.assertIsNone(stage.is_final_stage)
        self.assertTrue(runtime._is_stage_over())

        transition = next(
            event for event in runtime.state.scene_events
            if event["type"] == "stage_transition_requested"
        )
        self.assertEqual(transition["transition_kind"], "ending")

    def test_gostage_end_prefix_sets_is_final_stage_without_next_stage(self):
        runtime, report = self.execute(
            "<begin 1>\n#gostage end\n<end 1>\n"
        )

        self.assertTrue(report.completed, report.diagnostics)
        stage = runtime.state.stage
        self.assertTrue(stage.is_final_stage)
        self.assertIsNone(stage.next_scenario_name)
        self.assertIsNone(stage.ending_name)

        # Native isStageOver checks endingName / nextScenarioName / gameOver /
        # isGameStopped. isFinalStage is a separate flag and is not in this getter.
        self.assertFalse(runtime._is_stage_over())
        transition = next(
            event for event in runtime.state.scene_events
            if event["type"] == "stage_transition_requested"
        )
        self.assertEqual(transition["transition_kind"], "final_stage")

    def test_addvis_and_subvis_record_external_presentation_requests(self):
        runtime, report = self.execute(
            "<begin 1>\n"
            "#addvis Scene_Luke_Meet_Tia.png ;$pos(3 25)\n"
            "#subvis\n"
            "<end 1>\n"
        )

        self.assertTrue(report.completed, report.diagnostics)
        add = next(
            event for event in runtime.state.scene_events
            if event["type"] == "scene_visual_add_requested"
        )
        remove = next(
            event for event in runtime.state.scene_events
            if event["type"] == "scene_visual_remove_requested"
        )
        self.assertEqual(add["method"], "GameStage.addVisual:")
        self.assertEqual(add["asset"], "Scene_Luke_Meet_Tia.png")
        self.assertFalse(add["rendered"])
        self.assertEqual(remove["method"], "GameStage.removeVisual")
        self.assertFalse(remove["rendered"])
        statuses = [record.status for record in report.executed]
        self.assertEqual(statuses, ["partial", "partial"])

    def test_all_enemies_destroyed_dispatches_stage100_and_requests_stage02(self):
        source = """<begin 1>
#when $unit(all-enemies) isdestroyed, go 100
<end 1>
<begin 100>
#board $unit(Huben Draknir) $pilot(Tiana)
#addvis Scene_Luke_Meet_Tia.png ;$pos(3 25)
#subvis
#gostage Stage02
<end 100>
"""
        document = parse_scenario(source, "stage01-final-transition-fixture.txt")
        runtime = HeadlessScenarioRuntime()

        hero = runtime.state.unit("Huben Draknir")
        hero_pilot = runtime.state.pilot("Luke")
        hero_pilot.faction = 0
        hero_pilot.player_controlled = True
        hero_pilot.pilot_id = 1
        hero_pilot.unit_name = hero.name
        hero.pilot_name = hero_pilot.name

        enemy = runtime.state.unit("Scout-1")
        enemy_pilot = runtime.state.pilot("Scout")
        enemy_pilot.faction = 1
        enemy_pilot.player_controlled = False
        enemy_pilot.pilot_id = 10
        enemy_pilot.unit_name = enemy.name
        enemy.pilot_name = enemy_pilot.name

        passenger = runtime.state.pilot("Tiana")
        passenger.faction = 0
        passenger.player_controlled = True
        passenger.pilot_id = 2

        stage = runtime.state.stage
        stage.live_units[:] = [hero.name, enemy.name]
        stage.map_units[:] = [hero.name, enemy.name]
        stage.ally_pilots[:] = [hero_pilot.name]
        stage.ally_units[:] = [hero.name]
        stage.is_game_over = False

        registered = runtime.execute_section(document, "1")
        self.assertTrue(registered.completed, registered.diagnostics)
        self.assertEqual(len(stage.event_set), 1)

        runtime.killed_unit(enemy.name)
        flushed = runtime.flush_scene_events(document)

        self.assertTrue(flushed.completed, flushed.diagnostics)
        self.assertEqual(len(flushed.dispatched_events), 1)
        self.assertEqual(flushed.dispatched_events[0]["argument"], "100")
        self.assertEqual(len(flushed.target_reports), 1)
        target = flushed.target_reports[0]
        self.assertTrue(target.completed, target.diagnostics)

        self.assertEqual(stage.live_units, [hero.name])
        self.assertEqual(stage.next_scenario_name, "Stage02")
        self.assertIsNone(stage.ending_name)
        self.assertFalse(stage.is_game_over)
        self.assertEqual(hero.passenger_name, "Tiana")
        self.assertEqual(passenger.unit_name, hero.name)
        self.assertIn("Tiana", stage.ally_pilots)

        event_types = [event["type"] for event in runtime.state.scene_events]
        self.assertIn("scene_visual_add_requested", event_types)
        self.assertIn("scene_visual_remove_requested", event_types)
        self.assertIn("stage_transition_requested", event_types)
        self.assertEqual(stage.event_set, [])
        self.assertEqual(stage.scene_event_queue, [])



class BattleFinishEventDispatchTests(unittest.TestCase):
    EVENT_SOURCE = """<begin 1>
#when $unit(Enemy) killing $unit(Hero), save $flag(main_killing)
#when $unit(Hero) killing $unit(Enemy), save $flag(counter_killing)
#when $unit(Enemy) killed $unit(Hero), save $flag(main_killed)
#when $unit(Hero) killed $unit(Enemy), save $flag(counter_killed)
#when $unit(Enemy) attacked $unit(Hero), save $flag(main_attacked)
#when $unit(Enemy) missed $unit(Hero), save $flag(main_missed)
#when $unit(Hero) attacked $unit(Enemy), save $flag(counter_attacked)
#when $unit(Hero) missed $unit(Enemy), save $flag(counter_missed)
#when $unit(Enemy) foughtwith $unit(Hero), save $flag(fought)
<end 1>
"""

    def make_runtime(self, primary, counter):
        runtime = HeadlessScenarioRuntime()
        runtime.state.unit("Hero")
        runtime.state.unit("Enemy")
        runtime.state.stage.live_units = ["Hero", "Enemy"]
        document = parse_scenario(self.EVENT_SOURCE, "battle-finish-events.txt")
        registration = runtime.execute_section(document, "1")
        self.assertIsNone(registration.stopped_at, registration.diagnostics)
        runtime.state.stage.battle = BattleState(
            attack_unit="Hero",
            opponent_unit="Enemy",
            attack_result=primary,
            counter_result=counter,
        )
        return runtime, document

    def result(self, *, damage=10, hit=True, destroyed=False):
        return AttackResult(
            damage=damage,
            hp=100,
            experience=0,
            level=0,
            hit=hit,
            critical=False,
            destroyed=destroyed,
        )

    def test_primary_hit_without_counter_collects_attacked_then_fought(self):
        runtime, document = self.make_runtime(
            self.result(hit=True), self.result(damage=-1, hit=False)
        )

        report = runtime.process_battle_finish_events(document)

        self.assertEqual(report.primary_outcome, "attacked")
        self.assertFalse(report.countered)
        self.assertEqual(report.counter_matches, [])
        self.assertEqual([e["predicate"] for e in report.primary_matches], ["attacked"])
        self.assertEqual([e["predicate"] for e in report.fought_matches], ["foughtwith"])
        self.assertEqual(
            [e["predicate"] for e in runtime.state.stage.scene_event_queue],
            ["attacked", "foughtwith"],
        )

    def test_primary_miss_without_counter_collects_missed_then_fought(self):
        runtime, document = self.make_runtime(
            self.result(hit=False), self.result(damage=-1, hit=False)
        )

        report = runtime.process_battle_finish_events(document)

        self.assertEqual(report.primary_outcome, "missed")
        self.assertEqual([e["predicate"] for e in report.primary_matches], ["missed"])
        self.assertEqual([e["predicate"] for e in report.fought_matches], ["foughtwith"])

    def test_counter_branch_collects_main_then_reverse_counter_then_fought(self):
        runtime, document = self.make_runtime(
            self.result(hit=True), self.result(damage=0, hit=False)
        )

        report = runtime.process_battle_finish_events(document)

        self.assertTrue(report.countered)
        self.assertEqual(report.primary_outcome, "attacked")
        self.assertEqual(report.counter_outcome, "missed")
        self.assertEqual([e["predicate"] for e in report.primary_matches], ["attacked"])
        self.assertEqual([e["predicate"] for e in report.counter_matches], ["missed"])
        self.assertEqual([e["predicate"] for e in report.fought_matches], ["foughtwith"])
        self.assertEqual(
            [e["predicate"] for e in runtime.state.stage.scene_event_queue],
            ["attacked", "missed", "foughtwith"],
        )

    def test_destroyed_primary_preempts_counter_and_runs_main_kill_order(self):
        runtime, document = self.make_runtime(
            self.result(destroyed=True), self.result(damage=20, destroyed=True)
        )

        report = runtime.process_battle_finish_events(document)

        self.assertEqual(report.primary_outcome, "destroyed")
        self.assertFalse(report.countered)
        self.assertEqual(report.counter_outcome, None)
        self.assertEqual(report.kill_event.subject_unit, "Hero")
        self.assertEqual(report.kill_event.object_unit, "Enemy")
        self.assertEqual(runtime.state.stage.destroyed_units, ["Enemy"])
        self.assertNotIn("Enemy", runtime.state.stage.live_units)
        self.assertEqual([e["predicate"] for e in report.fought_matches], ["foughtwith"])
        self.assertEqual(
            [e["predicate"] for e in runtime.state.stage.scene_event_queue],
            ["killed", "foughtwith"],
        )

    def test_destroyed_counter_preempts_hit_miss_pair_callbacks_and_reverses_kill(self):
        runtime, document = self.make_runtime(
            self.result(hit=True), self.result(damage=25, hit=True, destroyed=True)
        )

        report = runtime.process_battle_finish_events(document)

        self.assertTrue(report.countered)
        self.assertEqual(report.counter_outcome, "destroyed")
        self.assertEqual(report.kill_event.subject_unit, "Enemy")
        self.assertEqual(report.kill_event.object_unit, "Hero")
        self.assertEqual(runtime.state.stage.destroyed_units, ["Hero"])
        self.assertNotIn("Hero", runtime.state.stage.live_units)
        self.assertEqual(report.primary_matches, [])
        self.assertEqual(report.counter_matches, [])
        self.assertEqual(
            [e["predicate"] for e in runtime.state.stage.scene_event_queue],
            ["killed", "foughtwith"],
        )

    def test_counter_hit_collects_attacked_for_reverse_pair(self):
        runtime, document = self.make_runtime(
            self.result(hit=False), self.result(damage=5, hit=True)
        )

        report = runtime.process_battle_finish_events(document)

        self.assertEqual(report.primary_outcome, "missed")
        self.assertEqual(report.counter_outcome, "attacked")
        self.assertEqual([e["predicate"] for e in report.primary_matches], ["missed"])
        self.assertEqual([e["predicate"] for e in report.counter_matches], ["attacked"])

    def test_unknown_branch_fields_fail_before_queuing_events(self):
        runtime, document = self.make_runtime(
            self.result(hit=True), self.result(damage=-1)
        )
        runtime.state.stage.battle.attack_result.hit = None

        with self.assertRaisesRegex(ValueError, "hit flag is unknown"):
            runtime.process_battle_finish_events(document)

        self.assertEqual(runtime.state.stage.scene_event_queue, [])
        self.assertEqual(runtime.state.stage.destroyed_units, [])



class BattleTempItemRewardTests(unittest.TestCase):
    def make_kill_report(self, item_name=None, item_id=None):
        source = "<begin 1>\n<end 1>\n"
        document = parse_scenario(source, "temp-item-reward.txt")
        runtime = HeadlessScenarioRuntime()
        runtime.state.unit("Attacker")
        target = runtime.state.unit("Target")
        target.stored_item = item_name
        target.stored_item_id = item_id
        runtime.state.stage.live_units = ["Attacker", "Target"]
        report = runtime.process_kill_with_subject_object(
            document, "Attacker", "Target"
        )
        return runtime, report

    def test_process_kill_returns_the_object_units_stored_item(self):
        runtime, report = self.make_kill_report("Fire Ingot", 1)

        self.assertEqual(report.returned_item_name, "Fire Ingot")
        self.assertEqual(report.returned_item_id, 1)
        self.assertIn("Target", runtime.state.stage.destroyed_units)
        self.assertNotIn("Target", runtime.state.stage.live_units)
        crash = next(
            event for event in runtime.state.scene_events
            if event.get("type") == "unit_crash_animation_requested"
        )
        self.assertEqual(crash["returned_item"], "Fire Ingot")

    def test_finish_battle_adds_consumable_rewards_with_counted_duplicates(self):
        runtime = HeadlessScenarioRuntime()

        self.assertTrue(runtime.add_temp_item("Fire Ore", 0))
        self.assertTrue(runtime.add_temp_item("Fire Ore", 0))

        self.assertEqual(runtime.state.stage.temp_item_bag, ["Fire Ore", "Fire Ore"])
        added = [
            event for event in runtime.state.scene_events
            if event.get("type") == "temporary_item_added"
        ]
        self.assertEqual([event["count"] for event in added], [1, 2])

    def test_finish_battle_deduplicates_equipment_rewards(self):
        runtime = HeadlessScenarioRuntime()

        self.assertTrue(runtime.add_temp_item("Celerity Drive", 15))
        self.assertFalse(runtime.add_temp_item("Celerity Drive", 15))

        self.assertEqual(runtime.state.stage.temp_item_bag, ["Celerity Drive"])
        self.assertEqual(
            len([e for e in runtime.state.scene_events if e.get("type") == "temporary_item_added"]),
            1,
        )
        self.assertEqual(
            len([e for e in runtime.state.scene_events if e.get("type") == "native_effect_requested" and e.get("method") == "addAcquiredItem:"]),
            1,
        )

    def test_finish_battle_adds_temp_reward_only_when_kill_returned_item(self):
        runtime, report = self.make_kill_report(None, None)

        self.assertFalse(runtime.add_temp_item_from_kill(report))
        self.assertEqual(runtime.state.stage.temp_item_bag, [])

    def test_add_temp_item_rejects_unknown_item_or_mismatched_id_before_mutation(self):
        runtime = HeadlessScenarioRuntime()

        with self.assertRaisesRegex(ValueError, "no native ItemInfo ID"):
            runtime.add_temp_item("Unknown Relic")
        with self.assertRaisesRegex(ValueError, "disagree"):
            runtime.add_temp_item("Fire Ore", 1)

        self.assertEqual(runtime.state.stage.temp_item_bag, [])

    def test_kill_returned_equipment_is_added_after_event_collection_in_native_order(self):
        runtime, report = self.make_kill_report("Celerity Drive", 15)
        self.assertTrue(runtime.add_temp_item_from_kill(report))

        event_types = [event["type"] for event in runtime.state.scene_events]
        crash_index = event_types.index("unit_crash_animation_requested")
        acquired_index = next(
            index for index, event in enumerate(runtime.state.scene_events)
            if event.get("method") == "addAcquiredItem:"
        )
        self.assertLess(crash_index, acquired_index)
        self.assertEqual(runtime.state.stage.temp_item_bag, ["Celerity Drive"])


class BattleFinishOrchestrationTests(unittest.TestCase):
    def make_pilot(self, name, faction, player_controlled, pp_used=False):
        pilot = PilotState(name=name)
        resolve_pilot_info(pilot)
        pilot.faction = faction
        pilot.player_controlled = player_controlled
        pilot.will_power_change = 0
        if pp_used:
            pilot.pp_levels = (0,) * 15
            pilot.pp_flags = (1,) * 15
        return pilot

    def make_runtime(
        self, *, primary, counter, attacker_player=True,
        attacker_item=None, attacker_item_id=None,
        opponent_item=None, opponent_item_id=None, pp_used=False,
    ):
        runtime = HeadlessScenarioRuntime()
        attacker_pilot = self.make_pilot("Tiana", 0, attacker_player, pp_used)
        opponent_pilot = self.make_pilot("Luke", 1, False, pp_used)
        attacker = UnitState(
            name="Attacker", pilot_name=attacker_pilot.name,
            stored_item=attacker_item, stored_item_id=attacker_item_id,
        )
        opponent = UnitState(
            name="Opponent", pilot_name=opponent_pilot.name,
            stored_item=opponent_item, stored_item_id=opponent_item_id,
        )
        runtime.state.units = {"Attacker": attacker, "Opponent": opponent}
        runtime.state.pilots = {
            attacker_pilot.name: attacker_pilot,
            opponent_pilot.name: opponent_pilot,
        }
        runtime.state.stage.live_units = ["Attacker", "Opponent"]
        runtime.state.stage.battle = BattleState(
            attack_unit="Attacker",
            opponent_unit="Opponent",
            attack_result=primary,
            counter_result=counter,
        )
        document = parse_scenario("<begin 1>\n<end 1>\n", "battle-finish.txt")
        return runtime, document, attacker_pilot, opponent_pilot

    def result(
        self, *, damage, hit=True, critical=False, destroyed=False,
        experience=0, level=0
    ):
        return AttackResult(
            damage=damage, hit=hit, critical=critical, destroyed=destroyed,
            experience=experience, level=level,
        )

    def test_finish_battle_transfers_counter_experience_then_applies_will_and_pp_in_order(self):
        runtime, doc, attacker, opponent = self.make_runtime(
            primary=self.result(damage=100, hit=True, critical=False, experience=20, level=4),
            counter=self.result(damage=0, hit=False, experience=75, level=8),
            pp_used=True,
        )

        report = runtime.finish_battle(doc)

        self.assertTrue(report.events.completed)
        self.assertTrue(report.experience.attacker_player_controlled)
        self.assertTrue(report.experience.opponent_countered)
        self.assertEqual(report.experience.experience_before, 20)
        self.assertEqual(report.experience.experience_after, 75)
        self.assertEqual(report.experience.level_after, 8)
        self.assertEqual(report.experience.display_experience, 75)
        display = next(e for e in runtime.state.scene_events if e.get("type") == "experience_display_requested")
        self.assertEqual(display["experience"], 75)
        self.assertEqual(
            [x.trigger_index for x in report.will_adjustment.primary.applications],
            [1, 5],
        )
        self.assertEqual(
            [x.trigger_index for x in report.will_adjustment.counter.applications],
            [0, 3],
        )
        remaining_cost = sum((5, 4, 3, 2, 5, 9))
        self.assertEqual(attacker.will_power_change, 2 - remaining_cost)
        self.assertEqual(opponent.will_power_change, 0 - remaining_cost)
        self.assertEqual(attacker.pp_flags, (0,) * 15)
        self.assertEqual(opponent.pp_flags, (0,) * 15)
        self.assertFalse(report.temporary_item_added)

    def test_finish_battle_primary_kill_returns_stored_item_and_adds_temp_equipment(self):
        runtime, doc, attacker, _opponent = self.make_runtime(
            primary=self.result(damage=300, destroyed=True, experience=120, level=5),
            counter=self.result(damage=-1, destroyed=False),
            opponent_item="Celerity Drive",
            opponent_item_id=15,
        )

        report = runtime.finish_battle(doc)

        self.assertEqual(report.events.primary_outcome, "destroyed")
        self.assertEqual(report.temporary_item_name, "Celerity Drive")
        self.assertTrue(report.temporary_item_added)
        self.assertEqual(runtime.state.stage.temp_item_bag, ["Celerity Drive"])
        self.assertEqual(report.experience.display_experience, 120)
        self.assertEqual(attacker.will_power_change, 3)

    def test_finish_battle_counter_kill_adds_stored_item_only_for_player_controlled_attacker(self):
        runtime, doc, attacker, _opponent = self.make_runtime(
            primary=self.result(damage=100, hit=True, critical=False, experience=80, level=6),
            counter=self.result(damage=200, hit=True, critical=True, destroyed=True, experience=30, level=10),
            attacker_item="Fire Ore",
            attacker_item_id=0,
        )

        report = runtime.finish_battle(doc)

        self.assertEqual(report.events.counter_outcome, "destroyed")
        self.assertTrue(report.experience.attacker_player_controlled)
        self.assertEqual(report.experience.experience_after, -1)
        self.assertIsNone(report.experience.display_experience)
        self.assertTrue(report.experience.experience_suppressed)
        self.assertEqual(report.experience.level_after, 10)
        self.assertEqual(report.temporary_item_name, "Fire Ore")
        self.assertTrue(report.temporary_item_added)
        self.assertEqual(runtime.state.stage.temp_item_bag, ["Fire Ore"])
        # Primary normal hit and counter destruction apply their respective triggers.
        self.assertEqual(attacker.will_power_change, 1)

    def test_finish_battle_report_respects_equipment_duplicate_suppression(self):
        runtime, doc, _attacker, _opponent = self.make_runtime(
            primary=self.result(damage=300, destroyed=True, experience=120, level=5),
            counter=self.result(damage=-1, destroyed=False),
            opponent_item="Celerity Drive",
            opponent_item_id=15,
        )
        runtime.state.stage.temp_item_bag.append("Celerity Drive")

        report = runtime.finish_battle(doc)

        self.assertEqual(report.temporary_item_name, "Celerity Drive")
        self.assertFalse(report.temporary_item_added)
        self.assertEqual(runtime.state.stage.temp_item_bag, ["Celerity Drive"])

    def test_finish_battle_counter_kill_does_not_award_counter_stored_item_to_nonplayer_attacker(self):
        runtime, doc, _attacker, _opponent = self.make_runtime(
            primary=self.result(damage=100, hit=True, critical=False, experience=80, level=6),
            counter=self.result(damage=200, hit=True, critical=True, destroyed=True, experience=30, level=10),
            attacker_player=False,
            attacker_item="Fire Ore",
            attacker_item_id=0,
        )

        report = runtime.finish_battle(doc)

        self.assertFalse(report.experience.attacker_player_controlled)
        self.assertEqual(report.experience.experience_after, 80)
        self.assertEqual(report.experience.display_experience, 80)
        self.assertIsNone(report.temporary_item_name)
        self.assertFalse(report.temporary_item_added)
        self.assertEqual(runtime.state.stage.temp_item_bag, [])



class BattleSceneFinishTransitionTests(unittest.TestCase):
    def make_runtime(self, *, is_event=False):
        runtime = HeadlessScenarioRuntime()
        attacker = runtime._unit("Huben Draknir")
        opponent = runtime._unit("PyroKnight")
        attacker_pilot = runtime._pilot("Tiana")
        opponent_pilot = runtime._pilot("Luke")
        attacker.pilot_name = attacker_pilot.name
        attacker_pilot.unit_name = attacker.name
        opponent.pilot_name = opponent_pilot.name
        opponent_pilot.unit_name = opponent.name
        attacker.current_hp = calculate_max_hp(runtime.state, attacker.name)
        attacker.current_energy = calculate_max_energy(runtime.state, attacker.name)
        attacker.min_hp = 0
        opponent.current_hp = calculate_max_hp(runtime.state, opponent.name)
        opponent.current_energy = calculate_max_energy(runtime.state, opponent.name)
        opponent.min_hp = 0
        runtime.state.stage.live_units = [attacker.name, opponent.name]
        runtime.state.stage.did_attack = False
        runtime.state.stage.turn_finished_condition_signaled = False
        runtime.state.stage.battle = BattleState(
            attack_unit=attacker.name,
            opponent_unit=opponent.name,
            is_event=is_event,
            attack_result=AttackResult(
                damage=50, hp=opponent.current_hp - 50, experience=0, level=0,
                hit=True, critical=False, destroyed=False,
            ),
            counter_result=AttackResult(
                damage=-1, hp=0, experience=0, level=0,
                hit=False, critical=False, destroyed=False,
            ),
        )
        return runtime, attacker, opponent

    def test_normal_battle_sets_did_attack_then_signals_turn_finished(self):
        runtime, attacker, opponent = self.make_runtime(is_event=False)
        hp_before = opponent.current_hp

        report = runtime.finish_battle_scene()

        self.assertFalse(report.is_event_battle)
        self.assertFalse(report.did_attack_before)
        self.assertTrue(report.did_attack_after)
        self.assertTrue(runtime.state.stage.did_attack)
        self.assertEqual(opponent.current_hp, hp_before - 50)
        self.assertTrue(report.turn_finished_condition_signaled)
        self.assertTrue(runtime.state.stage.turn_finished_condition_signaled)
        signal = runtime.state.scene_events[-1]
        self.assertEqual(signal["type"], "native_condition_signaled")
        self.assertEqual(signal["method"], "signalTurnFinished")
        self.assertEqual(signal["condition"], "turnFinishedCondition")

    def test_event_battle_skips_did_attack_setter_but_still_signals(self):
        runtime, _attacker, _opponent = self.make_runtime(is_event=True)
        runtime.state.stage.did_attack = False

        report = runtime.finish_battle_scene()

        self.assertTrue(report.is_event_battle)
        self.assertFalse(runtime.state.stage.did_attack)
        self.assertTrue(runtime.state.stage.turn_finished_condition_signaled)
        self.assertEqual(
            [e["method"] for e in runtime.state.scene_events if e.get("type") == "native_condition_signaled"],
            ["signalTurnFinished"],
        )

    def test_scene_finish_applies_reverse_counter_before_did_attack_and_signal(self):
        runtime, attacker, opponent = self.make_runtime(is_event=False)
        runtime.state.stage.battle.counter_result = AttackResult(
            damage=25, hp=attacker.current_hp - 25, experience=0, level=0,
            hit=True, critical=False, destroyed=False,
        )

        report = runtime.finish_battle_scene()

        self.assertTrue(report.results.opponent_countered)
        self.assertIsNotNone(report.results.counter_application)
        self.assertEqual(opponent.current_hp, calculate_max_hp(runtime.state, opponent.name) - 50)
        self.assertEqual(attacker.current_hp, calculate_max_hp(runtime.state, attacker.name) - 25)
        self.assertTrue(runtime.state.stage.did_attack)
        self.assertTrue(runtime.state.stage.turn_finished_condition_signaled)

    def test_prepare_waiting_resets_turn_finished_condition_before_next_signal(self):
        runtime, _attacker, _opponent = self.make_runtime(is_event=False)
        runtime.state.stage.turn_finished_condition_signaled = True

        runtime.prepare_waiting_turn_finished()

        self.assertFalse(runtime.state.stage.turn_finished_condition_signaled)
        self.assertEqual(
            runtime.state.scene_events[-1],
            {
                "type": "native_condition_reset",
                "method": "prepareWaitingTurnFinished",
                "condition": "turnFinishedCondition",
                "predicate": False,
            },
        )

    def test_unknown_event_flag_fails_before_hp_or_turn_state_changes(self):
        runtime, _attacker, opponent = self.make_runtime(is_event=False)
        runtime.state.stage.battle.is_event = None
        hp_before = opponent.current_hp

        with self.assertRaisesRegex(ValueError, "isEvent"):
            runtime.finish_battle_scene()

        self.assertEqual(opponent.current_hp, hp_before)
        self.assertFalse(runtime.state.stage.did_attack)
        self.assertFalse(runtime.state.stage.turn_finished_condition_signaled)


class PlayATurnRuntimeWrapperTests(unittest.TestCase):
    def test_play_aturn_preparation_exposes_native_player_dispatch_request(self):
        runtime = HeadlessScenarioRuntime()
        unit = runtime.state.unit("Scout-1")
        pilot = runtime.state.pilot("Luke")
        resolve_pilot_info(pilot)
        unit.pilot_name = pilot.name
        unit.base_stats.max_energy = 101
        unit.current_energy = 90
        pilot.player_controlled = True
        pilot.pp_levels = tuple(range(15))
        pilot.pp_flags = (1,) * 15
        runtime.state.stage.active_unit = unit.name
        runtime.state.stage.is_resuming = False
        runtime.state.stage.did_move = True
        runtime.state.stage.did_attack = True
        runtime.state.stage.did_repair = True
        runtime.state.stage.turn_finished_condition_signaled = True

        report = runtime.prepare_active_unit_turn(auto_play_mode=False)

        self.assertEqual(report.dispatch_selector, "startPlayerTurn")
        self.assertEqual(unit.current_energy, 97)
        self.assertEqual(report.turn_pp_flags_cleared, (5, 8, 13))
        self.assertFalse(runtime.state.stage.did_move)
        self.assertFalse(runtime.state.stage.did_attack)
        self.assertFalse(runtime.state.stage.did_repair)
        self.assertFalse(runtime.state.stage.turn_finished_condition_signaled)
        self.assertEqual(runtime.state.scene_events[-1]["type"], "native_turn_dispatch_requested")
        self.assertEqual(runtime.state.scene_events[-1]["selector"], "startPlayerTurn")


class TurnResultPresentationRuntimeTests(unittest.TestCase):
    def _runtime_with_pilot(self, pilot_name="Luke", will_power=160, pending=40):
        runtime = HeadlessScenarioRuntime()
        pilot = runtime.state.pilot(pilot_name)
        resolve_pilot_info(pilot)
        # This presentation fixture is not testing GameStage.checkGameOver.
        # Keep its Pilot faction explicit in case it enters destroyedUnits.
        pilot.faction = 1
        pilot.will_power = will_power
        pilot.will_power_change = pending
        unit = runtime.state.unit(f"Unit-{pilot_name}")
        unit.pilot_name = pilot.name
        runtime.state.stage.live_units = [unit.name]
        return runtime, unit, pilot

    def test_show_turn_results_commits_clamped_will_and_records_only_real_display_change(self):
        runtime, unit, pilot = self._runtime_with_pilot(will_power=160, pending=40)
        runtime.prepare_waiting_user_touch()

        report = runtime.show_turn_results()

        self.assertEqual(pilot.will_power, 180)
        self.assertEqual(pilot.will_power_change, 0)
        self.assertEqual(report.flushed[0].report.displayed_change, 20)
        self.assertEqual(report.display_requests, (unit.name,))
        types = [event["type"] for event in runtime.state.scene_events]
        self.assertLess(types.index("pilot_will_power_flushed"), types.index("unit_will_power_display_requested"))
        self.assertLess(types.index("unit_will_power_display_requested"), types.index("turn_results_screen_show_requested"))
        self.assertTrue(runtime.state.stage.turn_results_shown)

    def test_special_pilot_pending_will_is_cleared_without_display(self):
        runtime, unit, pilot = self._runtime_with_pilot("Ascard", will_power=150, pending=70)
        runtime.prepare_waiting_user_touch()

        report = runtime.show_turn_results()

        self.assertEqual(pilot.will_power, 150)
        self.assertEqual(pilot.will_power_change, 0)
        self.assertEqual(report.flushed[0].report.displayed_change, 0)
        self.assertEqual(report.display_requests, ())
        self.assertFalse(any(
            event.get("type") == "unit_will_power_display_requested"
            for event in runtime.state.scene_events
        ))

    def test_turn_presentation_waits_for_touch_then_hides_stops_music_and_flushes_events(self):
        runtime, _unit, pilot = self._runtime_with_pilot(will_power=120, pending=15)
        runtime.prepare_waiting_user_touch()
        runtime.show_turn_results()
        event = {
            "source_line": 99,
            "predicate": "timeelapsed",
            "condition_id": 5,
            "subject": {"kind": "unit", "value": "Unit-Luke"},
            "object": None,
            "action": 1,
            "argument": "post_turn_flushed",
            "target_section": None,
        }
        runtime.state.stage.event_set.append(event)
        runtime.state.stage.scene_event_queue.append(event)
        document = parse_scenario("<begin 1>\\n#endchat\\n<end 1>\\n", "turn-results-test")

        waiting = runtime.finish_turn_presentation(document)

        self.assertIsNone(waiting)
        self.assertEqual(runtime.state.stage.scene_event_queue, [event])
        self.assertFalse(runtime.state.stage.turn_presentation_completed)
        self.assertFalse(any(
            item.get("type") == "battle_music_stop_requested"
            for item in runtime.state.scene_events
        ))

        runtime.signal_user_touch()
        self.assertTrue(runtime.wait_for_user_touch())
        report = runtime.finish_turn_presentation(document)

        self.assertIsNotNone(report)
        self.assertEqual(report.hidden_units, ("Unit-Luke",))
        self.assertTrue(report.battle_screen_cleared)
        self.assertTrue(report.battle_music_stop_requested)
        self.assertTrue(report.event_flush.completed)
        self.assertEqual(runtime.state.stage.scene_event_queue, [])
        self.assertIn("post_turn_flushed", runtime.state.flags)
        self.assertEqual(pilot.will_power_change, 0)
        events = [item["type"] for item in runtime.state.scene_events]
        hide_index = events.index("turn_result_screen_hide_requested")
        clear_index = events.index("turn_result_battle_reference_clear_requested")
        music_index = events.index("battle_music_stop_requested")
        dispatch_index = events.index("event_dispatched")
        complete_index = events.index("turn_presentation_completed")
        self.assertLess(hide_index, clear_index)
        self.assertLess(clear_index, music_index)
        self.assertLess(music_index, dispatch_index)
        self.assertLess(dispatch_index, complete_index)
        self.assertTrue(runtime.state.stage.turn_presentation_completed)

    def test_touch_signal_requires_prepared_wait_and_displayed_results(self):
        runtime = HeadlessScenarioRuntime()
        with self.assertRaisesRegex(ValueError, "prepareWaitingUserTouch"):
            runtime.signal_user_touch()

        runtime.prepare_waiting_user_touch()
        with self.assertRaisesRegex(ValueError, "showTurnResults"):
            runtime.signal_user_touch()

    def test_show_turn_results_requires_prepared_user_touch_condition(self):
        runtime = HeadlessScenarioRuntime()
        with self.assertRaisesRegex(ValueError, "prepareWaitingUserTouch"):
            runtime.show_turn_results()

    def test_completed_presentation_cannot_be_replayed(self):
        runtime = HeadlessScenarioRuntime()
        runtime.prepare_waiting_user_touch()
        runtime.show_turn_results()
        runtime.signal_user_touch()
        document = parse_scenario("<begin 1>\\n#endchat\\n<end 1>\\n", "turn-results-empty")
        runtime.finish_turn_presentation(document)

        with self.assertRaisesRegex(ValueError, "already completed"):
            runtime.finish_turn_presentation(document)


class BattleResourceAndFinishTurnIntegrationTests(unittest.TestCase):
    def make_runtime(self, *, weapon_index=0, did_attack=True, counter_damage=-1):
        runtime = HeadlessScenarioRuntime()
        attacker = runtime.state.unit("Tianerx")
        attacker.unit_info_name = "Tianerx Optimus"
        resolve_unit_info(attacker)
        attacker.weapon_info_set = "tianerx_optimus"
        attacker.num_weapons = 6
        attacker.ammo = (-1, -1, -1, -1, -1, 2)
        attacker.current_energy = 250

        attacker_pilot = runtime.state.pilot("Tiana")
        resolve_pilot_info(attacker_pilot)
        attacker_pilot.faction = 0
        attacker_pilot.player_controlled = True
        attacker_pilot.will_power_change = 0
        attacker_pilot.unit_name = attacker.name
        attacker.pilot_name = attacker_pilot.name

        opponent = runtime.state.unit("Opponent")
        opponent.unit_info_name = "PyroKnight"
        resolve_unit_info(opponent)
        opponent.current_hp = 1000
        opponent.min_hp = 0
        opponent.current_energy = calculate_max_energy(runtime.state, opponent.name)
        opponent_pilot = runtime.state.pilot("Luke")
        resolve_pilot_info(opponent_pilot)
        opponent_pilot.faction = 1
        opponent_pilot.player_controlled = False
        opponent_pilot.will_power_change = 0
        opponent_pilot.unit_name = opponent.name
        opponent.pilot_name = opponent_pilot.name

        runtime.state.stage.live_units = [attacker.name, opponent.name]
        runtime.state.stage.active_unit = attacker.name
        runtime.state.stage.active_weapon = weapon_index
        runtime.state.stage.did_attack = did_attack
        runtime.state.stage.did_move = False
        runtime.state.stage.did_repair = False
        runtime.state.stage.turn_finished_condition_signaled = False
        runtime.state.stage.battle = BattleState(
            attack_unit=attacker.name,
            attack_weapon=weapon_index,
            opponent_unit=opponent.name,
            attack_result=AttackResult(
                damage=0, hp=1000, experience=0, level=0,
                hit=False, critical=False, destroyed=False,
            ),
            counter_result=AttackResult(
                damage=counter_damage, hp=1000, experience=0, level=0,
                hit=False, critical=False, destroyed=False,
            ),
            is_event=False,
        )
        document = parse_scenario("<begin 1>\n<end 1>\n", "turn-combat-branch")
        return runtime, document, attacker, opponent, attacker_pilot, opponent_pilot

    def test_primary_battle_show_scene_resource_step_consumes_ammo_energy_and_will_once(self):
        runtime, _doc, attacker, _opponent, pilot, _opponent_pilot = self.make_runtime(
            weapon_index=5, did_attack=True
        )

        report = runtime.consume_primary_battle_weapon_resources()

        self.assertEqual(report.weapon_name, "Arch Thunder")
        self.assertEqual((report.ammo_before, report.ammo_after), (2, 1))
        self.assertEqual((report.energy_before, report.energy_after), (250, 100))
        self.assertEqual(report.will_power_change_delta, -15)
        self.assertEqual(attacker.ammo[5], 1)
        self.assertEqual(attacker.current_energy, 100)
        self.assertEqual(pilot.will_power_change, -15)
        self.assertTrue(runtime.state.stage.battle.primary_weapon_resources_consumed)
        event = runtime.state.scene_events[-1]
        self.assertEqual(event["type"], "battle_primary_weapon_resources_consumed")
        self.assertEqual(event["method"], "Unit.usedWeapon:")

        with self.assertRaisesRegex(ValueError, "already consumed"):
            runtime.consume_primary_battle_weapon_resources()
        self.assertEqual(attacker.ammo[5], 1)
        self.assertEqual(pilot.will_power_change, -15)

    def test_primary_resource_step_requires_precomputed_battle_result(self):
        runtime, _doc, attacker, _opponent, pilot, _opponent_pilot = self.make_runtime(
            weapon_index=5
        )
        battle = runtime.state.stage.battle
        battle.attack_result.damage = None
        before = (attacker.ammo, attacker.current_energy, pilot.will_power_change)

        with self.assertRaisesRegex(ValueError, "must be calculated"):
            runtime.consume_primary_battle_weapon_resources()

        self.assertEqual(
            (attacker.ammo, attacker.current_energy, pilot.will_power_change),
            before,
        )
        self.assertFalse(battle.primary_weapon_resources_consumed)

    def test_finish_turn_waits_for_scene_signal_before_selecting_combat_branch(self):
        runtime, document, _attacker, _opponent, pilot, _opponent_pilot = self.make_runtime(
            weapon_index=0, did_attack=True
        )
        runtime.consume_primary_battle_weapon_resources()
        before = pilot.will_power_change

        waiting = runtime.finish_turn_combat_branch(document)

        self.assertIsNone(waiting)
        self.assertEqual(pilot.will_power_change, before)
        self.assertFalse(any(
            event.get("type") == "finish_turn_combat_branch_selected"
            for event in runtime.state.scene_events
        ))

    def test_normal_attack_after_signal_composes_existing_battle_finish(self):
        runtime, document, attacker, _opponent, _pilot, _opponent_pilot = self.make_runtime(
            weapon_index=0, did_attack=True
        )
        runtime.consume_primary_battle_weapon_resources()
        runtime.state.stage.turn_finished_condition_signaled = True

        report = runtime.finish_turn_combat_branch(document)

        self.assertIsNotNone(report)
        self.assertEqual(report.branch.dispatch_selector, "finishBattle")
        self.assertTrue(report.branch.supported_here)
        self.assertTrue(report.resource_costs_verified)
        self.assertIsNotNone(report.battle_finish)
        self.assertTrue(report.battle_finish.completed)
        self.assertEqual(
            runtime.state.scene_events[-1]["type"],
            "finish_battle_completed_from_finish_turn",
        )

    def test_area_attack_after_signal_dispatches_native_finish_area_attack(self):
        runtime, document, attacker, opponent, pilot, _opponent_pilot = self.make_runtime(
            weapon_index=5, did_attack=True
        )
        # GameStage.areaAttack is not a Battle.showBattleScene attack. Its
        # resource call is tracked on GameStage after the producer has queued
        # the native area results.
        runtime.state.stage.battle = None
        runtime.state.stage.area_attack_resources_consumed = True
        runtime.state.stage.area_attack_resource_unit = attacker.name
        runtime.state.stage.area_attack_resource_weapon = 5
        runtime.state.stage.is_game_over = False
        runtime.queue_area_attack_result(
            opponent.name,
            AttackResult(
                damage=10, hp=990, experience=35, level=0,
                hit=True, critical=False, destroyed=False,
                native_word_0x14=0,
                native_word_0x18=0,
                native_word_0x1c=0,
                native_word_0x20=0,
                native_word_0x24=0,
                native_word_0x28=0,
                native_word_0x2c=0,
            ),
        )
        runtime.state.stage.turn_finished_condition_signaled = True

        report = runtime.finish_turn_combat_branch(document)

        self.assertIsNotNone(report)
        self.assertEqual(report.branch.dispatch_selector, "finishAreaAttack")
        self.assertTrue(report.branch.supported_here)
        self.assertIsNone(runtime.state.stage.battle)
        self.assertIsNone(report.battle_finish)
        self.assertTrue(report.resource_costs_verified)
        self.assertIsNotNone(report.area_attack_finish)
        self.assertTrue(report.area_attack_finish.completed)
        self.assertEqual(
            report.area_attack_finish.total_experience_before_pilot, 35
        )
        self.assertEqual(opponent.current_hp, 990)
        self.assertEqual(runtime.state.stage.area_attack_results, [])
        self.assertEqual(pilot.will_power_change, 0)
        self.assertEqual(
            runtime.state.scene_events[-1]["type"],
            "finish_area_attack_completed_from_finish_turn",
        )

    def test_area_finish_turn_stays_fail_closed_when_game_over_is_unknown(self):
        runtime, document, _attacker, opponent, _pilot, _opponent_pilot = self.make_runtime(
            weapon_index=5, did_attack=True
        )
        runtime.state.stage.battle = None
        runtime.state.stage.area_attack_resources_consumed = True
        runtime.state.stage.area_attack_resource_unit = runtime.state.stage.active_unit
        runtime.state.stage.area_attack_resource_weapon = 5
        runtime.queue_area_attack_result(
            opponent.name,
            AttackResult(
                damage=10, hp=990, experience=35, level=0,
                hit=True, critical=False, destroyed=False,
                native_word_0x14=0,
                native_word_0x18=0,
                native_word_0x1c=0,
                native_word_0x20=0,
                native_word_0x24=0,
                native_word_0x28=0,
                native_word_0x2c=0,
            ),
        )
        runtime.state.stage.is_game_over = None
        runtime.state.stage.turn_finished_condition_signaled = True

        report = runtime.finish_turn_combat_branch(document)

        self.assertIsNotNone(report)
        self.assertEqual(report.branch.dispatch_selector, "finishAreaAttack")
        self.assertFalse(report.branch.supported_here)
        self.assertIsNotNone(report.area_attack_finish)
        self.assertFalse(report.area_attack_finish.completed)
        self.assertIn("isGameOver is unresolved", report.unsupported_reason)
        self.assertEqual(runtime.state.stage.area_attack_results[0].unit_name, opponent.name)
        self.assertEqual(opponent.current_hp, 1000)

    def test_area_finish_turn_requires_primary_resource_step_before_dispatch(self):
        runtime, document, _attacker, opponent, _pilot, _opponent_pilot = self.make_runtime(
            weapon_index=5, did_attack=True
        )
        runtime.state.stage.battle = None
        runtime.queue_area_attack_result(
            opponent.name,
            AttackResult(
                damage=10, hp=990, experience=35, level=0,
                hit=True, critical=False, destroyed=False,
                native_word_0x14=0,
                native_word_0x18=0,
                native_word_0x1c=0,
                native_word_0x20=0,
                native_word_0x24=0,
                native_word_0x28=0,
                native_word_0x2c=0,
            ),
        )
        runtime.state.stage.is_game_over = False
        runtime.state.stage.turn_finished_condition_signaled = True

        report = runtime.finish_turn_combat_branch(document)

        self.assertIsNotNone(report)
        self.assertTrue(report.branch.supported_here)
        self.assertFalse(report.resource_costs_verified)
        self.assertIn("Unit.usedWeapon", report.unsupported_reason)
        self.assertEqual(len(runtime.state.stage.area_attack_results), 1)
        self.assertEqual(opponent.current_hp, 1000)

    def test_countered_attack_is_not_finalized_without_reverse_resource_use(self):
        runtime, document, attacker, _opponent, pilot, _opponent_pilot = self.make_runtime(
            weapon_index=0, did_attack=True, counter_damage=0
        )
        runtime.consume_primary_battle_weapon_resources()
        runtime.state.stage.turn_finished_condition_signaled = True
        before = (attacker.ammo, attacker.current_energy, pilot.will_power_change)

        report = runtime.finish_turn_combat_branch(document)

        self.assertIsNotNone(report)
        self.assertEqual(report.branch.dispatch_selector, "finishBattle")
        self.assertFalse(report.resource_costs_verified)
        self.assertIsNone(report.battle_finish)
        self.assertIn("reverse-counter", report.unsupported_reason)
        self.assertEqual(
            (attacker.ammo, attacker.current_energy, pilot.will_power_change),
            before,
        )



class PrimaryBattleAttackCompositionTests(unittest.TestCase):
    def make_runtime(self):
        runtime = HeadlessScenarioRuntime()
        attacker = runtime.state.unit("Tianerx Optimus")
        attacker.unit_info_name = "Tianerx Optimus"
        resolve_unit_info(attacker)
        attacker.weapon_info_set = "tianerx_optimus"
        attacker.num_weapons = 6
        attacker.attack_adjust = 17
        attacker.ammo = (9, 8, 7, 6, 5, -1)
        attacker.current_energy = 300
        attacker.current_hp = 2500
        attacker.min_hp = 0
        attacker.cell_position = Position(0, 0)
        attacker_pilot = runtime.state.pilot("Tiana")
        resolve_pilot_info(attacker_pilot)
        attacker_pilot.level = 11
        attacker_pilot.experience = 850
        attacker_pilot.will_power = 113
        attacker_pilot.will_power_change = 0
        attacker_pilot.unit_name = attacker.name
        attacker.pilot_name = attacker_pilot.name

        defender = runtime.state.unit("Inishiard")
        defender.unit_info_name = "Inishiard"
        resolve_unit_info(defender)
        defender.current_hp = 2500
        defender.min_hp = 0
        defender.cell_position = Position(1, 0)
        defender_pilot = runtime.state.pilot("Luke")
        resolve_pilot_info(defender_pilot)
        defender_pilot.level = 8
        defender_pilot.experience = 700
        defender_pilot.will_power = 91
        defender_pilot.will_power_change = 0
        defender_pilot.unit_name = defender.name
        defender.pilot_name = defender_pilot.name

        runtime.state.stage.active_unit = attacker.name
        runtime.state.stage.active_weapon = 0
        runtime.state.stage.did_attack = True
        runtime.state.stage.did_move = False
        runtime.state.stage.did_repair = False
        runtime.state.stage.battle = BattleState(
            attack_unit=attacker.name,
            attack_weapon=0,
            opponent_unit=defender.name,
            counter_weapon=-1,
            attack_result=AttackResult(),
            counter_result=AttackResult(damage=-1),
            is_event=False,
        )
        return runtime, attacker, defender, attacker_pilot

    def test_primary_attack_builder_commits_result_then_unit_used_weapon_resources(self):
        runtime, attacker, defender, pilot = self.make_runtime()
        field_grid = FieldTypeGrid("<primary-test>", 2, 1, (1, 1))
        energy_before = attacker.current_energy
        ammo_before = attacker.ammo
        will_before = pilot.will_power_change

        report = runtime.resolve_primary_battle_attack(
            field_grid,
            hit_die_roll=0,
            critical_die_roll=99,
            counter_weapon=-1,
        )

        self.assertIs(report.result, runtime.state.stage.battle.attack_result)
        self.assertEqual(report.attacker_unit, attacker.name)
        self.assertEqual(report.opponent_unit, defender.name)
        self.assertTrue(report.result.hit)
        self.assertFalse(report.result.critical)
        self.assertEqual(report.resources.weapon_index, 0)
        self.assertEqual(report.resources.ammo_before, ammo_before[0])
        self.assertEqual(report.resources.ammo_after, ammo_before[0] - 1)
        self.assertEqual(attacker.ammo[0], ammo_before[0] - 1)
        self.assertLess(attacker.current_energy, energy_before)
        self.assertEqual(report.resources.will_power_change_delta, 0)
        self.assertEqual(
            pilot.will_power_change,
            will_before + report.resources.will_power_change_delta,
        )
        self.assertTrue(runtime.state.stage.battle.primary_weapon_resources_consumed)

        event_types = [event["type"] for event in runtime.state.scene_events]
        result_index = event_types.index("battle_primary_attack_result_built")
        resource_index = event_types.index("battle_primary_weapon_resources_consumed")
        self.assertLess(result_index, resource_index)
        self.assertEqual(
            runtime.state.scene_events[resource_index]["method"],
            "Unit.usedWeapon:",
        )

    def test_counter_attack_result_is_built_before_defender_unit_used_weapon(self):
        runtime, attacker, defender, _attacker_pilot = self.make_runtime()
        defender.unit_info_name = "Tianerx Optimus"
        resolve_unit_info(defender)
        defender.weapon_info_set = "tianerx_optimus"
        defender.num_weapons = 6
        defender.attack_adjust = 11
        defender.ammo = (4, 4, 4, 4, 4, -1)
        defender.current_energy = 300
        runtime.state.stage.opponent_unit = defender.name
        runtime.state.stage.opponent_weapon = 0
        battle = runtime.state.stage.battle
        battle.attack_result = AttackResult(
            damage=100, hp=2400, experience=50, level=11,
            hit=True, critical=False, destroyed=False,
        )
        battle.primary_weapon_resources_consumed = True
        ammo_before = defender.ammo[0]
        energy_before = defender.current_energy

        report = runtime.resolve_counter_battle_attack(
            FieldTypeGrid("<counter-test>", 2, 1, (1, 1)),
            hit_die_roll=0,
            critical_die_roll=99,
        )

        self.assertIsNotNone(report)
        self.assertEqual(report.attacker_unit, defender.name)
        self.assertEqual(report.opponent_unit, attacker.name)
        self.assertEqual(report.weapon_index, 0)
        self.assertIs(report.result, battle.counter_result)
        self.assertTrue(report.result.hit)
        self.assertEqual(report.resources.ammo_before, ammo_before)
        self.assertEqual(report.resources.ammo_after, ammo_before - 1)
        self.assertEqual(defender.ammo[0], ammo_before - 1)
        self.assertLess(defender.current_energy, energy_before)
        self.assertTrue(battle.counter_weapon_resources_consumed)

        event_types = [event["type"] for event in runtime.state.scene_events]
        result_index = event_types.index("battle_counter_attack_result_built")
        resource_index = event_types.index("battle_counter_weapon_resources_consumed")
        self.assertLess(result_index, resource_index)

    def test_counter_is_skipped_when_primary_result_destroyed_target(self):
        runtime, _attacker, defender, _pilot = self.make_runtime()
        defender.unit_info_name = "Tianerx Optimus"
        resolve_unit_info(defender)
        defender.weapon_info_set = "tianerx_optimus"
        defender.num_weapons = 6
        defender.ammo = (4, 4, 4, 4, 4, -1)
        defender.current_energy = 300
        runtime.state.stage.opponent_weapon = 0
        battle = runtime.state.stage.battle
        battle.primary_weapon_resources_consumed = True
        battle.attack_result.destroyed = True
        before = (defender.ammo, defender.current_energy)

        report = runtime.resolve_counter_battle_attack(
            FieldTypeGrid("<destroyed-counter>", 2, 1, (1, 1)),
            hit_die_roll=0,
            critical_die_roll=99,
        )

        self.assertIsNone(report)
        self.assertEqual(battle.counter_result.damage, -1)
        self.assertEqual((defender.ammo, defender.current_energy), before)
        self.assertFalse(battle.counter_weapon_resources_consumed)

    def test_counter_is_skipped_when_no_opponent_weapon_was_selected(self):
        runtime, _attacker, defender, _pilot = self.make_runtime()
        defender.weapon_info_set = "tianerx_optimus"
        defender.num_weapons = 6
        defender.ammo = (4, 4, 4, 4, 4, -1)
        runtime.state.stage.opponent_weapon = -1
        battle = runtime.state.stage.battle
        battle.primary_weapon_resources_consumed = True
        battle.attack_result.destroyed = False
        before = defender.ammo

        report = runtime.resolve_counter_battle_attack(
            FieldTypeGrid("<no-counter>", 2, 1, (1, 1)),
            hit_die_roll=0,
            critical_die_roll=99,
        )

        self.assertIsNone(report)
        self.assertEqual(battle.counter_result.damage, -1)
        self.assertEqual(defender.ammo, before)
        self.assertFalse(battle.counter_weapon_resources_consumed)

    def test_counter_attack_fails_closed_for_missing_energy_after_native_table_resolution(self):
        runtime, _attacker, defender, _pilot = self.make_runtime()
        runtime.state.stage.opponent_weapon = 0
        battle = runtime.state.stage.battle
        battle.primary_weapon_resources_consumed = True
        battle.attack_result.destroyed = False
        before = (battle.counter_result, defender.ammo, defender.current_energy)

        with self.assertRaisesRegex(ValueError, "current energy is unknown"):
            runtime.resolve_counter_battle_attack(
                FieldTypeGrid("<unsupported-counter>", 2, 1, (1, 1)),
                hit_die_roll=0,
                critical_die_roll=99,
            )

        self.assertIs(battle.counter_result, before[0])
        self.assertEqual((defender.ammo, defender.current_energy), before[1:])

    def test_completed_primary_and_counter_calls_reach_finish_battle_after_scene_signal(self):
        runtime, attacker, defender, _attacker_pilot = self.make_runtime()
        defender.unit_info_name = "Tianerx Optimus"
        resolve_unit_info(defender)
        defender.weapon_info_set = "tianerx_optimus"
        defender.num_weapons = 6
        defender.attack_adjust = 11
        defender.ammo = (4, 4, 4, 4, 4, -1)
        defender.current_energy = 300
        runtime.state.stage.opponent_unit = defender.name
        runtime.state.stage.opponent_weapon = 0

        primary = runtime.state.stage.battle
        primary.attack_result = AttackResult(
            damage=100, hp=2400, experience=50, level=11,
            hit=True, critical=False, destroyed=False,
        )
        runtime.consume_primary_battle_weapon_resources()
        counter = runtime.resolve_counter_battle_attack(
            FieldTypeGrid("<counter-finalize>", 2, 1, (1, 1)),
            hit_die_roll=0,
            critical_die_roll=99,
        )
        self.assertIsNotNone(counter)
        self.assertTrue(primary.counter_weapon_resources_consumed)
        runtime.state.stage.turn_finished_condition_signaled = True
        document = parse_scenario("<begin 1>\n<end 1>\n", "normal-counter-finish-turn")

        finish = runtime.finish_turn_combat_branch(document)

        self.assertIsNotNone(finish)
        self.assertEqual(finish.branch.dispatch_selector, "finishBattle")
        self.assertTrue(finish.resource_costs_verified)
        self.assertIsNotNone(finish.battle_finish)
        self.assertIn(
            "finish_battle_completed_from_finish_turn",
            [event["type"] for event in runtime.state.scene_events],
        )

    def test_primary_attack_builder_rejects_area_weapon_before_mutating_battle(self):
        runtime, attacker, defender, pilot = self.make_runtime()
        runtime.state.stage.battle.attack_weapon = 5
        before = (
            runtime.state.stage.battle.attack_result,
            attacker.ammo,
            attacker.current_energy,
            pilot.will_power_change,
        )

        with self.assertRaisesRegex(ValueError, "weapons 0..4"):
            runtime.resolve_primary_battle_attack(
                FieldTypeGrid("<primary-area>", 2, 1, (1, 1)),
                hit_die_roll=0,
                critical_die_roll=99,
            )

        self.assertIs(runtime.state.stage.battle.attack_result, before[0])
        self.assertEqual(
            (attacker.ammo, attacker.current_energy, pilot.will_power_change),
            before[1:],
        )


class EventAttackFinishTests(unittest.TestCase):
    def make_runtime(self, *, destroyed: bool):
        runtime = HeadlessScenarioRuntime()
        attacker = UnitState(name="Attacker")
        defender = UnitState(name="Defender", stored_item="Fire Jewel")
        runtime.state.units[attacker.name] = attacker
        runtime.state.units[defender.name] = defender
        runtime.state.stage.live_units[:] = [attacker.name, defender.name]
        runtime.state.stage.map_units[:] = [attacker.name, defender.name]
        runtime.state.stage.did_attack = False
        runtime.state.stage.battle = BattleState(
            attack_unit=attacker.name,
            attack_weapon=0,
            opponent_unit=defender.name,
            counter_weapon=-1,
            attack_result=AttackResult(
                damage=1200 if destroyed else 120,
                hp=0 if destroyed else 880,
                experience=0,
                level=0,
                hit=True,
                critical=False,
                destroyed=destroyed,
            ),
            counter_result=AttackResult(damage=-1),
            is_event=True,
        )
        runtime.prepare_waiting_user_touch()
        # The event-Battle UI callback signals userTouchCondition directly;
        # ordinary signal_user_touch() belongs to the showTurnResults turn flow.
        runtime.state.stage.user_touch_condition_signaled = True
        document = parse_scenario(
            "<begin 1>\\n<end 1>\\n", "event-attack-finish.txt"
        )
        return runtime, document, attacker, defender

    def test_surviving_event_attack_only_checks_game_over_and_clears_battle(self):
        runtime, document, attacker, defender = self.make_runtime(destroyed=False)
        battle = runtime.state.stage.battle
        hp_before = defender.current_hp
        did_attack_before = runtime.state.stage.did_attack

        report = runtime.finish_event_attack(document)

        self.assertIsNotNone(report)
        self.assertFalse(report.destroyed)
        self.assertIsNone(report.kill_event)
        self.assertIsNone(runtime.state.stage.battle)
        self.assertTrue(report.battle_cleared)
        self.assertEqual(defender.current_hp, hp_before)
        self.assertEqual(runtime.state.stage.live_units, [attacker.name, defender.name])
        self.assertEqual(runtime.state.stage.did_attack, did_attack_before)
        self.assertFalse(runtime.state.stage.is_game_over)
        self.assertTrue(any(
            event.get("method") == "finishEventAttack"
            for event in runtime.state.scene_events
        ))
        self.assertIsNotNone(battle)

    def test_destroyed_event_attack_runs_crash_kill_transition_before_clearing_battle(self):
        runtime, document, attacker, defender = self.make_runtime(destroyed=True)
        runtime.state.units[attacker.name].stored_item = None
        runtime.state.stage.battle.attack_result.destroyed = True

        report = runtime.finish_event_attack(document)

        self.assertIsNotNone(report)
        self.assertTrue(report.destroyed)
        self.assertIsNotNone(report.kill_event)
        self.assertTrue(report.kill_event.completed)
        self.assertEqual(report.kill_event.returned_item_name, "Fire Jewel")
        self.assertEqual(runtime.state.stage.destroyed_units, [defender.name])
        self.assertNotIn(defender.name, runtime.state.stage.live_units)
        self.assertNotIn("Fire Jewel", runtime.state.stage.temp_item_bag)
        self.assertIsNone(runtime.state.stage.battle)
        event_types = [event["type"] for event in runtime.state.scene_events]
        self.assertIn("unit_crash_animation_requested", event_types)
        self.assertIn("event_attack_finished", event_types)

    def test_finish_event_attack_waits_for_user_touch(self):
        runtime, document, _attacker, _defender = self.make_runtime(destroyed=False)
        runtime.state.stage.user_touch_condition_signaled = False
        battle = runtime.state.stage.battle

        report = runtime.finish_event_attack(document)

        self.assertIsNone(report)
        self.assertIs(runtime.state.stage.battle, battle)

    def test_finish_event_attack_rejects_regular_battle_without_mutation(self):
        runtime, document, _attacker, _defender = self.make_runtime(destroyed=False)
        runtime.state.stage.battle.is_event = False
        battle = runtime.state.stage.battle

        with self.assertRaisesRegex(ValueError, "Battle.isEvent"):
            runtime.finish_event_attack(document)

        self.assertIs(runtime.state.stage.battle, battle)
        self.assertFalse(runtime.state.stage.destroyed_units)



class FinishTurnPipelineTests(unittest.TestCase):
    def make_runtime(self):
        runtime = HeadlessScenarioRuntime()
        unit = UnitState(
            name="Mover",
            cell_position=Position(4, 5),
            action_gauge=10000.0,
        )
        runtime.state.units[unit.name] = unit
        stage = runtime.state.stage
        stage.active_unit = unit.name
        stage.live_units[:] = [unit.name]
        stage.map_units[:] = [unit.name]
        stage.did_move = True
        stage.did_attack = False
        stage.did_repair = False
        stage.active_weapon = None
        stage.turn_finished_condition_signaled = True
        return runtime, unit

    def test_finish_turn_composes_combat_accounting_and_user_touch_in_native_order(self):
        runtime, unit = self.make_runtime()
        document = parse_scenario(
            "<begin 1>\n<end 1>\n", "finish-turn-pipeline"
        )

        report = runtime.finish_turn_before_user_touch(document)

        self.assertIsNotNone(report)
        assert report is not None
        self.assertTrue(report.completed)
        self.assertTrue(report.awaiting_user_touch)
        self.assertIsNone(report.unsupported_reason)
        self.assertFalse(report.combat.branch.did_attack)
        self.assertIsNone(report.combat.branch.dispatch_selector)
        self.assertEqual(report.unit_effects.active_unit, "Mover")
        self.assertEqual(report.unit_effects.action_gauge_cost, 8000.0)
        self.assertEqual(report.unit_effects.action_gauge_after, 2000.0)
        self.assertEqual(unit.action_gauge, 2000.0)
        self.assertIsNotNone(report.turn_results)
        self.assertEqual(report.turn_results.flushed, ())
        self.assertTrue(runtime.state.stage.user_touch_wait_prepared)
        self.assertTrue(runtime.state.stage.turn_results_shown)
        self.assertFalse(runtime.state.stage.user_touch_condition_signaled)
        self.assertFalse(runtime.wait_for_user_touch())

        events = runtime.state.scene_events
        event_types = [event["type"] for event in events]
        expected = [
            "finish_turn_combat_branch_selected",
            "finish_turn_unit_accounting_applied",
            "native_condition_reset",
            "turn_results_screen_show_requested",
            "finish_turn_waiting_for_user_touch",
        ]
        positions = [event_types.index(kind) for kind in expected]
        self.assertEqual(positions, sorted(positions))
        waiting = events[positions[-1]]
        self.assertEqual(waiting["method"], "waitForUserTouch")
        self.assertFalse(waiting["blocking_wait_simulated"])

        runtime.signal_user_touch()
        presentation = runtime.finish_turn_presentation(document)

        self.assertIsNotNone(presentation)
        assert presentation is not None
        self.assertTrue(presentation.battle_screen_cleared)
        self.assertTrue(presentation.battle_music_stop_requested)
        self.assertTrue(
            presentation.event_flush.completed,
            (
                presentation.event_flush.stopped_reason,
                presentation.event_flush.diagnostics,
                runtime.state.stage.is_game_over,
                runtime.state.stage.next_scenario_name,
                runtime.state.stage.ending_name,
                runtime.state.stage.stop_command,
                list(runtime.state.stage.scene_event_queue),
            ),
        )
        self.assertTrue(runtime.state.stage.turn_presentation_completed)
        final_events = [event["type"] for event in runtime.state.scene_events]
        self.assertLess(
            final_events.index("turn_result_screen_hide_requested"),
            final_events.index("battle_music_stop_requested"),
        )
        self.assertLess(
            final_events.index("battle_music_stop_requested"),
            final_events.index("turn_presentation_completed"),
        )

    def test_completed_turn_can_be_followed_by_a_second_finish_turn(self):
        from tools.turn_progression import prepare_active_unit_turn

        runtime, unit = self.make_runtime()
        unit.current_energy = 100
        unit.base_stats.max_energy = 100
        document = parse_scenario(
            "<begin 1>\n<end 1>\n", "finish-turn-two-cycles"
        )

        first = runtime.finish_turn_before_user_touch(document)
        self.assertIsNotNone(first)
        self.assertTrue(first.completed)
        runtime.signal_user_touch()
        first_presentation = runtime.finish_turn_presentation(document)
        self.assertIsNotNone(first_presentation)
        self.assertTrue(runtime.state.stage.turn_presentation_completed)

        # Duplicate invocation in the same completed turn is still rejected.
        with self.assertRaisesRegex(ValueError, "already been prepared"):
            runtime.finish_turn_before_user_touch(document)

        runtime.prepare_waiting_turn_finished()
        runtime.state.stage.is_resuming = False
        next_turn = prepare_active_unit_turn(runtime.state)
        self.assertEqual(next_turn.dispatch_selector, "runNonPlayerTurn")
        self.assertFalse(runtime.state.stage.user_touch_wait_prepared)
        self.assertFalse(runtime.state.stage.turn_results_shown)
        self.assertFalse(runtime.state.stage.turn_presentation_completed)
        self.assertFalse(runtime.state.stage.user_touch_condition_signaled)

        # Simulate the second turn's native action callback signal.
        runtime.state.stage.turn_finished_condition_signaled = True
        second = runtime.finish_turn_before_user_touch(document)
        self.assertIsNotNone(second)
        self.assertTrue(second.completed)
        self.assertTrue(second.awaiting_user_touch)
        runtime.signal_user_touch()
        second_presentation = runtime.finish_turn_presentation(document)
        self.assertIsNotNone(second_presentation)
        self.assertTrue(runtime.state.stage.turn_presentation_completed)

    def test_finish_turn_pipeline_waits_for_turn_finished_signal(self):
        runtime, unit = self.make_runtime()
        runtime.state.stage.turn_finished_condition_signaled = False
        document = parse_scenario(
            "<begin 1>\n<end 1>\n", "finish-turn-not-signaled"
        )

        report = runtime.finish_turn_before_user_touch(document)

        self.assertIsNone(report)
        self.assertEqual(unit.action_gauge, 10000.0)
        self.assertFalse(runtime.state.stage.user_touch_wait_prepared)
        self.assertFalse(runtime.state.stage.turn_results_shown)
        self.assertEqual(runtime.state.scene_events, [])

    def test_finish_turn_pipeline_rejects_a_second_pre_touch_pass(self):
        runtime, _unit = self.make_runtime()
        runtime.state.stage.user_touch_wait_prepared = True
        document = parse_scenario(
            "<begin 1>\n<end 1>\n", "finish-turn-repeat"
        )

        with self.assertRaisesRegex(ValueError, "already been prepared"):
            runtime.finish_turn_before_user_touch(document)

        self.assertEqual(runtime.state.scene_events, [])




class ProvokingBattleHandoffTests(unittest.TestCase):
    def make_runtime(self):
        runtime = HeadlessScenarioRuntime()
        active = runtime._unit("Hero")
        opponent = runtime._unit("Enemy")
        runtime.state.stage.active_unit = active.name
        runtime.state.stage.opponent_unit = opponent.name
        runtime.state.stage.active_weapon = 2
        runtime.state.stage.opponent_weapon = -1
        runtime.state.stage.turn_finished_condition_signaled = False
        return runtime

    @staticmethod
    def document():
        return parse_scenario(
            "<begin 1>\n<end 1>\n", "process-provoking"
        )

    def test_provokedwith_event_can_cancel_battle_and_signal_turn_finished(self):
        runtime = self.make_runtime()
        event = {
            "source_line": 17,
            "predicate": "provokedwith",
            "condition_id": 1,
            "subject": {"kind": "unit", "value": "Enemy"},
            "object": {"kind": "unit", "value": "Hero"},
            "action": 1,
            "argument": "sys_battledisagreed",
        }
        runtime.state.stage.event_set.append(event)

        worker = runtime.process_provoking(self.document())

        self.assertTrue(worker.completed)
        self.assertEqual(worker.matched_event_lines, (17,))
        self.assertTrue(worker.main_thread_callback_requested)
        self.assertIn("sys_battledisagreed", runtime.state.flags)
        self.assertNotIn(event, runtime.state.stage.event_set)
        self.assertEqual(runtime.state.stage.scene_event_queue, [])

        finished = runtime.finished_provoking(worker)

        self.assertTrue(finished.disagreed_flag_present)
        self.assertEqual(finished.dispatch_selector, "signalTurnFinished")
        self.assertTrue(finished.turn_finished_condition_signaled)
        self.assertIsNone(finished.battle_entry)
        self.assertIsNone(runtime.state.stage.battle)
        event_types = [record["type"] for record in runtime.state.scene_events]
        self.assertLess(
            event_types.index("provoked_events_collected"),
            event_types.index("provoking_scene_events_flushed"),
        )
        self.assertLess(
            event_types.index("provoking_scene_events_flushed"),
            event_types.index("native_main_thread_selector_requested"),
        )
        self.assertLess(
            event_types.index("native_main_thread_selector_requested"),
            event_types.index("native_condition_signaled"),
        )

    def test_no_disagreement_flag_enters_battle_with_native_weapon_arguments(self):
        runtime = self.make_runtime()

        worker = runtime.process_provoking(self.document())

        self.assertTrue(worker.completed)
        self.assertEqual(worker.matched_event_lines, ())
        finished = runtime.finished_provoking(worker)

        self.assertFalse(finished.disagreed_flag_present)
        self.assertEqual(finished.dispatch_selector, "enterBattle")
        self.assertFalse(finished.turn_finished_condition_signaled)
        self.assertIsNotNone(finished.battle_entry)
        assert finished.battle_entry is not None
        self.assertTrue(finished.battle_entry.battle_created)
        self.assertTrue(finished.battle_entry.battle_scene_requested)
        battle = runtime.state.stage.battle
        self.assertIsNotNone(battle)
        assert battle is not None
        self.assertEqual(battle.attack_unit, "Hero")
        self.assertEqual(battle.attack_weapon, 2)
        self.assertEqual(battle.opponent_unit, "Enemy")
        self.assertEqual(battle.counter_weapon, -1)
        self.assertFalse(battle.is_event)

        events = runtime.state.scene_events
        event_types = [event["type"] for event in events]
        self.assertEqual(event_types.count("unit_formation_dismiss_requested"), 2)
        self.assertLess(
            event_types.index("native_main_thread_selector_requested"),
            event_types.index("unit_formation_dismiss_requested"),
        )
        self.assertLess(
            event_types.index("unit_formation_dismiss_requested"),
            event_types.index("battle_initialized"),
        )
        self.assertLess(
            event_types.index("battle_initialized"),
            event_types.index("battle_scene_requested"),
        )

    def test_continuation_composes_finished_provoking_into_battle_scene(self):
        helper = PrimaryBattleAttackCompositionTests()
        runtime, attacker, defender, pilot = helper.make_runtime()
        stage = runtime.state.stage
        stage.battle = None
        stage.opponent_unit = defender.name
        stage.opponent_weapon = -1
        stage.live_units[:] = [attacker.name, defender.name]
        stage.map_units[:] = [attacker.name, defender.name]
        stage.did_move = False
        stage.did_attack = False
        stage.did_repair = False
        stage.turn_finished_condition_signaled = False
        pilot.player_controlled = True
        pilot.faction = 0
        runtime.state.pilots[defender.pilot_name].faction = 1

        worker = runtime.process_provoking(self.document())
        self.assertTrue(worker.completed)

        handoff = runtime.continue_after_finished_provoking(
            worker,
            FieldTypeGrid("<provoking-battle>", 2, 1, (1, 1)),
            primary_hit_die_roll=0,
            primary_critical_die_roll=99,
        )

        self.assertEqual(
            handoff.finished_provoking.dispatch_selector,
            "enterBattle",
        )
        self.assertIsNotNone(handoff.battle_scene)
        assert handoff.battle_scene is not None
        self.assertTrue(handoff.battle_scene.awaiting_battle_scene_finish)
        self.assertTrue(handoff.awaiting_battle_scene_finish)
        self.assertFalse(handoff.turn_finished_condition_signaled)
        battle = stage.battle
        self.assertIsNotNone(battle)
        assert battle is not None
        self.assertIs(battle.attack_result, handoff.battle_scene.primary_attack.result)
        self.assertTrue(battle.primary_weapon_resources_consumed)
        self.assertFalse(battle.counter_weapon_resources_consumed)
        event_types = [event["type"] for event in runtime.state.scene_events]
        self.assertLess(
            event_types.index("native_main_thread_selector_requested"),
            event_types.index("battle_initialized"),
        )
        self.assertLess(
            event_types.index("battle_initialized"),
            event_types.index("battle_show_battle_scene_started"),
        )
        self.assertLess(
            event_types.index("battle_primary_weapon_resources_consumed"),
            event_types.index("battle_animation_requested"),
        )

    def test_continuation_takes_disagreement_signal_branch_without_battle_inputs(self):
        runtime = self.make_runtime()
        event = {
            "source_line": 23,
            "predicate": "provokedwith",
            "condition_id": 1,
            "subject": {"kind": "unit", "value": "Enemy"},
            "object": {"kind": "unit", "value": "Hero"},
            "action": 1,
            "argument": "sys_battledisagreed",
        }
        runtime.state.stage.event_set.append(event)
        worker = runtime.process_provoking(self.document())
        self.assertTrue(worker.completed)

        handoff = runtime.continue_after_finished_provoking(worker)

        self.assertEqual(
            handoff.finished_provoking.dispatch_selector,
            "signalTurnFinished",
        )
        self.assertIsNone(handoff.battle_scene)
        self.assertFalse(handoff.awaiting_battle_scene_finish)
        self.assertTrue(handoff.turn_finished_condition_signaled)
        self.assertTrue(runtime.state.stage.turn_finished_condition_signaled)
        self.assertIsNone(runtime.state.stage.battle)
        self.assertFalse(
            any(
                event.get("type") == "battle_show_battle_scene_started"
                for event in runtime.state.scene_events
            )
        )

    def test_unsupported_provoked_event_does_not_dispatch_finished_provoking(self):
        runtime = self.make_runtime()
        event = {
            "source_line": 19,
            "predicate": "provokedwith",
            "condition_id": 1,
            "subject": {"kind": "unit", "value": "Enemy"},
            "object": {"kind": "unit", "value": "Hero"},
            "action": 99,
            "argument": "unsupported",
        }
        runtime.state.stage.event_set.append(event)

        worker = runtime.process_provoking(self.document())

        self.assertFalse(worker.completed)
        self.assertFalse(worker.main_thread_callback_requested)
        self.assertEqual(
            worker.event_flush.stopped_reason,
            "unsupported_event_action",
        )
        with self.assertRaisesRegex(ValueError, "before processProvoking completes"):
            runtime.finished_provoking(worker)
        self.assertIsNone(runtime.state.stage.battle)
        self.assertFalse(runtime.state.stage.turn_finished_condition_signaled)





class BattleShowSceneCompositionTests(unittest.TestCase):
    def make_runtime(self, *, counter_weapon: int):
        helper = PrimaryBattleAttackCompositionTests()
        runtime, attacker, defender, pilot = helper.make_runtime()
        runtime.state.stage.opponent_unit = defender.name
        runtime.state.stage.opponent_weapon = counter_weapon
        runtime.state.stage.battle.counter_weapon = counter_weapon
        pilot.player_controlled = True
        return runtime, attacker, defender, pilot

    def test_show_battle_scene_orders_player_save_primary_resources_and_animation(self):
        runtime, attacker, defender, pilot = self.make_runtime(counter_weapon=-1)
        field_grid = FieldTypeGrid("<show-battle-no-counter>", 2, 1, (1, 1))
        ammo_before = attacker.ammo[0]
        energy_before = attacker.current_energy

        report = runtime.execute_battle_show_battle_scene(
            field_grid,
            primary_hit_die_roll=0,
            primary_critical_die_roll=99,
        )

        self.assertTrue(report.player_pilot_save_requested)
        self.assertTrue(report.primary_attack.result.hit)
        self.assertIs(report.primary_attack.result, runtime.state.stage.battle.attack_result)
        self.assertIsNone(report.counter_attack)
        self.assertEqual(report.counter_skipped_reason, "no_opponent_weapon_selected")
        self.assertEqual(runtime.state.stage.battle.counter_result.damage, -1)
        self.assertEqual(attacker.ammo[0], ammo_before - 1)
        self.assertLess(attacker.current_energy, energy_before)
        self.assertTrue(runtime.state.stage.battle.primary_weapon_resources_consumed)
        self.assertFalse(runtime.state.stage.battle.counter_weapon_resources_consumed)
        self.assertTrue(report.animation_requested)
        self.assertTrue(report.awaiting_battle_scene_finish)

        events = runtime.state.scene_events
        event_types = [event["type"] for event in events]
        ordered = [
            "battle_show_battle_scene_started",
            "battle_save_player_status_called",
            "field_screen_player_pilot_save_requested",
            "battle_primary_attack_result_built",
            "battle_primary_weapon_resources_consumed",
            "battle_counter_skipped",
            "battle_animation_requested",
        ]
        positions = [event_types.index(kind) for kind in ordered]
        self.assertEqual(positions, sorted(positions))
        save = events[positions[2]]
        self.assertEqual(save["method"], "FieldScreen.savePlayerPilot:")
        self.assertEqual(save["pilot"], pilot.name)
        self.assertFalse(save["persisted"])
        animation = events[positions[-1]]
        self.assertEqual(animation["method"], "Battle.showBattleAnimation")
        self.assertFalse(animation["rendered"])
        self.assertFalse(animation["battle_scene_finished"])
        self.assertEqual(defender.current_hp, 2500)

    def test_show_battle_scene_builds_counter_after_primary_resource_use(self):
        runtime, attacker, defender, _pilot = self.make_runtime(counter_weapon=0)
        defender.unit_info_name = "Tianerx Optimus"
        resolve_unit_info(defender)
        defender.weapon_info_set = "tianerx_optimus"
        defender.num_weapons = 6
        defender.attack_adjust = 11
        defender.ammo = (4, 4, 4, 4, 4, -1)
        defender.current_energy = 300
        field_grid = FieldTypeGrid("<show-battle-counter>", 2, 1, (1, 1))
        attacker_ammo_before = attacker.ammo[0]
        defender_ammo_before = defender.ammo[0]

        report = runtime.execute_battle_show_battle_scene(
            field_grid,
            primary_hit_die_roll=0,
            primary_critical_die_roll=99,
            counter_hit_die_roll=0,
            counter_critical_die_roll=99,
        )

        self.assertIsNotNone(report.counter_attack)
        assert report.counter_attack is not None
        self.assertEqual(report.counter_attack.attacker_unit, defender.name)
        self.assertEqual(report.counter_attack.opponent_unit, attacker.name)
        self.assertIs(
            report.counter_attack.result,
            runtime.state.stage.battle.counter_result,
        )
        self.assertEqual(attacker.ammo[0], attacker_ammo_before - 1)
        self.assertEqual(defender.ammo[0], defender_ammo_before - 1)
        self.assertTrue(runtime.state.stage.battle.primary_weapon_resources_consumed)
        self.assertTrue(runtime.state.stage.battle.counter_weapon_resources_consumed)
        self.assertIsNone(report.counter_skipped_reason)

        event_types = [event["type"] for event in runtime.state.scene_events]
        ordered = [
            "battle_primary_attack_result_built",
            "battle_primary_weapon_resources_consumed",
            "battle_counter_attack_result_built",
            "battle_counter_weapon_resources_consumed",
            "battle_animation_requested",
        ]
        positions = [event_types.index(kind) for kind in ordered]
        self.assertEqual(positions, sorted(positions))

    def test_show_battle_scene_preflight_rejects_counter_without_roll_without_mutation(self):
        runtime, attacker, defender, _pilot = self.make_runtime(counter_weapon=0)
        defender.unit_info_name = "Tianerx Optimus"
        resolve_unit_info(defender)
        defender.weapon_info_set = "tianerx_optimus"
        defender.num_weapons = 6
        defender.attack_adjust = 11
        defender.ammo = (4, 4, 4, 4, 4, -1)
        defender.current_energy = 300
        battle = runtime.state.stage.battle
        before = (
            battle.attack_result,
            battle.counter_result,
            attacker.ammo,
            attacker.current_energy,
            defender.ammo,
            defender.current_energy,
            list(runtime.state.scene_events),
        )

        with self.assertRaisesRegex(ValueError, "counter_hit_die_roll"):
            runtime.execute_battle_show_battle_scene(
                FieldTypeGrid("<show-battle-no-counter-roll>", 2, 1, (1, 1)),
                primary_hit_die_roll=0,
                primary_critical_die_roll=99,
            )

        self.assertIs(battle.attack_result, before[0])
        self.assertIs(battle.counter_result, before[1])
        self.assertEqual(
            (
                attacker.ammo,
                attacker.current_energy,
                defender.ammo,
                defender.current_energy,
                runtime.state.scene_events,
            ),
            before[2:],
        )


    def test_enter_battle_show_scene_battle_callback_and_finish_turn_pipeline(self):
        runtime, attacker, defender, pilot = self.make_runtime(counter_weapon=-1)
        # The fixture uses Luke as an ally for ordinary Battle finalization.
        # A living Luke is not a checkGameOver match; that method scans
        # destroyedUnits, not liveUnits.
        pilot.faction = 0
        runtime.state.pilots[defender.pilot_name].faction = 1
        stage = runtime.state.stage
        stage.battle = None
        stage.live_units[:] = [attacker.name, defender.name]
        stage.map_units[:] = [attacker.name, defender.name]
        stage.did_move = False
        stage.did_attack = False
        stage.did_repair = False
        stage.turn_finished_condition_signaled = False
        attacker.action_gauge = 8000.0
        defender.action_gauge = 8000.0

        entered = runtime.enter_battle()
        self.assertTrue(entered.battle_created)
        self.assertIsNotNone(stage.battle)
        battle = stage.battle

        scene = runtime.execute_battle_show_battle_scene(
            FieldTypeGrid("<enter-to-finish-turn>", 2, 1, (1, 1)),
            primary_hit_die_roll=0,
            primary_critical_die_roll=99,
        )
        self.assertTrue(scene.awaiting_battle_scene_finish)
        self.assertFalse(stage.turn_finished_condition_signaled)
        self.assertFalse(battle.attack_result.destroyed)
        hp_before = defender.current_hp

        callback = runtime.finish_battle_scene()

        self.assertTrue(callback.turn_finished_condition_signaled)
        self.assertTrue(stage.did_attack)
        self.assertTrue(stage.turn_finished_condition_signaled)
        self.assertLess(defender.current_hp, hp_before)

        document = parse_scenario(
            "<begin 1>\n<end 1>\n",
            "battle-show-scene-finish-turn",
        )
        finish = runtime.finish_turn_before_user_touch(document)
        self.assertIsNotNone(finish)
        assert finish is not None
        self.assertTrue(finish.completed)
        self.assertTrue(finish.awaiting_user_touch)
        self.assertEqual(finish.combat.branch.dispatch_selector, "finishBattle")
        self.assertIsNotNone(finish.combat.battle_finish)
        experience = finish.combat.battle_finish.experience
        self.assertFalse(experience.opponent_countered)
        self.assertIsNone(
            experience.counter_destroyed,
            "negative counterResult.damage means no reverse AttackResult exists",
        )
        self.assertEqual(
            experience.experience_after,
            finish.combat.battle_finish.experience.experience_before,
        )
        self.assertEqual(finish.unit_effects.action_gauge_cost, 10000.0)
        self.assertEqual(attacker.action_gauge, -2000.0)
        self.assertTrue(stage.turn_results_shown)
        self.assertFalse(stage.user_touch_condition_signaled)

        event_types = [event["type"] for event in runtime.state.scene_events]
        ordered = [
            "battle_initialized",
            "battle_show_battle_scene_started",
            "battle_primary_attack_result_built",
            "battle_primary_weapon_resources_consumed",
            "battle_counter_skipped",
            "battle_animation_requested",
            "native_condition_signaled",
            "finish_battle_completed_from_finish_turn",
            "finish_turn_unit_accounting_applied",
            "turn_results_screen_show_requested",
            "finish_turn_waiting_for_user_touch",
        ]
        positions = [event_types.index(kind) for kind in ordered]
        self.assertEqual(positions, sorted(positions))
        self.assertEqual(pilot.pp_flags[10], 0)

        runtime.signal_user_touch()
        presentation = runtime.finish_turn_presentation(document)

        self.assertIsNotNone(presentation)
        assert presentation is not None
        self.assertTrue(presentation.battle_screen_cleared)
        self.assertTrue(presentation.battle_music_stop_requested)
        self.assertTrue(
            presentation.event_flush.completed,
            (
                presentation.event_flush.stopped_reason,
                presentation.event_flush.diagnostics,
                stage.is_game_over,
                stage.next_scenario_name,
                stage.ending_name,
                stage.stop_command,
                list(stage.scene_event_queue),
            ),
        )
        self.assertTrue(stage.turn_presentation_completed)
        final_events = [event["type"] for event in runtime.state.scene_events]
        self.assertLess(
            final_events.index("finish_turn_waiting_for_user_touch"),
            final_events.index("native_condition_signaled", final_events.index("finish_turn_waiting_for_user_touch") + 1),
        )
        self.assertLess(
            final_events.index("native_condition_signaled", final_events.index("finish_turn_waiting_for_user_touch") + 1),
            final_events.index("turn_result_screen_hide_requested"),
        )
        self.assertLess(
            final_events.index("turn_result_screen_hide_requested"),
            final_events.index("battle_music_stop_requested"),
        )
        self.assertLess(
            final_events.index("battle_music_stop_requested"),
            final_events.index("turn_presentation_completed"),
        )

    def test_process_provoking_keeps_previous_battle_and_enter_battle_replaces_it(self):
        runtime = HeadlessScenarioRuntime()
        attacker = runtime._unit("Legnus")
        attacker.cell_position = Position(10, 10)
        opponent = runtime._unit("Inishiard")
        opponent.cell_position = Position(11, 10)
        stage = runtime.state.stage
        stage.active_unit = attacker.name
        stage.opponent_unit = opponent.name
        stage.active_weapon = 0
        stage.opponent_weapon = -1
        stage.battle = BattleState(
            attack_unit="PreviousAttacker",
            attack_weapon=0,
            opponent_unit="PreviousOpponent",
            counter_weapon=-1,
        )
        previous_battle = stage.battle
        document = parse_scenario(
            "<begin 1>\\n<end 1>\\n",
            "replace-stale-stage-battle",
        )

        worker = runtime.process_provoking(document)

        self.assertTrue(worker.completed)
        self.assertIs(stage.battle, previous_battle)

        entered = runtime.enter_battle()

        self.assertTrue(entered.battle_created)
        self.assertIsNot(stage.battle, previous_battle)
        self.assertEqual(stage.battle.attack_unit, attacker.name)
        self.assertEqual(stage.battle.opponent_unit, opponent.name)
        self.assertEqual(stage.battle.attack_weapon, 0)
        self.assertEqual(stage.battle.counter_weapon, -1)

    def test_show_battle_scene_skips_player_pilot_save_for_ai_pilot(self):
        runtime, _attacker, _defender, pilot = self.make_runtime(counter_weapon=-1)
        pilot.player_controlled = False

        report = runtime.execute_battle_show_battle_scene(
            FieldTypeGrid("<show-battle-ai>", 2, 1, (1, 1)),
            primary_hit_die_roll=0,
            primary_critical_die_roll=99,
        )

        self.assertFalse(report.player_pilot_save_requested)
        self.assertFalse(
            any(
                event["type"] == "field_screen_player_pilot_save_requested"
                for event in runtime.state.scene_events
            )
        )



if __name__ == "__main__":
    unittest.main()
