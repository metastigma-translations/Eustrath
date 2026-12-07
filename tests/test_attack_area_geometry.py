import math
import unittest

from tools.attack_area_geometry import (
    can_attack_cell,
    native_area_attack_gain_score,
    resolve_mass_attack_area_shape,
    select_ai_area_attack_aim_point,
    select_ai_area_attack_targets,
    select_player_area_attack_targets,
)
from tools.runtime_state import (
    AttackAreaState, PilotAbility, PilotState, Position, RuntimeState, UnitState,
)
from tools.unit_movement_stats import resolve_unit_info
from tools.validate_maps import FieldTypeGrid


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





class AIAreaAttackSelectionTests(unittest.TestCase):
    def make_runtime(self, *, area_model="Ignar Trakhis", area_weapon_id=2):
        state = RuntimeState()
        attacker = UnitState(name=area_model, unit_info_name=area_model)
        attacker.cell_position = Position(10, 10)
        attacker.pilot_name = "Attacker Pilot"
        resolve_unit_info(attacker)
        state.units[attacker.name] = attacker
        state.pilots[attacker.pilot_name] = PilotState(
            name=attacker.pilot_name,
            ability=PilotAbility(),
            faction=0,
            level=10,
            will_power=100,
            will_power_change=0,
            pp_levels=(0,) * 15,
            pp_flags=(0,) * 15,
        )
        state.stage.active_unit = attacker.name
        state.stage.live_units[:] = [attacker.name]
        return state, attacker

    def add_unit(self, state, name, position, faction):
        unit = UnitState(
            name=name,
            unit_info_name="Inishiard",
            cell_position=position,
            pilot_name=f"Pilot {name}",
        )
        resolve_unit_info(unit)
        state.units[name] = unit
        state.pilots[unit.pilot_name] = PilotState(
            name=unit.pilot_name,
            ability=PilotAbility(),
            faction=faction,
            level=10,
            will_power=100,
            pp_levels=(0,) * 15,
            pp_flags=(0,) * 15,
        )
        state.stage.live_units.append(name)
        return unit

    @staticmethod
    def map_grid(width=21, height=21):
        return FieldTypeGrid(
            path="<ai-area-search>",
            width=width,
            height=height,
            field_types=(1,) * (width * height),
        )

    def test_gain_counts_enemies_minus_allies_and_requires_more_than_two_enemies(self):
        state, attacker = self.make_runtime()
        attack_position = attacker.cell_position
        for name, pos, faction in (
            ("Enemy A", Position(10, 9), 1),
            ("Enemy B", Position(11, 10), 1),
            ("Enemy C", Position(10, 11), 1),
            ("Ally A", Position(9, 10), 0),
        ):
            self.add_unit(state, name, pos, faction)

        gain = native_area_attack_gain_score(
            state,
            attacker.name,
            3,
            attack_position,
            Position(10, 10),
            2,
        )
        self.assertEqual(gain, 2)

        # Only two enemies in the attack area: the native method returns zero.
        state.stage.live_units.remove("Enemy C")
        gain = native_area_attack_gain_score(
            state,
            attacker.name,
            3,
            attack_position,
            Position(10, 10),
            2,
        )
        self.assertEqual(gain, 0)

    def test_linear_ai_search_scans_only_native_perimeter_and_selects_best_point(self):
        state, attacker = self.make_runtime()
        for index, y in enumerate((9, 8, 7)):
            self.add_unit(state, f"Enemy {index}", Position(10, y), 1)
        self.add_unit(state, "Ally", Position(10, 6), 0)

        selection = select_ai_area_attack_aim_point(
            state, attacker.name, 2, field_grid=self.map_grid()
        )

        self.assertTrue(selection.selected)
        self.assertEqual(selection.area_class_name, "LinearAttackArea")
        self.assertEqual(selection.reach, 16)
        self.assertEqual(selection.gain, 2)
        # Strict-greater tie handling preserves the first perimeter point
        # that reaches the maximum gain; x=9 already covers this narrow line.
        self.assertEqual(selection.aim_point, Position(9, 0))
        self.assertEqual(selection.candidate_points_tested, 84)

    def test_circular_and_bigbang_ai_paths_score_the_initial_area_without_scanning(self):
        state, attacker = self.make_runtime(area_model="Legnus")
        for index, position in enumerate((
            Position(10, 9), Position(11, 10), Position(10, 11),
        )):
            self.add_unit(state, f"Enemy {index}", position, 1)

        # Legnus ends in areaWeaponId 4 (BigBang), whose aim direction is unused.
        selection = select_ai_area_attack_aim_point(
            state, attacker.name, 4, field_grid=self.map_grid()
        )

        self.assertTrue(selection.selected)
        self.assertEqual(selection.area_class_name, "BigBangAttackArea")
        self.assertEqual(selection.gain, 3)
        self.assertEqual(selection.aim_point, attacker.cell_position)
        self.assertEqual(selection.candidate_points_tested, 1)

    def test_nil_target_ai_search_rejects_small_live_unit_count_and_arch_thunder(self):
        state, attacker = self.make_runtime()
        self.add_unit(state, "Enemy A", Position(10, 9), 1)
        self.add_unit(state, "Enemy B", Position(10, 8), 1)

        too_small = select_ai_area_attack_aim_point(
            state, attacker.name, 2, field_grid=self.map_grid()
        )
        self.assertFalse(too_small.selected)
        self.assertEqual(too_small.candidate_points_tested, 0)

        # The native liveUnits.count guard runs before the Arch Thunder ID0
        # rejection; move to four live Units to exercise that later branch.
        self.add_unit(state, "Enemy C", Position(10, 7), 1)
        with self.assertRaisesRegex(ValueError, "rejects Arch Thunder"):
            select_ai_area_attack_aim_point(
                state, attacker.name, 0, field_grid=self.map_grid()
            )

    def test_gain_requires_active_unit_and_known_non_nil_pilot_factions(self):
        state, attacker = self.make_runtime()
        self.add_unit(state, "Enemy A", Position(10, 9), 1)
        self.add_unit(state, "Enemy B", Position(10, 8), 1)
        self.add_unit(state, "Enemy C", Position(10, 7), 1)

        state.stage.active_unit = None
        with self.assertRaisesRegex(ValueError, "GameStage.activeUnit"):
            native_area_attack_gain_score(
                state, attacker.name, 3,
                attacker.cell_position, attacker.cell_position, 2,
            )
        state.stage.active_unit = attacker.name
        state.pilots["Pilot Enemy A"].faction = None
        with self.assertRaisesRegex(ValueError, "unresolved Pilot faction"):
            native_area_attack_gain_score(
                state, attacker.name, 3,
                attacker.cell_position, attacker.cell_position, 2,
            )




class NativeAIAreaTargetSelectionTests(unittest.TestCase):
    def make_selected_bigbang(self):
        state = RuntimeState()
        attacker = UnitState(
            name="Legnus",
            unit_info_name="Legnus",
            cell_position=Position(10, 10),
            pilot_name="Attacker Pilot",
        )
        resolve_unit_info(attacker)
        state.units[attacker.name] = attacker
        state.pilots[attacker.pilot_name] = PilotState(
            name=attacker.pilot_name,
            ability=PilotAbility(),
            faction=0,
            level=10,
            will_power=100,
            pp_levels=(0,) * 15,
            pp_flags=(0,) * 15,
        )
        state.stage.active_unit = attacker.name
        state.stage.live_units[:] = [attacker.name]
        for name, pos in (
            ("Enemy A", Position(10, 9)),
            ("Enemy B", Position(11, 10)),
            ("Enemy C", Position(10, 11)),
            ("Outside", Position(15, 15)),
        ):
            unit = UnitState(name=name, unit_info_name="Inishiard", cell_position=pos)
            resolve_unit_info(unit)
            state.units[name] = unit
            state.stage.live_units.append(name)
        return state, attacker

    def test_selects_live_targets_after_ai_aim_and_preserves_live_order(self):
        state, attacker = self.make_selected_bigbang()
        aim = select_ai_area_attack_aim_point(
            state,
            attacker.name,
            4,
            field_grid=FieldTypeGrid("<ai-area-targets>", 21, 21, (1,) * 441),
        )

        selection = select_ai_area_attack_targets(state, aim)

        self.assertEqual(selection.area_weapon_id, 4)
        self.assertEqual(selection.area_class_name, "BigBangAttackArea")
        self.assertEqual(
            tuple(target.unit_name for target in selection.targets),
            ("Enemy A", "Enemy B", "Enemy C"),
        )
        self.assertEqual(
            tuple(target.distance_from_attacker for target in selection.targets),
            (1, 1, 1),
        )

    def test_unselected_ai_shape_has_no_targets_and_does_not_mutate_state(self):
        state, attacker = self.make_selected_bigbang()
        state.stage.live_units[:] = [attacker.name, "Enemy A", "Enemy B"]
        state.stage.live_units.extend(("Enemy C", "Outside"))
        # Make the three in-range units allies, so the gain is negative/zero.
        for unit_name in ("Enemy A", "Enemy B", "Enemy C"):
            state.units[unit_name].pilot_name = attacker.pilot_name
        before = tuple(state.stage.live_units)
        aim = select_ai_area_attack_aim_point(
            state,
            attacker.name,
            4,
            field_grid=FieldTypeGrid("<ai-area-empty>", 21, 21, (1,) * 441),
        )
        self.assertFalse(aim.selected)
        selection = select_ai_area_attack_targets(state, aim)
        self.assertEqual(selection.targets, ())
        self.assertEqual(tuple(state.stage.live_units), before)



if __name__ == "__main__":
    unittest.main()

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



class PlayerSelectedAreaTargetSelectionTests(unittest.TestCase):
    def make_state(self):
        state = RuntimeState()
        positions = {
            "Attacker": Position(10, 10),
            "FirstTarget": Position(10, 12),
            "SecondTarget": Position(12, 10),
            "Outside": Position(14, 14),
        }
        state.stage.active_unit = "Attacker"
        state.stage.live_units[:] = list(positions)
        for name, position in positions.items():
            state.units[name] = UnitState(name=name, cell_position=position)
        return state

    def make_area(self):
        return AttackAreaState(
            attacker_unit_name="Attacker",
            weapon_index=3,
            area_weapon_id=4,
            area_class_name="BigBangAttackArea",
            attack_position=Position(10, 10),
            aim_point=Position(12, 12),
            reach=5,
        )

    def test_player_uses_selected_area_without_ai_candidate_scan_or_three_unit_gate(self):
        state = self.make_state()
        state.stage.live_units[:] = ["Attacker", "FirstTarget", "Outside"]
        result = select_player_area_attack_targets(state, self.make_area())
        self.assertEqual(result.area_weapon_id, 4)
        self.assertEqual(result.area_class_name, "BigBangAttackArea")
        self.assertEqual(result.aim_point, Position(12, 12))
        self.assertEqual(result.target_unit_names, ("FirstTarget",))
        self.assertEqual(result.reach, 5)

    def test_player_selected_area_preserves_live_order_and_includes_all_factions(self):
        state = self.make_state()
        result = select_player_area_attack_targets(state, self.make_area())
        self.assertEqual(
            result.target_unit_names,
            ("FirstTarget", "SecondTarget"),
        )

    def test_player_selected_area_rejects_stale_attacker_origin_and_arch_thunder(self):
        state = self.make_state()
        stale = AttackAreaState(
            attacker_unit_name="Attacker",
            weapon_index=3,
            area_weapon_id=4,
            area_class_name="BigBangAttackArea",
            attack_position=Position(9, 10),
            aim_point=Position(12, 12),
            reach=5,
        )
        with self.assertRaisesRegex(ValueError, "origin is stale"):
            select_player_area_attack_targets(state, stale)
        arch = AttackAreaState(
            attacker_unit_name="Attacker",
            weapon_index=5,
            area_weapon_id=0,
            area_class_name="CircularAttackArea",
            attack_position=Position(10, 10),
            aim_point=Position(12, 12),
            reach=5,
        )
        with self.assertRaisesRegex(ValueError, "Arch Thunder"):
            select_player_area_attack_targets(state, arch)

