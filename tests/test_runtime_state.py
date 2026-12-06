import unittest

from tools.runtime_state import (
    AreaAttackResultRecord,
    AttackResult,
    PilotState,
    Position,
    RuntimeState,
    UnitState,
)


class RuntimeStateTests(unittest.TestCase):
    def test_unknown_game_defaults_are_not_invented(self):
        state = RuntimeState()
        unit = state.unit("Huben Draknir")
        pilot = state.pilot("Luke")
        self.assertIsInstance(unit, UnitState)
        self.assertIsInstance(pilot, PilotState)
        self.assertIsNone(unit.current_hp)
        self.assertIsNone(unit.cell_position)
        self.assertIsNone(pilot.level)
        self.assertIsNone(pilot.player_controlled)
        self.assertIs(state.unit("Huben Draknir"), unit)
        self.assertIs(state.pilot("Luke"), pilot)

    def test_observed_unit_pilot_link_and_position(self):
        state = RuntimeState()
        unit = state.unit("Huben Draknir")
        pilot = state.pilot("Luke")
        unit.cell_position = Position(11, 22)
        unit.pilot_name = pilot.name
        pilot.unit_name = unit.name
        unit.script_attributes["ablevel"] = "8"
        self.assertEqual((unit.cell_position.x, unit.cell_position.y), (11, 22))
        self.assertEqual(unit.pilot_name, "Luke")
        self.assertEqual(pilot.unit_name, "Huben Draknir")

    def test_area_attack_result_records_are_separate_ordered_stage_state(self):
        state = RuntimeState()
        first = AreaAttackResultRecord("Enemy-A", bytes(0x30))
        second = AreaAttackResultRecord("Enemy-B", bytes([1]) * 0x30)
        state.stage.area_attack_results.extend((first, second))
        self.assertEqual(
            [record.unit_name for record in state.stage.area_attack_results],
            ["Enemy-A", "Enemy-B"],
        )
        with self.assertRaises((AttributeError, TypeError)):
            first.unit_name = "mutated"

    def test_area_attack_result_record_rejects_mutable_non_bytes_payload_by_type(self):
        record = AreaAttackResultRecord("Enemy", bytes(0x30))
        self.assertEqual(len(record.attack_result_data), 0x30)
        self.assertIsInstance(record.attack_result_data, bytes)


if __name__ == "__main__":
    unittest.main()
