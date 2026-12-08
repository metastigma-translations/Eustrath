import unittest

from tools.combat_resources import (
    use_weapon_resources, unit_area_weapon_selection, unit_is_area_weapon,
    unit_is_weapon_available,
)
from tools.runtime_state import PilotState, RuntimeState, UnitState
from tools.unit_movement_stats import resolve_unit_info
from tools.combat_calculation import area_weapon_range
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



    def test_weapon_availability_uses_pp14_zero_energy_discount(self):
        state, unit = self.make_state(energy=0)
        pilot = state.pilots[unit.pilot_name]
        weapon = OPTIMUS_TIANERX_WEAPONS[4]
        self.assertNotEqual(weapon.pp14_energy_discount_marker, 0)
        pilot.will_power = 220
        distance = weapon.values[1]

        # Without PP14, zero EN is below the weapon's normal cost.
        self.assertFalse(unit_is_weapon_available(
            state, unit.name, 4,
            distance=distance, moved=False, is_counter=False,
        ))

        # The temporary or permanent PP14 flag makes Unit.energyConsumption:
        # return zero for this ordinary weapon, so availability succeeds.
        levels = [0] * 15
        flags = [0] * 15
        levels[14] = 1
        flags[14] = 1
        pilot.pp_levels = tuple(levels)
        pilot.pp_flags = tuple(flags)
        self.assertTrue(unit_is_weapon_available(
            state, unit.name, 4,
            distance=distance, moved=False, is_counter=False,
        ))

    def test_area_weapon_available_uses_will_energy_ammo_and_range(self):
        state, unit = self.make_state(ammo=(-1, -1, -1, -1, -1, 2))
        pilot = state.pilots[unit.pilot_name]
        pilot.will_power = 220
        distance = 0

        self.assertTrue(unit_is_weapon_available(
            state, unit.name, 5,
            distance=distance, moved=False, is_counter=False,
        ))

    def test_area_weapon_is_not_available_as_a_counter(self):
        state, unit = self.make_state(ammo=(-1, -1, -1, -1, -1, 2))
        state.pilots[unit.pilot_name].will_power = 220

        self.assertFalse(unit_is_weapon_available(
            state, unit.name, 5,
            distance=0, moved=False, is_counter=True,
        ))

    def test_area_weapon_availability_checks_current_ammo_word(self):
        state, unit = self.make_state(ammo=(-1, -1, -1, -1, -1, 0))
        state.pilots[unit.pilot_name].will_power = 220

        self.assertFalse(unit_is_weapon_available(
            state, unit.name, 5,
            distance=0, moved=False, is_counter=False,
        ))

    def test_area_weapon_availability_checks_current_energy(self):
        state, unit = self.make_state(ammo=(-1, -1, -1, -1, -1, 2))
        state.pilots[unit.pilot_name].will_power = 220
        unit.current_energy = OPTIMUS_TIANERX_WEAPONS[5].energy_consumption - 1

        self.assertFalse(unit_is_weapon_available(
            state, unit.name, 5,
            distance=0, moved=False, is_counter=False,
        ))

    def test_area_weapon_availability_checks_pilot_will_requirement(self):
        state, unit = self.make_state(ammo=(-1, -1, -1, -1, -1, 2))
        requirement = OPTIMUS_TIANERX_WEAPONS[5].values[5]
        state.pilots[unit.pilot_name].will_power = requirement - 1

        self.assertFalse(unit_is_weapon_available(
            state, unit.name, 5,
            distance=0, moved=False, is_counter=False,
        ))

    def test_area_weapon_availability_uses_native_area_weapon_range(self):
        state, unit = self.make_state(ammo=(-1, -1, -1, -1, -1, 2))
        state.pilots[unit.pilot_name].will_power = 220
        maximum = area_weapon_range(state, unit.name)

        self.assertFalse(unit_is_weapon_available(
            state, unit.name, 5,
            distance=maximum + 1, moved=False, is_counter=False,
        ))



class GenericNativeWeaponTableTests(unittest.TestCase):
    def make_unit_state(self, unit_info_name):
        state = RuntimeState()
        unit = UnitState(name="Generic")
        unit.unit_info_name = unit_info_name
        resolve_unit_info(unit)
        unit.current_energy = 100
        state.units[unit.name] = unit
        return state, unit

    def test_resolver_loads_yughelle_table_and_used_weapon_decrements_limited_ammo(self):
        state, unit = self.make_unit_state("Yughelle")
        self.assertEqual(unit.weapon_info_set, "native_unit_id_4")
        self.assertEqual(unit.num_weapons, 4)
        self.assertEqual(unit.ammo, (15, 12, -1, -1))

        report = use_weapon_resources(state, unit.name, 0)

        self.assertEqual(report.weapon_name, "Grenade")
        self.assertEqual((report.ammo_before, report.ammo_after), (15, 14))
        self.assertEqual(unit.ammo, (14, 12, -1, -1))
        self.assertEqual(unit.current_energy, 100)

    def test_area_weapon_getters_resolve_non_optimus_tables(self):
        state, unit = self.make_unit_state("Super Huben Draknir")
        self.assertEqual(unit.weapon_info_set, "native_unit_id_3")
        self.assertEqual(unit.num_weapons, 6)
        selection = unit_area_weapon_selection(state, unit.name)
        self.assertEqual(
            (selection.weapon_index, selection.area_weapon_id, selection.weapon_name),
            (5, 1, "Breath of Fire"),
        )
        classification = unit_is_area_weapon(state, unit.name, 5)
        self.assertTrue(classification.is_area_weapon)
        self.assertEqual(classification.native_area_marker, 0)

    def test_area_weapon_id_seven_is_loaded_but_shape_factory_still_returns_nil(self):
        state, unit = self.make_unit_state("Hekanticlus")
        selection = unit_area_weapon_selection(state, unit.name)
        self.assertEqual(selection.area_weapon_id, 7)
        self.assertEqual(selection.weapon_name, "Hecatomb")


class AreaWeaponClassificationTests(unittest.TestCase):
    def make_state(self):
        state = RuntimeState()
        unit = UnitState(name="Tianerx")
        unit.unit_info_name = "Tianerx Optimus"
        resolve_unit_info(unit)
        unit.weapon_info_set = "tianerx_optimus"
        unit.num_weapons = len(OPTIMUS_TIANERX_WEAPONS)
        unit.ammo = (-1,) * 6
        state.units[unit.name] = unit
        return state, unit

    def test_native_area_weapon_getters_select_last_record_and_return_area_id(self):
        state, unit = self.make_state()

        selection = unit_area_weapon_selection(state, unit.name)

        self.assertEqual(selection.unit_name, unit.name)
        self.assertEqual(selection.weapon_index, 5)
        self.assertEqual(selection.area_weapon_id, 0)
        self.assertEqual(selection.weapon_name, "Arch Thunder")
        self.assertEqual(selection.native_area_marker, 0)

    def test_native_area_weapon_getters_return_negative_sentinel_for_ordinary_last_weapon(self):
        state, unit = self.make_state()
        unit.num_weapons = 5

        selection = unit_area_weapon_selection(state, unit.name)

        self.assertEqual(selection.weapon_index, -1)
        self.assertEqual(selection.area_weapon_id, -1)
        self.assertIsNone(selection.weapon_name)
        self.assertEqual(selection.native_area_marker, 3)

    def test_native_area_predicate_identifies_only_arch_thunder(self):
        state, unit = self.make_state()

        classified = [
            unit_is_area_weapon(state, unit.name, index)
            for index in range(unit.num_weapons)
        ]

        self.assertEqual(
            [item.weapon_name for item in classified if item.is_area_weapon],
            ["Arch Thunder"],
        )
        self.assertEqual([item.is_area_weapon for item in classified],
                         [False, False, False, False, False, True])
        self.assertEqual([item.native_area_marker for item in classified],
                         [1, 1, 1, 1, 3, 0])

    def test_area_classification_fails_closed_for_unknown_table(self):
        state, unit = self.make_state()
        unit.weapon_info_set = None
        with self.assertRaisesRegex(ValueError, "no reconstructed weapon table"):
            unit_is_area_weapon(state, unit.name, 5)

    def test_area_classification_rejects_bad_weapon_index(self):
        state, unit = self.make_state()
        for index in (-1, 6, True):
            with self.subTest(index=index):
                with self.assertRaises(ValueError):
                    unit_is_area_weapon(state, unit.name, index)



if __name__ == "__main__":
    unittest.main()
