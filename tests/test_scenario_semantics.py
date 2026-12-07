import unittest

from tools.scenario_parser import parse_scenario
from tools.scenario_semantics import build_scenario_plan


class ScenarioSemanticsTests(unittest.TestCase):
    def test_stage_metadata_is_extracted(self):
        doc = parse_scenario("""<begin header>
#stage: The Trial
#mapimage: Stage01
#mapfield: Stage01
#bgm: 08
#win: Win condition
#lose: Lose condition
<end header>
""")
        meta = build_scenario_plan(doc).metadata
        self.assertEqual(meta.title, "The Trial")
        self.assertEqual(meta.map_image, "Stage01")
        self.assertEqual(meta.map_data, "Stage01")
        self.assertEqual(meta.bgm, "08")
        self.assertEqual(meta.win_condition, "Win condition")
        self.assertEqual(meta.lose_condition, "Lose condition")

    def test_set_is_typed_but_attribute_values_remain_raw(self):
        doc = parse_scenario("""<begin 1>
#set $unit(PyroKnight) $pos(23 10) $attr(ablevel=10) $attr(movepattern=specificregion 6 25 2 2) $item(Fire Jewel)
<end 1>
""")
        command = build_scenario_plan(doc).commands[0]
        self.assertEqual(command.set_operation.target.kind, "unit")
        self.assertEqual(command.set_operation.position.x, 23)
        self.assertEqual(command.set_operation.position.y, 10)
        values = {a.name: a.raw_value for a in command.set_operation.attributes}
        self.assertEqual(values["ablevel"], "10")
        self.assertEqual(values["movepattern"], "specificregion 6 25 2 2")
        self.assertEqual(command.set_operation.items, ("Fire Jewel",))

    def test_event_trigger_links_to_observed_collector_method(self):
        doc = parse_scenario("<begin 1>\n#when $unit(A) attacked $unit(B), go 2\n<end 1>\n<begin 2>\n<end 2>\n")
        trigger = build_scenario_plan(doc).commands[0].event_trigger
        self.assertEqual(trigger.predicate, "attacked")
        self.assertEqual(trigger.runtime_handler, "GameStage.collectAttackedWithSubject:object:")
        self.assertEqual(trigger.target_section, "2")

    def test_missed_and_killed_events_link_to_verified_native_collectors(self):
        doc = parse_scenario(
            "<begin 1>\\n"
            "#when $unit(A) missed $unit(B), go 2\\n"
            "#when $unit(A) killed $unit(B), go 3\\n"
            "<end 1>\\n"
        )
        triggers = [
            command.event_trigger
            for command in build_scenario_plan(doc).commands
        ]
        self.assertEqual(
            [trigger.predicate for trigger in triggers],
            ["missed", "killed"],
        )
        self.assertEqual(
            [trigger.runtime_handler for trigger in triggers],
            [
                "GameStage.collectMissedWithSubject:object:",
                "GameStage.collectKilledWithSubject:object:",
            ],
        )

    def test_recovery_bundle_predicate_typos_are_not_aliased_to_native_handlers(self):
        doc = parse_scenario(
            "<begin 1>\\n"
            "#when $unit(any-enemy) foughtwithdb $unit(Yudenthile), go 2\\n"
            "#when $unit(any-ally) isdestoryed, go 18\\n"
            "<end 1>\\n"
        )
        triggers = [
            command.event_trigger
            for command in build_scenario_plan(doc).commands
        ]
        self.assertEqual(
            [trigger.predicate for trigger in triggers],
            ["foughtwithdb", "isdestoryed"],
        )
        self.assertEqual(
            [trigger.runtime_handler for trigger in triggers],
            [None, None],
        )

    def test_when_go_action_is_native_action_zero(self):
        doc = parse_scenario("<begin 1>\n#when $unit(A) attacked $unit(B), go 2\n<end 1>\n")
        trigger = build_scenario_plan(doc).commands[0].event_trigger
        self.assertEqual(trigger.action, 0)
        self.assertEqual(trigger.argument, "2")
        self.assertEqual(trigger.target_section, "2")

    def test_when_save_action_is_native_action_one(self):
        doc = parse_scenario("<begin 1>\n#when $unit(A) isdestroyed, save $flag(done)\n<end 1>\n")
        trigger = build_scenario_plan(doc).commands[0].event_trigger
        self.assertEqual(trigger.action, 1)
        self.assertEqual(trigger.argument, "done")
        self.assertIsNone(trigger.target_section)
    def test_when_go_action_is_native_action_zero(self):
        doc = parse_scenario("<begin 1>\n#when $unit(A) attacked $unit(B), go 2\n<end 1>\n")
        trigger = build_scenario_plan(doc).commands[0].event_trigger
        self.assertEqual(trigger.action, 0)
        self.assertEqual(trigger.argument, "2")
        self.assertEqual(trigger.target_section, "2")

    def test_when_save_action_is_native_action_one(self):
        doc = parse_scenario("<begin 1>\n#when $unit(A) isdestroyed, save $flag(done)\n<end 1>\n")
        trigger = build_scenario_plan(doc).commands[0].event_trigger
        self.assertEqual(trigger.action, 1)
        self.assertEqual(trigger.argument, "done")
        self.assertIsNone(trigger.target_section)
    def test_place_requires_two_unit_references(self):
        doc = parse_scenario(
            "<begin 1>\n#place $unit(Inishiard) $unit(Ignar Trakhis Optimus)\n<end 1>\n"
        )
        plan = build_scenario_plan(doc)
        self.assertEqual(plan.diagnostics, [])
        command = plan.commands[0]
        self.assertEqual(command.name, "place")
        self.assertEqual(
            tuple((reference.kind, reference.value) for reference in command.references),
            (("unit", "Inishiard"), ("unit", "Ignar Trakhis Optimus")),
        )

    def test_move_variants_are_both_accepted(self):
        doc = parse_scenario("<begin 1>\n#move $unit(A) $pos(3 5)\n#move $unit(A) $unit(B)\n<end 1>\n")
        self.assertEqual(build_scenario_plan(doc).diagnostics, [])

    def test_bad_shape_is_reported_without_rewriting_source(self):
        doc = parse_scenario("<begin 1>\n#mount $pilot(Luke) $unit(Huben)\n<end 1>\n")
        plan = build_scenario_plan(doc)
        self.assertEqual(plan.commands[0].payload, "$pilot(Luke) $unit(Huben)")
        self.assertEqual(len(plan.diagnostics), 1)
        self.assertIn("expected $unit $pilot", plan.diagnostics[0])

    def test_unresolved_event_target_is_observed_not_auto_fixed(self):
        doc = parse_scenario("<begin 1>\n#when $unit(A) isdestroyed, go 2\n<end 1>\n")
        plan = build_scenario_plan(doc)
        self.assertEqual(plan.unresolved_event_targets, ["2"])
        self.assertEqual(plan.diagnostics, [])

    def test_misspelled_directive_is_preserved_as_unresolved(self):
        doc = parse_scenario("<begin 1>\n#endchaat\n<end 1>\n")
        command = build_scenario_plan(doc).commands[0]
        self.assertEqual(command.name, "endchaat")
        self.assertEqual(command.family, "unresolved-token")
        self.assertIsNone(command.handler)


if __name__ == "__main__":
    unittest.main()
