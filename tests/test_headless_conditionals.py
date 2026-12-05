import unittest

from tools.headless_runtime import HeadlessScenarioRuntime
from tools.runtime_state import RuntimeState
from tools.scenario_parser import parse_scenario


class HeadlessConditionalExecutionTests(unittest.TestCase):
    def run_section(self, body: str, state: RuntimeState | None = None):
        source = f"<begin 1>\n{body}\n<end 1>\n"
        runtime = HeadlessScenarioRuntime(state or RuntimeState())
        report = runtime.execute_section(parse_scenario(source, "conditionals.txt"), "1")
        return runtime, report

    def test_if_else_executes_only_the_selected_branch(self):
        state = RuntimeState()
        state.flags.add("opening_seen")
        runtime, report = self.run_section(
            """#if $flag(opening_seen)
#endchat
#else
#unsupported_command
#endif""",
            state,
        )
        self.assertIsNone(report.stopped_at)
        self.assertEqual(report.diagnostics, [])
        self.assertEqual([entry.command for entry in report.executed], ["if", "endchat", "else", "endif"])
        self.assertEqual(runtime.state.scene_events, [])

    def test_elseif_selects_first_true_branch(self):
        state = RuntimeState()
        state.stage.ally_pilots.append("Evelin")
        runtime, report = self.run_section(
            """#if $flag(not_set)
#unsupported_first
#elseif $pilot(Evelin)
#endchat
#else
#unsupported_final
#endif""",
            state,
        )
        self.assertIsNone(report.stopped_at)
        self.assertEqual(report.diagnostics, [])
        self.assertEqual([entry.command for entry in report.executed], ["if", "elseif", "endchat", "else", "endif"])

    def test_nested_if_in_inactive_parent_does_not_evaluate_expression(self):
        _runtime, report = self.run_section(
            """#if $flag(not_set)
#if $unit(Missing) is $attr(hpisbelow=50)
#unsupported_inner
#else
#unsupported_inner_else
#endif
#else
#endchat
#endif"""
        )
        self.assertIsNone(report.stopped_at)
        self.assertEqual(report.diagnostics, [])
        self.assertEqual([entry.command for entry in report.executed], [
            "if", "if", "else", "endif", "else", "endchat", "endif"
        ])

    def test_active_unknown_attribute_fails_closed_at_condition(self):
        state = RuntimeState()
        state.stage.live_units.append("Hero")
        _runtime, report = self.run_section(
            """#if $unit(Hero) is $attr(hpisbelow=50)
#endchat
#endif""",
            state,
        )
        self.assertIsNotNone(report.stopped_at)
        self.assertEqual(report.stopped_at.command, "if")
        self.assertTrue(report.diagnostics)
        self.assertIn("native-derived runtime state", report.diagnostics[0])

    def test_bad_elseif_after_else_is_rejected_by_parser(self):
        _runtime, report = self.run_section(
            """#if $flag(x)
#endchat
#else
#endchat
#elseif $flag(y)
#endchat
#endif"""
        )
        self.assertIsNone(report.stopped_at)
        self.assertTrue(any("elseif after #else" in item for item in report.diagnostics))


if __name__ == "__main__":
    unittest.main()