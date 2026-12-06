from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tools.headless_runtime import HeadlessScenarioRuntime
from tools.runtime_state import Position, UnitState
from tools.unit_movement_stats import resolve_unit_info
from tools.weapon_info import OPTIMUS_TIANERX_WEAPONS


class EventAttackMovementRuntimeTests(unittest.TestCase):
    @staticmethod
    def make_runtime(
        directory: Path,
        *,
        attacker_position: Position,
        opponent_position: Position,
        width: int = 9,
        height: int = 7,
        map_units: tuple[str, ...] | None = None,
    ):
        Path(directory, "EventMove.fd").write_text(
            ("pl " * width + "\n") * height,
            encoding="utf-8",
        )
        runtime = HeadlessScenarioRuntime(map_directory=Path(directory))

        attacker = UnitState(name="Tianerx")
        attacker.unit_info_name = "Tianerx Optimus"
        resolve_unit_info(attacker)
        attacker.weapon_info_set = "tianerx_optimus"
        attacker.num_weapons = len(OPTIMUS_TIANERX_WEAPONS)
        attacker.cell_position = attacker_position
        runtime.state.units[attacker.name] = attacker

        opponent = UnitState(name="Opponent")
        opponent.unit_info_name = "PyroKnight"
        resolve_unit_info(opponent)
        opponent.cell_position = opponent_position
        runtime.state.units[opponent.name] = opponent

        if map_units is None:
            runtime.state.stage.map_units = [attacker.name, opponent.name]
        else:
            runtime.state.stage.map_units = list(map_units)
        runtime.state.stage.map_data_filename = "EventMove"
        return runtime, attacker, opponent

    def test_selected_weapon_range_builds_10000_mobility_map_and_moves_on_native_path(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime, attacker, opponent = self.make_runtime(
                Path(directory),
                attacker_position=Position(1, 3),
                opponent_position=Position(6, 3),
            )
            result = runtime.move_unit_for_event_attack(
                attacker.name, opponent.name, 0
            )

        self.assertFalse(result.selection.already_in_range)
        self.assertTrue(result.selection.found_candidate)
        # The best remaining-mobility cell in weapon 0's 1..4 range is the
        # closest legal candidate to the attacker's starting position.
        self.assertEqual(result.selection.destination, Position(2, 3))
        self.assertEqual(result.selection.remaining_mobility, 10000)
        self.assertEqual(result.waypoints, (Position(2, 3),))
        self.assertTrue(result.movement_applied)
        self.assertEqual(attacker.cell_position, Position(2, 3))

        event = next(
            item for item in runtime.state.scene_events
            if item.get("type") == "event_attack_movement_processed"
        )
        self.assertEqual(event["method"], "Map.moveUnitForEventAttackBy:opponent:weapon:")
        self.assertEqual(event["weapon_name"], OPTIMUS_TIANERX_WEAPONS[0].name)
        self.assertEqual(event["minimum_range"], 1)
        self.assertEqual(event["maximum_range"], 4)
        self.assertEqual(event["mobility_argument"], 10000)
        self.assertTrue(event["movement_applied"])
        self.assertFalse(event["visual_animation_simulated"])
        self.assertFalse(event["move_sound_simulated"])

    def test_already_in_selected_weapon_range_returns_before_loading_map(self):
        runtime = HeadlessScenarioRuntime()
        attacker = runtime.state.unit("Tianerx")
        attacker.unit_info_name = "Tianerx Optimus"
        resolve_unit_info(attacker)
        attacker.weapon_info_set = "tianerx_optimus"
        attacker.num_weapons = len(OPTIMUS_TIANERX_WEAPONS)
        attacker.cell_position = Position(1, 1)
        opponent = runtime.state.unit("Opponent")
        opponent.cell_position = Position(3, 1)

        result = runtime.move_unit_for_event_attack(
            attacker.name, opponent.name, 0
        )

        self.assertTrue(result.selection.already_in_range)
        self.assertFalse(result.selection.found_candidate)
        self.assertEqual(result.waypoints, ())
        self.assertFalse(result.movement_applied)
        self.assertEqual(attacker.cell_position, Position(1, 1))
        event = next(
            item for item in runtime.state.scene_events
            if item.get("type") == "event_attack_movement_skipped"
        )
        self.assertEqual(event["current_distance"], 2)

    def test_no_candidate_keeps_start_position_and_records_native_alert_request(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime, attacker, opponent = self.make_runtime(
                Path(directory),
                attacker_position=Position(1, 1),
                opponent_position=Position(0, 0),
                width=2,
                height=2,
            )
            # Thunderbolt has native minimum range 3; every radius-3+
            # candidate is outside this 2x2 map.
            result = runtime.move_unit_for_event_attack(
                attacker.name, opponent.name, 4
            )

        self.assertFalse(result.selection.already_in_range)
        self.assertFalse(result.selection.found_candidate)
        self.assertEqual(result.selection.destination, Position(1, 1))
        self.assertFalse(result.movement_applied)
        self.assertEqual(attacker.cell_position, Position(1, 1))
        event = next(
            item for item in runtime.state.scene_events
            if item.get("type") == "event_attack_movement_processed"
        )
        self.assertTrue(event["native_alert_requested"])
        self.assertEqual(
            result.failure_reason,
            "no reachable unoccupied cell within selected weapon range",
        )

    def test_direct_map_move_path_does_not_add_game_stage_map_membership_gate(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime, attacker, opponent = self.make_runtime(
                Path(directory),
                attacker_position=Position(1, 3),
                opponent_position=Position(6, 3),
                map_units=("Opponent",),
            )
            result = runtime.move_unit_for_event_attack(
                attacker.name, opponent.name, 0
            )

        self.assertTrue(result.movement_applied)
        self.assertEqual(attacker.cell_position, Position(2, 3))

    def test_unknown_weapon_table_and_invalid_indices_fail_closed(self):
        runtime = HeadlessScenarioRuntime()
        attacker = runtime.state.unit("Tianerx")
        attacker.cell_position = Position(1, 1)
        opponent = runtime.state.unit("Opponent")
        opponent.cell_position = Position(5, 1)
        with self.assertRaisesRegex(ValueError, "weapon table"):
            runtime.move_unit_for_event_attack(attacker.name, opponent.name, 0)

        attacker.weapon_info_set = "tianerx_optimus"
        attacker.num_weapons = len(OPTIMUS_TIANERX_WEAPONS)
        for index in (-1, 6, True, 1.5):
            with self.subTest(index=index):
                with self.assertRaises(ValueError):
                    runtime.move_unit_for_event_attack(
                        attacker.name, opponent.name, index
                    )


if __name__ == "__main__":
    unittest.main()
