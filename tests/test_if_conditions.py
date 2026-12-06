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
        # The unrecognized legacy spelling is skipped when short-circuited.
        self.assertFalse(evaluate_condition(
            "$unit(Phalarinx), $unit(PyroKnight) is $attr(hpinsbelow=50)", self.state
        ))
        self.assertTrue(evaluate_condition(
            "$unit(PyroKnight) : $unit(Phalarinx) is $attr(hpinsbelow=50)", self.state
        ))

    def test_hp_is_below_uses_strict_current_hp_percentage_against_native_maxhp(self) -> None:
        unit = self.state.unit("Tianerx")
        self.state.stage.live_units.append("Tianerx")
        unit.current_hp = 1049
        self.assertTrue(evaluate_condition("$unit(Tianerx) is $attr(hpisbelow=50)", self.state))
        unit.current_hp = 1050  # exactly 50%; native comparison is strict
        self.assertFalse(evaluate_condition("$unit(Tianerx) is $attr(hpisbelow=50)", self.state))
        unit.current_hp = 1051
        self.assertFalse(evaluate_condition("$unit(Tianerx) is $attr(hpisbelow=50)", self.state))

    def test_hp_is_below_uses_pilot_level_and_equipped_item_in_maxhp_getter(self) -> None:
        from tools.pilot_info import resolve_pilot_info

        unit = self.state.unit("Tianerx")
        self.state.stage.live_units.append("Tianerx")
        pilot = self.state.pilot("Luke")
        resolve_pilot_info(pilot)
        pilot.level = 8
        unit.pilot_name = pilot.name
        unit.equipped_item = "Fire Jewel"
        # Effective maxHP = 2100 + 80 pilot HP + 500 item increment = 2680.
        unit.current_hp = 1339
        self.assertTrue(evaluate_condition("$unit(Tianerx) is $attr(hpisbelow=50)", self.state))
        unit.current_hp = 1340
        self.assertFalse(evaluate_condition("$unit(Tianerx) is $attr(hpisbelow=50)", self.state))

    def test_level_is_above_uses_mounted_pilot_level_and_strict_comparison(self) -> None:
        from tools.pilot_info import resolve_pilot_info

        unit = self.state.unit("Tianerx")
        self.state.stage.live_units.append("Tianerx")
        pilot = self.state.pilot("Luke")
        resolve_pilot_info(pilot)
        pilot.level = 60
        unit.pilot_name = pilot.name
        self.assertTrue(evaluate_condition("$unit(Tianerx) is $attr(levelisabove=59)", self.state))
        self.assertFalse(evaluate_condition("$unit(Tianerx) is $attr(levelisabove=60)", self.state))
        self.assertTrue(evaluate_condition("$unit(Tianerx) is $attr(levelisabove=60) not", self.state))

    def test_side_condition_uses_mounted_pilot_faction_native_comparison(self) -> None:
        unit = self.state.unit("Tianerx")
        pilot = self.state.pilot("Luke")
        unit.pilot_name = pilot.name
        self.state.stage.live_units.append(unit.name)

        # Unit.isAttribute reads Unit.pilot.faction, not Unit.faction.
        unit.faction = 1
        pilot.faction = 0
        self.assertTrue(evaluate_condition("$unit(Tianerx) is $attr(side=ALLY)", self.state))
        self.assertFalse(evaluate_condition("$unit(Tianerx) is $attr(side=enemy)", self.state))

        # The original predicate uses -1 for enemy, despite #set side=enemy
        # assigning faction 1. Preserve that native comparison exactly.
        pilot.faction = 1
        self.assertFalse(evaluate_condition("$unit(Tianerx) is $attr(side=enemy)", self.state))
        pilot.faction = -1
        self.assertTrue(evaluate_condition("$unit(Tianerx) is $attr(side=ENEMY)", self.state))
        self.assertFalse(evaluate_condition("$unit(Tianerx) is $attr(side=ally)", self.state))

    def test_unpiloted_unit_side_uses_native_nil_faction_default(self) -> None:
        unit = self.state.unit("Unpiloted")
        self.state.stage.live_units.append(unit.name)
        self.assertTrue(evaluate_condition("$unit(Unpiloted) is $attr(side=ally)", self.state))
        self.assertFalse(evaluate_condition("$unit(Unpiloted) is $attr(side=enemy)", self.state))

    def test_missing_unit_state_and_pilot_state_fail_closed(self) -> None:
        self.state.stage.live_units.append("Phalarinx")
        with self.assertRaises(UnsupportedCondition):
            evaluate_condition("$unit(Phalarinx) is $attr(hpisbelow=50)", self.state)

        unit = self.state.unit("Tianerx")
        self.state.stage.live_units.append("Tianerx")
        unit.pilot_name = "UnloadedPilot"
        with self.assertRaises(UnsupportedCondition):
            evaluate_condition("$unit(Tianerx) is $attr(levelisabove=50)", self.state)

    def test_pilot_side_ally_condition_uses_native_ally_roster(self) -> None:
        # The type-4 Pilot path in ScriptInterpreter.ifStatement calls
        # GameStage.pilotIsAlly:, so the predicate is roster membership.
        # It does not require inventing a Pilot.faction value.
        pilot = self.state.pilot("Evelin")
        self.assertIsNone(pilot.faction)
        self.assertTrue(evaluate_condition(
            "$pilot(Evelin) is $attr(side=ally)", self.state
        ))
        self.assertFalse(evaluate_condition(
            "$pilot(Elvin) is $attr(side=ally)", self.state
        ))

    def test_unverified_pilot_attribute_qualifiers_still_fail_closed(self) -> None:
        with self.assertRaises(UnsupportedCondition):
            evaluate_condition("$pilot(Evelin) is $attr(side=enemy)", self.state)
        with self.assertRaises(UnsupportedCondition):
            evaluate_condition("$pilot(Evelin) is $attr(levelisabove=10)", self.state)

    def test_non_unit_and_unknown_attribute_qualifiers_fail_closed(self) -> None:
        unit = self.state.unit("Tianerx")
        self.state.stage.live_units.append("Tianerx")
        with self.assertRaises(UnsupportedCondition):
            evaluate_condition("$unit(Tianerx) is $attr(hpinsbelow=90)", self.state)
        with self.assertRaises(UnsupportedCondition):
            evaluate_condition("$unit(Tianerx) is $attr(equipable=false)", self.state)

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

    def test_wildcard_looking_unit_values_use_exact_native_live_membership(self) -> None:
        # ScriptInterpreter.ifStatement calls GameStage.unitIsLive: for
        # $unit(...); it does not use Noun.matchesUnit:, which is used by
        # #when event collectors. Therefore these names do not match actual
        # live Units in #if, and postfix not negates that false result.
        for value in ("any-enemy", "any-ally", "any-Sniper", "all-enemies", "all-allies"):
            with self.subTest(value=value):
                self.assertFalse(evaluate_condition(f"$unit({value})", self.state))
                self.assertTrue(evaluate_condition(f"$unit({value}) not", self.state))


if __name__ == "__main__":
    unittest.main()