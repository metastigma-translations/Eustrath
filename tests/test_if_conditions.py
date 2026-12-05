from __future__ import annotations

import unittest

from tools.if_conditions import (
    ConditionSyntaxError,
    UnsupportedCondition,
    evaluate_condition,
    parse_condition,
)
from tools.runtime_state import RuntimeState


class IfConditionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.state = RuntimeState()
        self.state.stage.live_units.extend(["PyroKnight", "Scout-1"])
        self.state.stage.ally_pilots.append("Evelin")
        self.state.flags.update({"girl2", "sys_Stage07"})

    def test_native_presence_predicates(self) -> None:
        self.assertTrue(evaluate_condition("$unit(PyroKnight)", self.state))
        self.assertFalse(evaluate_condition("$unit(Phalarinx)", self.state))
        self.assertTrue(evaluate_condition("$pilot(Evelin)", self.state))
        self.assertFalse(evaluate_condition("$pilot(Elvin)", self.state))
        self.assertTrue(evaluate_condition("$flag(girl2)", self.state))
        self.assertFalse(evaluate_condition("$flag(girl1)", self.state))

    def test_postfix_not(self) -> None:
        self.assertTrue(evaluate_condition("$flag(girl1) not", self.state))
        self.assertFalse(evaluate_condition("$flag(girl2) not", self.state))
        self.assertTrue(evaluate_condition("$unit(Phalarinx) not", self.state))

    def test_comma_is_and_and_colon_is_or(self) -> None:
        self.assertTrue(evaluate_condition("$unit(PyroKnight), $unit(Scout-1)", self.state))
        self.assertFalse(evaluate_condition("$unit(PyroKnight), $unit(Phalarinx)", self.state))
        self.assertTrue(evaluate_condition("$unit(Phalarinx) : $unit(Scout-1)", self.state))
        self.assertFalse(evaluate_condition("$unit(Phalarinx) : $unit(Darmthir)", self.state))

    def test_mixed_connectors_follow_native_short_circuit_evaluation(self) -> None:
        # true AND false, then OR true -> true.
        self.assertTrue(evaluate_condition(
            "$unit(PyroKnight), $unit(Phalarinx) : $flag(girl2)", self.state
        ))
        # true OR ... ends evaluation before the final false AND operand.
        self.assertTrue(evaluate_condition(
            "$unit(PyroKnight) : $unit(Phalarinx), $flag(girl1)", self.state
        ))

    def test_boolean_connectors_short_circuit_unsupported_right_terms(self) -> None:
        self.assertFalse(evaluate_condition(
            "$unit(Phalarinx), $unit(PyroKnight) is $attr(hpisbelow=50)", self.state
        ))
        self.assertTrue(evaluate_condition(
            "$unit(PyroKnight) : $unit(Phalarinx) is $attr(hpisbelow=50)", self.state
        ))

    def test_attributes_without_verified_runtime_values_fail_closed(self) -> None:
        self.state.stage.live_units.append("Phalarinx")
        with self.assertRaises(UnsupportedCondition):
            evaluate_condition("$unit(Phalarinx) is $attr(hpisbelow=50)", self.state)
        with self.assertRaises(UnsupportedCondition):
            evaluate_condition("$pilot(Evelin) is $attr(side=ally)", self.state)

    def test_unknown_attribute_fails_closed(self) -> None:
        self.state.stage.live_units.append("A")
        with self.assertRaises(UnsupportedCondition):
            evaluate_condition("$unit(A) is $attr(hpinsbelow=90)", self.state)

    def test_parser_rejects_malformed_expressions(self) -> None:
        with self.assertRaises(ConditionSyntaxError):
            parse_condition("$unit(PyroKnight),")
        with self.assertRaises(ConditionSyntaxError):
            parse_condition("$unit(PyroKnight) is $unit(Scout-1)")
        with self.assertRaises(ConditionSyntaxError):
            parse_condition("$flag(name) garbage")

    def test_wildcard_unit_nouns_are_not_treated_as_named_objects(self) -> None:
        # Exact wildcard noun semantics are handled by Noun.matchesUnit:, not
        # GameStage.unitIsLive:. Do not pretend these strings are roster names.
        with self.assertRaises(UnsupportedCondition):
            evaluate_condition("$unit(any-enemy)", self.state)


if __name__ == "__main__":
    unittest.main()