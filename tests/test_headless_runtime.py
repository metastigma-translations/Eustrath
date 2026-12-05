import unittest

from tools.headless_runtime import HeadlessScenarioRuntime
from tools.runtime_state import Position, RuntimeState
from tools.scenario_parser import parse_scenario


class HeadlessRuntimeTests(unittest.TestCase):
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

    def test_unknown_when_predicate_is_preserved_instead_of_rejected(self):
        runtime = HeadlessScenarioRuntime()
        doc = parse_scenario("<begin 1>\n#when $unit(Hero) foughtwithdb $unit(Enemy), go 9\n<end 1>\n")
        report = runtime.execute_section(doc, "1")
        self.assertIsNone(report.stopped_at)
        self.assertEqual(runtime.state.stage.event_set[0]["predicate"], "foughtwithdb")
        self.assertIsNone(runtime.state.stage.event_set[0]["runtime_handler"])

    def test_missing_definitions_can_be_required(self):
        runtime = HeadlessScenarioRuntime(allow_placeholders=False)
        doc = parse_scenario("<begin 1>\n#join $pilot(Luke)\n<end 1>\n")
        report = runtime.execute_section(doc, "1")
        self.assertEqual(report.executed, [])
        self.assertIn("has no loaded definition", report.diagnostics[0])

    def test_dialogue_is_not_printed_or_executed_by_headless_runner(self):
        runtime = HeadlessScenarioRuntime()
        doc = parse_scenario("<begin 1>\nNarrator-calm: private dialogue payload\n#join $pilot(Luke)\n<end 1>\n")
        report = runtime.execute_section(doc, "1")
        self.assertEqual(len(report.executed), 1)
        self.assertNotIn("private dialogue", str(report.summary(runtime.state)))


if __name__ == "__main__":
    unittest.main()