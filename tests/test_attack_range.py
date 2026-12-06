from __future__ import annotations

import unittest

from tools.attack_range import NativeAttackRange, attack_range_after_move


class AttackRangeTests(unittest.TestCase):
    def test_single_weapon_converts_inclusive_bounds_to_nsrange(self):
        result = attack_range_after_move([(100, 2, 5)], [True])
        self.assertEqual(result, NativeAttackRange(2, 4))
        self.assertEqual(result.max_inclusive, 5)
        self.assertTrue(result.contains(2))
        self.assertTrue(result.contains(5))
        self.assertFalse(result.contains(6))

    def test_native_union_spans_multiple_ranges(self):
        result = attack_range_after_move(
            [(100, 2, 4), (200, 6, 8), (300, 3, 5)], [True, True, True]
        )
        self.assertEqual(result, NativeAttackRange(2, 7))
        self.assertEqual(result.max_inclusive, 8)

    def test_union_is_the_enclosing_nsrange_even_when_weapon_ranges_have_a_gap(self):
        result = attack_range_after_move([(100, 1, 2), (200, 6, 7)], [True, True])
        self.assertEqual(result, NativeAttackRange(1, 7))
        self.assertTrue(result.contains(4))

    def test_unavailable_weapon_does_not_contribute(self):
        result = attack_range_after_move([(100, 1, 3), (200, 5, 9)], [True, False])
        self.assertEqual(result, NativeAttackRange(1, 3))

    def test_zero_minimum_area_weapon_is_skipped(self):
        result = attack_range_after_move([(100, 0, 0), (200, 2, 4)], [True, True])
        self.assertEqual(result, NativeAttackRange(2, 3))

    def test_no_available_ordinary_weapon_returns_native_empty_range(self):
        result = attack_range_after_move([(100, 1, 4), (200, 0, 0)], [False, True])
        self.assertEqual(result, NativeAttackRange(0, 0))
        self.assertTrue(result.is_empty)
        self.assertIsNone(result.max_inclusive)
        self.assertFalse(result.contains(1))

    def test_rejects_mismatched_availability_and_malformed_ranges(self):
        with self.assertRaisesRegex(ValueError, "match"):
            attack_range_after_move([(100, 1, 3)], [])
        with self.assertRaisesRegex(ValueError, "must be bool"):
            attack_range_after_move([(100, 1, 3)], [1])
        with self.assertRaisesRegex(ValueError, "through"):
            attack_range_after_move([(100, 1)], [True])
        with self.assertRaisesRegex(ValueError, "invalid ordinary"):
            attack_range_after_move([(100, 4, 2)], [True])

    def test_native_empty_range_and_interval_membership(self):
        empty = NativeAttackRange(0, 0)
        self.assertTrue(empty.is_empty)
        self.assertFalse(empty.contains(0))
        with self.assertRaisesRegex(ValueError, "distance"):
            empty.contains(True)


if __name__ == "__main__":
    unittest.main()
