import math
import unittest

from tools.attack_area_geometry import (
    can_attack_cell,
    resolve_mass_attack_area_shape,
)
from tools.runtime_state import Position


class MassAttackAreaShapeTests(unittest.TestCase):
    def test_native_area_id_switch_table(self):
        expected = {
            0: "CircularAttackArea",
            1: "BlazeSpoutAttackArea",
            2: "LinearAttackArea",
            3: "CircularAttackArea",
            4: "BigBangAttackArea",
            5: "CircularAttackArea",
            6: "CircularAttackArea",
        }
        for area_id, class_name in expected.items():
            with self.subTest(area_id=area_id):
                self.assertEqual(
                    resolve_mass_attack_area_shape(area_id).class_name,
                    class_name,
                )

    def test_ids_outside_native_switch_return_nil_as_error(self):
        for area_id in (-1, 7, 8):
            with self.subTest(area_id=area_id):
                with self.assertRaises(ValueError):
                    resolve_mass_attack_area_shape(area_id)

    def test_circle_uses_inclusive_manhattan_radius_and_includes_origin(self):
        origin = Position(10, 10)
        self.assertTrue(can_attack_cell(3, origin, origin, 3, Position(10, 10)))
        self.assertTrue(can_attack_cell(3, origin, origin, 3, Position(12, 11)))
        self.assertFalse(can_attack_cell(3, origin, origin, 3, Position(12, 12)))

    def test_bigbang_is_three_cells_wide_cross_excluding_origin(self):
        origin = Position(5, 5)
        self.assertFalse(can_attack_cell(4, origin, Position(10, 10), 4, origin))
        self.assertTrue(can_attack_cell(4, origin, Position(10, 10), 4, Position(6, 8)))
        self.assertTrue(can_attack_cell(4, origin, Position(10, 10), 4, Position(8, 6)))
        self.assertFalse(can_attack_cell(4, origin, Position(10, 10), 4, Position(7, 7)))
        self.assertFalse(can_attack_cell(4, origin, Position(10, 10), 4, Position(6, 10)))

    def test_linear_follows_native_forward_raster_and_excludes_origin(self):
        origin, aim = Position(0, 0), Position(4, 2)
        self.assertFalse(can_attack_cell(2, origin, aim, 8, origin))
        self.assertTrue(can_attack_cell(2, origin, aim, 8, Position(1, 1)))
        self.assertTrue(can_attack_cell(2, origin, aim, 8, Position(2, 1)))
        self.assertTrue(can_attack_cell(2, origin, aim, 8, Position(4, 2)))
        self.assertFalse(can_attack_cell(2, origin, aim, 8, Position(-1, 0)))
        self.assertFalse(can_attack_cell(2, origin, aim, 8, Position(2, 3)))

    def test_linear_axis_aligned_path_and_manhattan_reach(self):
        origin, aim = Position(4, 7), Position(4, 12)
        self.assertTrue(can_attack_cell(2, origin, aim, 4, Position(4, 11)))
        self.assertFalse(can_attack_cell(2, origin, aim, 4, Position(4, 12)))
        self.assertFalse(can_attack_cell(2, origin, aim, 4, Position(5, 8)))
        self.assertTrue(can_attack_cell(2, origin, Position(9, 7), 5, Position(8, 7)))

    def test_blaze_spout_uses_directional_sector_and_manhattan_reach(self):
        origin, aim = Position(0, 0), Position(10, 0)
        self.assertTrue(can_attack_cell(1, origin, aim, 10, Position(4, 1)))
        self.assertTrue(can_attack_cell(1, origin, aim, 10, Position(4, -1)))
        self.assertFalse(can_attack_cell(1, origin, aim, 10, Position(4, 3)))
        self.assertFalse(can_attack_cell(1, origin, aim, 10, Position(-1, 0)))
        self.assertFalse(can_attack_cell(1, origin, aim, 10, Position(0, 0)))

    def test_blaze_spout_quadrant_spread_is_recalculated_from_native_angle(self):
        origin, aim = Position(5, 5), Position(0, 10)
        angle = math.atan2(5, -5)
        spread = 0.4363323152065277 - abs((angle + 2 * math.pi) % (math.pi / 2) - math.pi / 4) / 8
        inside = Position(
            origin.x + round(8 * math.cos(angle + spread * 0.5)),
            origin.y + round(8 * math.sin(angle + spread * 0.5)),
        )
        self.assertTrue(can_attack_cell(1, origin, aim, 16, inside))

    def test_rejects_malformed_positions_and_reach(self):
        with self.assertRaises(ValueError):
            can_attack_cell(3, (0, 0), Position(0, 0), 2, Position(1, 0))
        with self.assertRaises(ValueError):
            can_attack_cell(3, Position(0, 0), Position(0, 0), True, Position(1, 0))
        with self.assertRaises(ValueError):
            can_attack_cell(3, Position(0, 0), Position(0, 0), -1, Position(1, 0))


if __name__ == "__main__":
    unittest.main()


class EventAreaTargetSelectionTests(unittest.TestCase):
    def make_state(self):
        from tools.runtime_state import RuntimeState, UnitState

        state = RuntimeState()
        names_positions = {
            "Attacker": Position(0, 0),
            "Aim": Position(5, 0),
            "EnemyA": Position(3, 0),
            "Ally": Position(2, 1),
            "EnemyB": Position(7, 0),
            "Outside": Position(0, 5),
        }
        state.stage.live_units = list(names_positions)
        for name, position in names_positions.items():
            state.units[name] = UnitState(name=name, cell_position=position)
        return state

    def test_blaze_targets_preserve_live_units_order_and_no_faction_filter(self):
        from tools.attack_area_geometry import select_event_area_attack_targets

        result = select_event_area_attack_targets(
            self.make_state(), "Attacker", "Aim", area_weapon_id=1, reach=8
        )
        self.assertEqual(
            result.target_unit_names,
            ("Aim", "EnemyA", "EnemyB"),
        )
        self.assertEqual(result.area_class_name, "BlazeSpoutAttackArea")
        self.assertEqual(result.aim_point, Position(5, 0))

    def test_circle_target_selection_ignores_aim_direction(self):
        from tools.attack_area_geometry import select_event_area_attack_targets

        result = select_event_area_attack_targets(
            self.make_state(), "Attacker", "Aim", area_weapon_id=3, reach=3
        )
        self.assertEqual(result.target_unit_names, ("EnemyA", "Ally"))

    def test_rejects_arch_thunder_and_small_live_unit_count(self):
        from tools.attack_area_geometry import select_event_area_attack_targets
        from tools.runtime_state import RuntimeState

        state = self.make_state()
        with self.assertRaisesRegex(ValueError, "Arch Thunder is separate"):
            select_event_area_attack_targets(state, "Attacker", "Aim", 0, 5)
        state.stage.live_units = ["Attacker", "Aim", "EnemyA"]
        with self.assertRaisesRegex(ValueError, "more than three"):
            select_event_area_attack_targets(state, "Attacker", "Aim", 3, 5)

    def test_rejects_missing_live_unit_position(self):
        from tools.attack_area_geometry import select_event_area_attack_targets

        state = self.make_state()
        state.units["EnemyA"].cell_position = None
        with self.assertRaisesRegex(ValueError, "unresolved cellPosition"):
            select_event_area_attack_targets(state, "Attacker", "Aim", 3, 5)

    def test_bigbang_selects_any_faction_in_cross_in_native_order(self):
        from tools.attack_area_geometry import select_event_area_attack_targets

        state = self.make_state()
        result = select_event_area_attack_targets(
            state, "Attacker", "Aim", area_weapon_id=4, reach=5
        )
        self.assertEqual(result.target_unit_names, ("Aim", "EnemyA", "Ally", "Outside"))
