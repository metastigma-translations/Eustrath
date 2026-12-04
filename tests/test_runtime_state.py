import unittest

from tools.runtime_state import PilotState, Position, RuntimeState, UnitState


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


if __name__ == "__main__":
    unittest.main()
