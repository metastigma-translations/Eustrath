from __future__ import annotations

import unittest
from unittest.mock import patch

from tools.ai_move_pattern import (
    build_native_ai_move_pattern_map,
    select_native_ai_move_pattern_target,
    route_native_ai_move_pattern,
)
from tools.mobility_map import MobilityMap
from tools.runtime_state import PilotState, Position, Region, RuntimeState, UnitState, UnitTarget
from tools.validate_maps import FieldTypeGrid


class NativeAIMovePatternSelectionTests(unittest.TestCase):
    def make_state(
        self,
        move_pattern: int,
        *,
        units: tuple[tuple[str, Position, int], ...] = (),
    ):
        state = RuntimeState()
        active = UnitState(
            name="Active",
            cell_position=Position(2, 2),
            move_pattern=move_pattern,
            pilot_name="ActivePilot",
        )
        state.units[active.name] = active
        state.pilots["ActivePilot"] = PilotState(name="ActivePilot", faction=0)
        map_names = ["Active"]
        for index, (name, position, faction) in enumerate(units):
            unit = UnitState(
                name=name,
                cell_position=position,
                pilot_name=f"Pilot{index}",
            )
            state.units[name] = unit
            state.pilots[unit.pilot_name] = PilotState(
                name=unit.pilot_name, faction=faction
            )
            map_names.append(name)
        state.stage.active_unit = "Active"
        state.stage.map_units[:] = map_names
        state.stage.live_units[:] = list(map_names)
        grid = FieldTypeGrid(
            path="<ai-move-pattern-test>",
            width=5,
            height=5,
            field_types=(1,) * 25,
        )
        return state, active, grid

    def select(self, state, grid, **kwargs):
        with (
            patch("tools.ai_move_pattern.calculate_mobility", return_value=2),
            patch("tools.ai_move_pattern.calculate_movement_type", return_value=0),
        ):
            return select_native_ai_move_pattern_target(state, grid, **kwargs)

    def test_native_ai_map_uses_ai_mobility_plus_10000_and_no_occupancy_penalty(self):
        state, _active, grid = self.make_state(
            0, units=(("Enemy", Position(2, 1), 1),)
        )
        with (
            patch("tools.ai_move_pattern.calculate_mobility", return_value=2),
            patch("tools.ai_move_pattern.calculate_movement_type", return_value=0),
        ):
            mobility = build_native_ai_move_pattern_map(state, grid)

        self.assertEqual(mobility.remaining_at((2, 2)), 10003)
        self.assertEqual(mobility.remaining_at((2, 1)), 10002)
        self.assertEqual(mobility.remaining_at((2, 0)), 10001)

    def test_pattern_zero_chooses_nearest_enemy_and_keeps_first_equal_distance(self):
        state, _active, grid = self.make_state(
            0,
            units=(
                ("Far", Position(0, 0), 1),
                ("NearFirst", Position(2, 1), 1),
                ("NearSecond", Position(3, 2), 1),
            ),
        )
        result = self.select(state, grid)

        self.assertEqual(result.selection_kind, "nearest_enemy")
        self.assertEqual(result.selected_unit_name, "NearFirst")
        self.assertEqual(result.selected_position, Position(2, 1))
        self.assertEqual(result.selection_score, 1)

    def test_pattern_zero_scans_map_unit_list_not_live_units(self):
        state, _active, grid = self.make_state(
            0,
            units=(("MapEnemy", Position(2, 1), 1),),
        )
        live_only = UnitState(
            name="LiveOnly",
            cell_position=Position(2, 2),
            pilot_name="LivePilot",
        )
        state.units[live_only.name] = live_only
        state.pilots["LivePilot"] = PilotState(name="LivePilot", faction=1)
        state.stage.live_units.append(live_only.name)

        result = self.select(state, grid)

        self.assertEqual(result.selected_unit_name, "MapEnemy")
        self.assertEqual(result.selected_position, Position(2, 1))

    def test_pattern_one_chooses_enemy_cell_with_highest_remaining_mobility(self):
        state, _active, grid = self.make_state(
            1,
            units=(
                ("FirstAdjacent", Position(2, 1), 1),
                ("Farther", Position(4, 4), 1),
            ),
        )
        result = self.select(state, grid)

        self.assertEqual(result.selection_kind, "highest_enemy_mobility")
        self.assertEqual(result.selected_unit_name, "FirstAdjacent")
        self.assertEqual(result.selected_position, Position(2, 1))
        self.assertEqual(result.selection_score, 10002)

    def test_pattern_one_keeps_first_map_unit_when_mobility_ties(self):
        state, _active, grid = self.make_state(
            1,
            units=(
                ("First", Position(2, 1), 1),
                ("Second", Position(3, 2), 1),
            ),
        )
        result = self.select(state, grid)

        self.assertEqual(result.selected_unit_name, "First")
        self.assertEqual(result.selection_score, 10002)

    def test_pattern_two_uses_target_unit_cell_position(self):
        state, active, grid = self.make_state(
            2, units=(("Designated", Position(4, 3), 1),)
        )
        active.target = UnitTarget(kind="unit", unit_name="Designated")

        result = self.select(state, grid)

        self.assertEqual(result.selection_kind, "target_unit")
        self.assertEqual(result.selected_unit_name, "Designated")
        self.assertEqual(result.selected_position, Position(4, 3))
        self.assertIsNone(result.selection_score)

    def test_pattern_three_uses_target_pos(self):
        state, active, grid = self.make_state(3)
        active.target = UnitTarget(
            kind="position", position=Position(0, 4)
        )

        result = self.select(state, grid)

        self.assertEqual(result.selection_kind, "target_position")
        self.assertEqual(result.selected_position, Position(0, 4))
        self.assertIsNone(result.selected_unit_name)

    def test_pattern_four_scans_target_region_in_native_x_then_y_order(self):
        state, active, grid = self.make_state(4)
        active.target = UnitTarget(
            kind="region", region=Region(1, 1, 1, 2)
        )
        values = [0] * 25
        values[1 * 5 + 1] = 9
        values[2 * 5 + 1] = 9
        mobility = MobilityMap(
            width=5,
            height=5,
            cell_mobility=tuple(values),
            backpointers=bytes(25),
            start=Position(2, 2),
        )

        result = self.select(state, grid, mobility_map=mobility)

        self.assertEqual(result.selection_kind, "target_region")
        self.assertEqual(result.selected_position, Position(1, 1))
        self.assertEqual(result.selection_score, 9)

    def test_pattern_five_has_no_target(self):
        state, _active, grid = self.make_state(5)
        result = self.select(state, grid)

        self.assertEqual(result.selection_kind, "no_target")
        self.assertIsNone(result.selected_position)
        self.assertIsNone(result.selected_unit_name)
        self.assertEqual(result.mobility_map.remaining_at((2, 2)), 10001)


class NativeAIMovePatternRoutingTests(unittest.TestCase):
    def make_state(self, *args, **kwargs):
        return NativeAIMovePatternSelectionTests.make_state(self, *args, **kwargs)

    def make_selection(self, state, active, grid):
        with (
            patch("tools.ai_move_pattern.calculate_mobility", return_value=2),
            patch("tools.ai_move_pattern.calculate_movement_type", return_value=0),
        ):
            return select_native_ai_move_pattern_target(state, grid)

    def test_route_starts_at_actor_and_stays_put_without_an_occupied_chain(self):
        state, active, grid = self.make_state(
            2, units=(("Target", Position(3, 3), 1),)
        )
        active.cell_position = Position(0, 0)
        active.target = UnitTarget(kind="unit", unit_name="Target")
        selection = self.make_selection(state, active, grid)

        with patch("tools.ai_move_pattern.calculate_movement_type", return_value=0):
            route = route_native_ai_move_pattern(state, selection)

        self.assertEqual(route.target_position, Position(3, 3))
        self.assertEqual(route.queue_positions, (Position(0, 0),))
        self.assertEqual(route.selected_approach_position, Position(0, 0))
        self.assertIsNone(route.move_unit_requested_position)
        self.assertIsNone(route.resolved_destination)
        self.assertEqual(route.movement_waypoints, ())

    def test_route_expands_occupied_chain_and_scores_with_target_rooted_map(self):
        state, active, grid = self.make_state(2)
        active.cell_position = Position(0, 0)
        active.target = UnitTarget(kind="unit", unit_name="Target")
        ally = UnitState(
            name="Ally", cell_position=Position(1, 0), pilot_name="AllyPilot"
        )
        target = UnitState(
            name="Target", cell_position=Position(2, 0), pilot_name="TargetPilot"
        )
        state.units[ally.name] = ally
        state.units[target.name] = target
        state.pilots["AllyPilot"] = PilotState(name="AllyPilot", faction=0)
        state.pilots["TargetPilot"] = PilotState(name="TargetPilot", faction=1)
        state.stage.map_units[:] = ["Active", "Ally", "Target"]
        state.stage.live_units[:] = ["Active", "Ally", "Target"]
        selection = self.make_selection(state, active, grid)

        with patch("tools.ai_move_pattern.calculate_movement_type", return_value=0):
            route = route_native_ai_move_pattern(state, selection)

        self.assertEqual(
            route.queue_positions,
            (Position(0, 0), Position(1, 0), Position(2, 0)),
        )
        self.assertEqual(route.selected_approach_position, Position(2, 0))
        self.assertEqual(route.move_unit_requested_position, Position(2, 0))
        self.assertEqual(route.resolved_destination, Position(3, 0))
        self.assertEqual(route.movement_waypoints, (Position(3, 0),))

    def test_route_uses_occupied_target_and_resolves_enemy_safe_approach(self):
        state, active, grid = self.make_state(
            2, units=(("Target", Position(2, 1), 1),)
        )
        active.target = UnitTarget(kind="unit", unit_name="Target")
        selection = self.make_selection(state, active, grid)

        with patch("tools.ai_move_pattern.calculate_movement_type", return_value=0):
            route = route_native_ai_move_pattern(state, selection)

        self.assertEqual(
            route.queue_positions,
            (Position(2, 2), Position(2, 1)),
        )
        self.assertEqual(route.selected_approach_position, Position(2, 1))
        self.assertEqual(route.move_unit_requested_position, Position(2, 1))
        self.assertEqual(route.resolved_destination, Position(2, 0))
        self.assertEqual(route.movement_waypoints, (Position(2, 0),))


if __name__ == "__main__":
    unittest.main()
