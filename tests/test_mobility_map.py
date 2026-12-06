from __future__ import annotations

import unittest

from tools.field_info import (
    FIELD_MOVEMENT_COSTS,
    FIELD_TYPE_BY_SHORT_NAME,
    FIELD_TYPES,
    MOVEMENT_TYPES,
    field_type_id,
)
from tools.mobility_map import build_mobility_map, build_unit_placement_grid, empty_cell_near_cell
from tools.movement_path import reconstruct_backpointer_path
from tools.runtime_state import Position


class MobilityMapTests(unittest.TestCase):
    @staticmethod
    def costs(value: int) -> dict[int, tuple[int, int, int]]:
        return {0: (value, value, value)}

    def test_native_field_table_has_37_types_and_three_movement_modes(self):
        self.assertEqual(len(FIELD_TYPES), 37)
        self.assertEqual(MOVEMENT_TYPES, ("Walk", "Hover", "Fly"))
        self.assertEqual(field_type_id("pl"), 1)
        self.assertEqual(FIELD_TYPE_BY_SHORT_NAME["cf"], 29)
        self.assertEqual(FIELD_MOVEMENT_COSTS[1], (1, 1, 1))
        self.assertEqual(FIELD_MOVEMENT_COSTS[field_type_id("cf")], (128, 128, 1))
        self.assertEqual(FIELD_MOVEMENT_COSTS[field_type_id("w2")], (128, 3, 1))
        self.assertEqual(FIELD_TYPES[7].display_name, "Lake, shallow")
        self.assertEqual(FIELD_TYPES[16].display_name, "Fortress Area")

    def test_native_costs_drive_mobility_without_injected_table(self):
        # Plain is fieldType 1; Walk costs one point per entered cell.
        result = build_mobility_map(
            [1, 1, 1], 3, 1, (0, 0), mobility=2, movement_type=0,
        )
        self.assertEqual(result.cell_mobility, (3, 2, 1))
        self.assertEqual(result.backpointers, bytes([1, 2, 2]))
        self.assertEqual(
            reconstruct_backpointer_path(result.backpointers, 3, 1, (0, 0), (2, 0)),
            [Position(1, 0), Position(2, 0)],
        )

    def test_all_four_direction_codes_match_native_back_path_decoder(self):
        cases = [
            ((0, 1), (1, 1), 2),  # right: predecessor x-1
            ((1, 0), (1, 1), 3),  # down: predecessor y-1
            ((2, 1), (1, 1), 4),  # left: predecessor x+1
            ((1, 2), (1, 1), 5),  # up: predecessor y+1
        ]
        for start, destination, expected_code in cases:
            with self.subTest(start=start, destination=destination):
                result = build_mobility_map(
                    [1] * 9, 3, 3, start, mobility=1, movement_type=0,
                    terrain_costs={1: (1, 1, 1)},
                )
                destination_index = destination[1] * 3 + destination[0]
                self.assertEqual(result.backpointers[destination_index], expected_code)
                self.assertEqual(
                    reconstruct_backpointer_path(
                        result.backpointers, 3, 3, start, destination
                    ),
                    [Position(*destination)],
                )

    def test_movement_type_selects_walk_hover_or_fly_cost(self):
        row = (9, 1, 2)
        walk = build_mobility_map(
            [0, 0], 2, 1, (0, 0), mobility=1, movement_type=0,
            terrain_costs={0: row},
        )
        hover = build_mobility_map(
            [0, 0], 2, 1, (0, 0), mobility=1, movement_type=1,
            terrain_costs={0: row},
        )
        fly = build_mobility_map(
            [0, 0], 2, 1, (0, 0), mobility=1, movement_type=2,
            terrain_costs={0: row},
        )
        self.assertFalse(walk.can_reach((1, 0)))
        self.assertTrue(hover.can_reach((1, 0)))
        self.assertEqual(hover.remaining_at((1, 0)), 1)
        self.assertFalse(fly.can_reach((1, 0)))

    def test_occupied_cells_use_native_fixed_cost_36(self):
        unreach = build_mobility_map(
            [0, 0], 2, 1, (0, 0), mobility=4, movement_type=0,
            terrain_costs=self.costs(1), unit_placed=[0, 1],
        )
        self.assertFalse(unreach.can_reach((1, 0)))

        reach = build_mobility_map(
            [0, 0], 2, 1, (0, 0), mobility=36, movement_type=0,
            terrain_costs=self.costs(1), unit_placed=[0, 1],
        )
        self.assertTrue(reach.can_reach((1, 0)))
        self.assertEqual(reach.remaining_at((1, 0)), 1)

    def test_zero_cost_cells_do_not_create_backpointer_cycles(self):
        result = build_mobility_map(
            [0] * 4, 2, 2, (0, 0), mobility=1, movement_type=0,
            terrain_costs=self.costs(0),
        )
        self.assertTrue(all(result.can_reach((x, y)) for y in range(2) for x in range(2)))
        for destination in [(1, 0), (0, 1), (1, 1)]:
            path = reconstruct_backpointer_path(
                result.backpointers, 2, 2, (0, 0), destination
            )
            self.assertTrue(path)

    def test_unit_placement_grid_mirrors_map_unit_list(self):
        placed = build_unit_placement_grid(
            3, 2, [Position(0, 0), (2, 1), Position(0, 0)]
        )
        self.assertEqual(placed, bytes([
            1, 0, 0,
            0, 0, 1,
        ]))

    def test_empty_cell_near_cell_returns_requested_empty_cell(self):
        placed = build_unit_placement_grid(5, 5, [Position(0, 0)])
        self.assertEqual(empty_cell_near_cell(placed, 5, 5, Position(2, 2)), Position(2, 2))

    def test_empty_cell_near_cell_uses_native_clockwise_manhattan_ring_order(self):
        placed = build_unit_placement_grid(5, 5, [Position(2, 2)])
        self.assertEqual(empty_cell_near_cell(placed, 5, 5, Position(2, 2)), Position(2, 1))

        # With the first (top) candidate occupied, the native scan checks right next.
        placed = build_unit_placement_grid(5, 5, [Position(2, 2), Position(2, 1)])
        self.assertEqual(empty_cell_near_cell(placed, 5, 5, Position(2, 2)), Position(3, 2))

    def test_empty_cell_near_cell_respects_map_edges_and_native_radius_cap(self):
        placed = build_unit_placement_grid(3, 3, [Position(0, 0)])
        self.assertEqual(empty_cell_near_cell(placed, 3, 3, Position(0, 0)), Position(1, 0))
        with self.assertRaisesRegex(ValueError, "radius-99"):
            empty_cell_near_cell(bytes([1]), 1, 1, Position(0, 0))

    def test_unit_placement_grid_rejects_missing_or_out_of_bounds_cells(self):
        with self.assertRaisesRegex(ValueError, "missing or malformed"):
            build_unit_placement_grid(2, 2, [None])
        with self.assertRaisesRegex(ValueError, "outside"):
            build_unit_placement_grid(2, 2, [(2, 0)])

    def test_requires_exact_cost_rows_and_valid_dimensions(self):
        with self.assertRaisesRegex(ValueError, "missing terrain cost row"):
            build_mobility_map([7, 7], 2, 1, (0, 0), 1, 0, self.costs(1))
        with self.assertRaisesRegex(ValueError, "expected 3"):
            build_mobility_map([0, 0], 2, 1, (0, 0), 1, 0, {0: [1]})
        with self.assertRaisesRegex(ValueError, "movement_type"):
            build_mobility_map([0], 1, 1, (0, 0), 1, 3, self.costs(1))
        with self.assertRaisesRegex(ValueError, "terrain grid"):
            build_mobility_map([0], 2, 1, (0, 0), 1, 0, self.costs(1))
        with self.assertRaisesRegex(ValueError, "unknown native field"):
            field_type_id("??")


if __name__ == "__main__":
    unittest.main()
