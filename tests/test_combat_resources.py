import unittest

from tools.combat_resources import use_weapon_resources
from tools.runtime_state import PilotState, RuntimeState, UnitState
from tools.unit_movement_stats import resolve_unit_info
from tools.weapon_info import OPTIMUS_TIANERX_WEAPONS


class WeaponResourceTests(unittest.TestCase):
    def make_state(self, *, pilot=True, energy=250, ammo=None):
        state = RuntimeState()
        unit = UnitState(name="Tianerx")
        unit.unit_info_name = "Tianerx Optimus"
        resolve_unit_info(unit)
        unit.weapon_info_set = "tianerx_optimus"
        unit.num_weapons = len(OPTIMUS_TIANERX_WEAPONS)
        unit.ammo = tuple(ammo if ammo is not None else (-1,) * 6)
        unit.current_energy = energy
        if pilot:
            unit.pilot_name = "Tianerx Pilot"
            state.pilots[unit.pilot_name] = PilotState(
                name=unit.pilot_name,
                level=1,
                pp_levels=(0,) * 15,
                pp_flags=(0,) * 15,
            )
        state.units[unit.name] = unit
        return state, unit

    def test_used_weapon_charges_energy_and_accumulates_will_cost(self):
        state, unit = self.make_state(ammo=(-1, -1, -1, -1, -1, 2))
        pilot = state.pilots[unit.pilot_name]
        result = use_weapon_resources(state, unit.name, 5)
        self.assertEqual(result.weapon_name, "Arch Thunder")
        self.assertEqual(result.energy_cost, 150)
        self.assertEqual(result.energy_before, 250)
        self.assertEqual(result.energy_after, 100)
        self.assertEqual(unit.current_energy, 100)
        self.assertEqual((result.ammo_before, result.ammo_after), (2, 1))
        self.assertEqual(unit.ammo[5], 1)
        self.assertEqual(result.will_power_change_delta, -15)
        self.assertEqual(pilot.will_power_change, -15)

    def test_unlimited_ammo_marker_is_not_decremented(self):
        state, unit = self.make_state()
        result = use_weapon_resources(state, unit.name, 4)
        self.assertEqual((result.ammo_before, result.ammo_after), (-1, -1))
        self.assertEqual(unit.ammo[4], -1)

    def test_pp14_removes_energy_cost_only_when_native_marker_is_set(self):
        state, unit = self.make_state()
        pilot = state.pilots[unit.pilot_name]
        pilot.pp_levels = (0,) * 14 + (1,)
        pilot.pp_flags = (0,) * 14 + (1,)
        discounted = use_weapon_resources(state, unit.name, 4)
        self.assertEqual(OPTIMUS_TIANERX_WEAPONS[4].pp14_energy_discount_marker, 3)
        self.assertEqual(discounted.energy_cost, 0)
        self.assertEqual(unit.current_energy, 250)

        # Arch Thunder has WeaponInfo +0x08 == 0, so PP14 does not discount it.
        full_cost = use_weapon_resources(state, unit.name, 5)
        self.assertEqual(full_cost.energy_cost, 150)
        self.assertEqual(unit.current_energy, 100)

    def test_energy_adjustment_clamps_at_zero_and_max_energy(self):
        state, unit = self.make_state(energy=20)
        result = use_weapon_resources(state, unit.name, 5)
        self.assertEqual(result.energy_after, 0)

        unit.current_energy = 1000
        result = use_weapon_resources(state, unit.name, 1)
        self.assertEqual(result.energy_after, 301)  # base 300 + pilot level 1

    def test_missing_pilot_uses_nil_message_behavior(self):
        state, unit = self.make_state(pilot=False)
        result = use_weapon_resources(state, unit.name, 5)
        self.assertIsNone(result.will_power_change_after)
        self.assertEqual(result.will_power_change_delta, -15)
        self.assertEqual(unit.current_energy, 100)

    def test_invalid_weapon_index_fails_without_mutating_resources(self):
        state, unit = self.make_state()
        before_ammo, before_energy = unit.ammo, unit.current_energy
        with self.assertRaises(ValueError):
            use_weapon_resources(state, unit.name, 6)
        self.assertEqual(unit.ammo, before_ammo)
        self.assertEqual(unit.current_energy, before_energy)

    def test_unknown_weapon_table_fails_closed(self):
        state, unit = self.make_state()
        unit.weapon_info_set = None
        before_ammo, before_energy = unit.ammo, unit.current_energy
        with self.assertRaises(ValueError):
            use_weapon_resources(state, unit.name, 1)
        self.assertEqual(unit.ammo, before_ammo)
        self.assertEqual(unit.current_energy, before_energy)

    def test_incomplete_ammo_or_energy_state_fails_closed(self):
        state, unit = self.make_state()
        unit.ammo = None
        with self.assertRaises(ValueError):
            use_weapon_resources(state, unit.name, 0)
        unit.ammo = (-1,) * 6
        unit.current_energy = None
        with self.assertRaises(ValueError):
            use_weapon_resources(state, unit.name, 0)


if __name__ == "__main__":
    unittest.main()
