from __future__ import annotations

import unittest

from tools.event_attack_movement import select_event_attack_cell
from tools.mobility_map import MobilityMap
from tools.runtime_state import Position


class EventAttackMovementTests(unittest.TestCase):
    @staticmethod
    def mobility_map(
        width: int,
        height: int,
        start: Position,
        scores: dict[tuple[int, int], int],
    ) -> MobilityMap:
        values = [0] * (width * height)
        for (x, y), score in scores.items():
            values[y * width + x] = score
        return MobilityMap(width, height, tuple(values), bytes(width * height), start)

    @staticmethod
    def empty_grid(width: int, height: int) -> bytes:
        return bytes(width * height)

    def test_attacker_already_within_selected_weapon_range_does_not_scan(self):
        start = Position(2, 2)
        grid = self.empty_grid(7, 7)
        result = select_event_attack_cell(
            start, Position(4, 2), 1, 3,
            self.mobility_map(7, 7, start, {(4, 1): 100}),
            grid,
        )
        self.assertTrue(result.already_in_range)
        self.assertFalse(result.found_candidate)
        self.assertEqual(result.destination, start)
        self.assertEqual(result.scanned_candidates, 0)

    def test_scans_rings_from_minimum_to_maximum_and_chooses_highest_mobility(self):
        start = Position(0, 0)
        scores = {
            (4, 2): 5,  # radius 2, right edge
            (5, 2): 7,  # radius 3, right edge
            (2, 5): 11, # radius 3, bottom edge
        }
        result = select_event_attack_cell(
            start, Position(2, 2), 2, 3,
            self.mobility_map(7, 7, start, scores),
            self.empty_grid(7, 7),
        )
        self.assertFalse(result.already_in_range)
        self.assertTrue(result.found_candidate)
        self.assertEqual(result.destination, Position(2, 5))
        self.assertEqual(result.remaining_mobility, 11)

    def test_native_edge_order_and_strict_comparison_preserve_first_tie(self):
        start = Position(6, 6)
        center = Position(3, 3)
        scores = {
            (3, 1): 8,  # top edge, offset 0: first candidate
            (4, 2): 8,  # top edge, offset 1
            (5, 3): 8,  # top-right corner / right edge offset 0
            (4, 4): 8,  # right edge, offset 1
            (3, 5): 8,  # bottom edge, offset 0
            (2, 4): 8,  # bottom edge, offset 1
            (1, 3): 8,  # left edge, offset 0
            (2, 2): 8,  # left edge, offset 1
        }
        result = select_event_attack_cell(
            start, center, 2, 2,
            self.mobility_map(7, 7, start, scores),
            self.empty_grid(7, 7),
        )
        self.assertEqual(result.destination, Position(3, 1))
        self.assertEqual(result.remaining_mobility, 8)
        self.assertTrue(result.found_candidate)

    def test_occupied_cells_are_skipped_even_with_higher_mobility(self):
        start = Position(0, 0)
        scores = {(3, 1): 9, (4, 2): 6}
        placed = bytearray(self.empty_grid(7, 7))
        placed[1 * 7 + 3] = 1
        result = select_event_attack_cell(
            start, Position(3, 3), 2, 2,
            self.mobility_map(7, 7, start, scores), placed,
        )
        self.assertEqual(result.destination, Position(4, 2))
        self.assertEqual(result.remaining_mobility, 6)

    def test_map_edges_and_nonpositive_mobility_are_skipped(self):
        start = Position(0, 0)
        result = select_event_attack_cell(
            start, Position(0, 0), 2, 2,
            self.mobility_map(3, 3, start, {(0, 2): 0, (2, 0): -1}),
            self.empty_grid(3, 3),
        )
        self.assertFalse(result.found_candidate)
        self.assertEqual(result.destination, start)
        self.assertEqual(result.remaining_mobility, 0)

    def test_no_candidate_keeps_native_default_destination(self):
        start = Position(1, 1)
        result = select_event_attack_cell(
            start, Position(3, 3), 2, 2,
            self.mobility_map(7, 7, start, {}),
            self.empty_grid(7, 7),
        )
        self.assertFalse(result.found_candidate)
        self.assertFalse(result.already_in_range)
        self.assertEqual(result.destination, start)

    def test_candidate_range_includes_both_minimum_and_maximum(self):
        start = Position(6, 0)
        scores = {(2, 2): 3, (5, 2): 8, (6, 2): 10}
        result = select_event_attack_cell(
            start, Position(2, 2), 1, 4,
            self.mobility_map(7, 7, start, scores),
            self.empty_grid(7, 7),
        )
        self.assertEqual(result.destination, Position(6, 2))
        self.assertEqual(result.remaining_mobility, 10)

    def test_rejects_bad_range_grid_and_start_inputs(self):
        start = Position(1, 1)
        mobility = self.mobility_map(3, 3, start, {})
        empty = self.empty_grid(3, 3)
        with self.assertRaisesRegex(ValueError, "area-weapon"):
            select_event_attack_cell(start, Position(2, 2), 0, 2, mobility, empty)
        with self.assertRaisesRegex(ValueError, "greater than"):
            select_event_attack_cell(start, Position(2, 2), 3, 2, mobility, empty)
        with self.assertRaisesRegex(ValueError, "unit_placed"):
            select_event_attack_cell(start, Position(2, 2), 1, 2, mobility, bytes(8))
        wrong_start = self.mobility_map(3, 3, Position(0, 0), {})
        with self.assertRaisesRegex(ValueError, "start"):
            select_event_attack_cell(start, Position(2, 2), 1, 2, wrong_start, empty)


if __name__ == "__main__":
    unittest.main()
