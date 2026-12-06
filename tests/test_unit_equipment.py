"""Regression tests for Item.isConsumable / isEquipment and Unit item paths."""
from __future__ import annotations

import unittest

from tools.item_info import is_consumable_item, is_equipment_item
from tools.runtime_state import RuntimeState
from tools.unit_equipment import (
    consume_item,
    equip_item,
    is_useful_item,
    restore_equipped_item,
    unit_status_with_item,
)
from tools.unit_movement_stats import (
    calculate_armor,
    calculate_barrier,
    calculate_max_energy,
    calculate_max_hp,
    calculate_mobility,
    calculate_movement_type,
    calculate_power,
)


class UnitEquipmentTests(unittest.TestCase):
    def make_unit(self, name: str = "Tianerx"):
        state = RuntimeState()
        unit = state.unit(name)
        unit.current_hp = 1000
        unit.current_energy = 80
        return state, unit

    def test_native_item_classification_includes_divine_blessing_as_equipment(self):
        for item_id in range(15):
            self.assertTrue(is_consumable_item(item_id))
            self.assertFalse(is_equipment_item(item_id))
        for item_id in range(15, 30):
            self.assertFalse(is_consumable_item(item_id))
            self.assertTrue(is_equipment_item(item_id))

    def test_consumable_equip_commits_capped_upgrade_and_adds_hp_energy(self):
        state, unit = self.make_unit()
        unit.upgrades.max_hp = 2490
        unit.equipped_item = "Celerity Drive"
        unit.equipped_item_id = 15

        preview = equip_item(state, unit.name, 1)  # Fire Ingot: +150 max HP
        self.assertEqual(preview.max_hp, 2500)
        self.assertEqual(unit.upgrades.max_hp, 2500)
        self.assertEqual(unit.current_hp, 1150)
        self.assertEqual(unit.current_energy, 80)
        self.assertEqual(unit.equipped_item, "Celerity Drive")
        self.assertEqual(unit.equipped_item_id, 15)

    def test_equipment_swap_changes_item_then_refills_hp_and_energy(self):
        state, unit = self.make_unit("Huben Draknir")
        unit.upgrades.max_hp = 200
        unit.upgrades.max_energy = 10
        unit.upgrades.armor = 0
        unit.upgrades.barrier = 0
        unit.upgrades.power = 0
        unit.upgrades.mobility = 0
        before = dict(unit.upgrades.__dict__)

        equip_item(state, unit.name, 18)  # Celestial Wing: Fly
        self.assertEqual(unit.equipped_item, "Celestial Wing")
        self.assertEqual(unit.equipped_item_id, 18)
        self.assertEqual(unit.upgrades.__dict__, before)
        self.assertEqual(unit.current_hp, calculate_max_hp(state, unit.name))
        self.assertEqual(unit.current_energy, calculate_max_energy(state, unit.name))
        self.assertEqual(calculate_movement_type(state, unit.name), 2)

    def test_divine_blessing_is_equipment_and_contributes_to_every_native_stat(self):
        state, unit = self.make_unit("Huben Draknir")
        equip_item(state, unit.name, 29)

        self.assertEqual(unit.equipped_item, "Divine Blessing")
        self.assertEqual(unit.equipped_item_id, 29)
        self.assertEqual(calculate_max_hp(state, unit.name), 3300)
        self.assertEqual(calculate_max_energy(state, unit.name), 190)
        self.assertEqual(calculate_armor(state, unit.name), 300)
        self.assertEqual(calculate_barrier(state, unit.name), 300)
        self.assertEqual(calculate_power(state, unit.name), 20)
        self.assertEqual(calculate_mobility(state, unit.name), 7)

    def test_unit_status_with_item_subtracts_old_gear_and_adds_candidate(self):
        state, unit = self.make_unit("Huben Draknir")
        unit.equipped_item = "Celerity Drive"
        unit.equipped_item_id = 15
        unit.upgrades.mobility = 3

        preview = unit_status_with_item(state, unit.name, 16)  # Lightning Drive
        self.assertEqual(preview.mobility, 4)
        self.assertEqual(unit.upgrades.mobility, 3)

    def test_usefulness_matches_consumable_and_equipment_upgrade_rules(self):
        state, unit = self.make_unit("Huben Draknir")
        unit.equipped_item = "Celerity Drive"
        unit.equipped_item_id = 15
        self.assertTrue(is_useful_item(state, unit.name, 1))
        self.assertTrue(is_useful_item(state, unit.name, 16))
        self.assertFalse(is_useful_item(state, unit.name, 15))

    def test_unequip_item_clears_gear_and_refills_hp_energy_without_changing_upgrades(self):
        from tools.unit_equipment import unequip_item

        from tools.pilot_info import resolve_pilot_info

        state, unit = self.make_unit()
        pilot = state.pilot("Luke")
        resolve_pilot_info(pilot)
        pilot.level = 8
        unit.pilot_name = pilot.name
        unit.equipped_item = "Fire Jewel"
        unit.equipped_item_id = 2
        unit.current_hp = 100
        unit.current_energy = 5
        unit.upgrades.armor = 15

        result = unequip_item(state, unit.name)

        self.assertIsNone(unit.equipped_item)
        self.assertIsNone(unit.equipped_item_id)
        self.assertEqual(unit.current_hp, calculate_max_hp(state, unit.name))
        self.assertEqual(unit.current_energy, calculate_max_energy(state, unit.name))
        self.assertEqual(unit.upgrades.armor, 15)
        self.assertEqual(result.armor, 15)
        event = state.scene_events[-1]
        self.assertEqual(event["type"], "unit_equipment_removed")
        self.assertEqual(event["from_item"], "Fire Jewel")

    def test_restore_item_sets_equipped_link_without_refilling(self):
        state, unit = self.make_unit("Huben Draknir")
        unit.current_hp = 33
        unit.current_energy = 12

        restore_equipped_item(state, unit.name, 18)
        self.assertEqual(unit.equipped_item, "Celestial Wing")
        self.assertEqual(unit.equipped_item_id, 18)
        self.assertEqual(unit.current_hp, 33)
        self.assertEqual(unit.current_energy, 12)

        restore_equipped_item(state, unit.name, None)
        self.assertIsNone(unit.equipped_item)
        self.assertIsNone(unit.equipped_item_id)

    def test_game_stage_consume_item_removes_one_consumable_count_only(self):
        state, _unit = self.make_unit()
        state.stage.item_bag[:] = ["Fire Ingot", "Fire Ingot", "Celerity Drive", "Divine Blessing"]

        self.assertTrue(consume_item(state, 1))
        self.assertEqual(
            state.stage.item_bag,
            ["Fire Ingot", "Celerity Drive", "Divine Blessing"],
        )
        self.assertFalse(consume_item(state, 15))
        self.assertFalse(consume_item(state, 29))
        self.assertEqual(
            state.stage.item_bag,
            ["Fire Ingot", "Celerity Drive", "Divine Blessing"],
        )


if __name__ == "__main__":
    unittest.main()
