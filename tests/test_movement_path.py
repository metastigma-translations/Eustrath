from __future__ import annotations

import unittest

from tools.movement_path import reconstruct_backpointer_path
from tools.runtime_state import Position


class MovementPathTests(unittest.TestCase):
    def test_native_backpointers_reconstruct_forward_waypoints(self):
        # Start (0, 1) -> (1, 1) -> (2, 1) -> (2, 2).
        grid = bytearray(4 * 3)
        grid[1 * 4 + 0] = 1
        grid[1 * 4 + 1] = 2
        grid[1 * 4 + 2] = 2
        grid[2 * 4 + 2] = 4

        path = reconstruct_backpointer_path(grid, 4, 3, (0, 1), (2, 2))
        self.assertEqual(path, [
            Position(1, 1), Position(2, 1), Position(2, 2),
        ])

    def test_start_equals_destination_has_no_waypoints(self):
        grid = bytearray(2 * 2)
        grid[1] = 1
        self.assertEqual(
            reconstruct_backpointer_path(grid, 2, 2, (1, 0), (1, 0)),
            [],
        )

    def test_rejects_bad_dimensions_grid_shape_and_coordinates(self):
        with self.assertRaises(ValueError):
            reconstruct_backpointer_path([1], 0, 1, (0, 0), (0, 0))
        with self.assertRaises(ValueError):
            reconstruct_backpointer_path([1], 1, 2, (0, 0), (0, 0))
        with self.assertRaises(ValueError):
            reconstruct_backpointer_path([1], 1, 1, (-1, 0), (0, 0))

    def test_rejects_unreachable_or_invalid_predecessor_codes(self):
        grid = bytearray(3 * 1)
        grid[0] = 1
        grid[2] = 0
        with self.assertRaisesRegex(ValueError, "incomplete"):
            reconstruct_backpointer_path(grid, 3, 1, (0, 0), (2, 0))

        grid[2] = 9
        with self.assertRaisesRegex(ValueError, "invalid native backpointer code"):
            reconstruct_backpointer_path(grid, 3, 1, (0, 0), (2, 0))

    def test_rejects_cycles_and_wrong_origin_marker(self):
        grid = bytearray(3 * 1)
        grid[0] = 1
        grid[1] = 2  # predecessor x-1, so a valid one-step path
        grid[2] = 3  # predecessor x+1, producing a two-cell cycle
        with self.assertRaisesRegex(ValueError, "cycle"):
            reconstruct_backpointer_path(grid, 3, 1, (0, 0), (2, 0))

        grid[0] = 0
        with self.assertRaisesRegex(ValueError, "origin marker"):
            reconstruct_backpointer_path(grid, 3, 1, (0, 0), (1, 0))


if __name__ == "__main__":
    unittest.main()
