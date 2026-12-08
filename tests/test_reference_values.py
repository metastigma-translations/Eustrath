from __future__ import annotations

import unittest

from tools.reference_values import parse_reference_value


class ReferenceValueTests(unittest.TestCase):
    def test_position_is_two_signed_decimal_integers(self):
        value = parse_reference_value("pos", "  -2   19 ")
        self.assertTrue(value.valid)
        self.assertEqual(value.value_kind, "integer_tuple")
        self.assertEqual(value.integer_values, (-2, 19))

    def test_region_is_four_integers(self):
        value = parse_reference_value("region", "6 25 2 2")
        self.assertEqual(value.integer_values, (6, 25, 2, 2))

    def test_time_is_integer_but_unit_is_not_inferred(self):
        value = parse_reference_value("time", "150")
        self.assertEqual(value.integer_value, 150)
        self.assertEqual(value.raw_argument, "150")

    def test_weapon_and_hit_are_integer_operands(self):
        self.assertEqual(parse_reference_value("weapon", "5").integer_value, 5)
        self.assertEqual(parse_reference_value("hit", "3800").integer_value, 3800)

    def test_hit_is_not_a_boolean_flag(self):
        value = parse_reference_value("hit", "-1")
        self.assertEqual(value.integer_value, -1)
        self.assertEqual(value.value_kind, "integer_tuple")

    def test_attribute_value_is_raw_and_can_contain_spaces_or_equals(self):
        value = parse_reference_value("attr", "bossunit=Huben Draknir=primary")
        self.assertEqual(value.attribute_name, "bossunit")
        self.assertEqual(value.attribute_value_raw, "Huben Draknir=primary")
        unknown = parse_reference_value("attr", "equipable=false")
        self.assertEqual(unknown.attribute_name, "equipable")
        self.assertEqual(unknown.attribute_value_raw, "false")

    def test_named_references_remain_opaque_names(self):
        value = parse_reference_value("unit", "Huben Draknir")
        self.assertEqual(value.value_kind, "named_reference")
        self.assertEqual(value.raw_argument, "Huben Draknir")

    def test_unknown_reference_is_preserved_as_opaque(self):
        value = parse_reference_value("side", "ally")
        self.assertEqual(value.value_kind, "opaque")
        self.assertEqual(value.raw_argument, "ally")

    def test_bad_numeric_arity_or_token_fails_closed(self):
        bad_arity = parse_reference_value("pos", "1 2 3")
        self.assertFalse(bad_arity.valid)
        self.assertIn("expected 2", bad_arity.error)
        bad_integer = parse_reference_value("time", "soon")
        self.assertFalse(bad_integer.valid)
        self.assertEqual(bad_integer.integer_values, ())

    def test_attribute_requires_assignment_separator(self):
        value = parse_reference_value("attr", "movepattern")
        self.assertFalse(value.valid)
        self.assertEqual(value.error, "expected name=value")


if __name__ == "__main__":
    unittest.main()
