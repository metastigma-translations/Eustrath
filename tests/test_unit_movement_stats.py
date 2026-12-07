from __future__ import annotations

import unittest

from tools.item_info import ITEM_INFOS, SPECIAL_ITEM_ABILITY_INCREMENTS, item_increment_for_ability
from tools.runtime_state import RuntimeState
from tools.pilot_info import resolve_pilot_info
from tools.unit_info import UNIT_INFOS, find_unit_info, find_unit_info_for_instance_name
from tools.weapon_info import OPTIMUS_TIANERX_WEAPONS
from tools.unit_movement_stats import (
    active_pp_level,
    calculate_armor,
    calculate_barrier,
    calculate_max_energy,
    calculate_max_hp,
    calculate_mobility,
    calculate_movement_type,
    calculate_power,
    is_mechanical_unit,
    calculate_unit_movement_stats,
    resolve_unit_info,
)


class UnitMovementStatsTests(unittest.TestCase):
    def test_extracts_all_43_native_unit_info_records(self):
        self.assertEqual(len(UNIT_INFOS), 43)
        huben = find_unit_info("Huben Draknir")
        self.assertIsNotNone(huben)
        self.assertEqual(huben.model_name, "Huben Draknir")
        self.assertEqual(huben.elemental_type_string, "Dragon")
        self.assertEqual(huben.elemental_type, 3)
        self.assertEqual(huben.unit_id, 2)
        self.assertEqual(huben.auxiliary_0, 265)
        self.assertEqual(
            (
                huben.max_hp, huben.max_energy, huben.armor, huben.barrier,
                huben.power, huben.mobility, huben.movement_type,
            ),
            (2300, 140, 50, 150, 10, 6, 0),
        )
        scout = find_unit_info("Scout")
        self.assertIsNotNone(scout)
        self.assertEqual((scout.mobility, scout.movement_type), (6, 2))
        self.assertIsNone(find_unit_info("Scout-1"))

    def test_special_tianerx_optimus_unitinfo_and_weapon_table_are_extracted(self):
        info = find_unit_info("Tianerx Optimus")
        self.assertIsNotNone(info)
        self.assertEqual(info.index, 43)
        self.assertEqual(info.unit_id, 1)
        self.assertEqual(
            (
                info.max_hp, info.max_energy, info.armor, info.barrier,
                info.power, info.mobility, info.movement_type,
            ),
            (7000, 300, 150, 700, 40, 9, 2),
        )
        self.assertEqual(
            find_unit_info_for_instance_name("Tianerx Optimus-1").model_name,
            "Tianerx Optimus",
        )
        self.assertEqual(
            tuple(weapon.name for weapon in OPTIMUS_TIANERX_WEAPONS),
            (
                "Thunder Pulse", "Rapier", "Lightning Blade", "Lightning Vortex",
                "Thunderbolt", "Arch Thunder",
            ),
        )
        self.assertEqual(
            tuple(weapon.ammo_capacity for weapon in OPTIMUS_TIANERX_WEAPONS),
            (-1, -1, -1, -1, -1, -1),
        )

    def test_native_model_name_lookup_accepts_hyphen_instance_suffix(self):
        self.assertEqual(find_unit_info_for_instance_name("Scout-1").model_name, "Scout")
        self.assertEqual(
            find_unit_info_for_instance_name("Scout Altered-3").model_name,
            "Scout Altered",
        )
        self.assertEqual(
            find_unit_info_for_instance_name("Huben Draknir").model_name,
            "Huben Draknir",
        )
        self.assertIsNone(find_unit_info_for_instance_name("Unknown-1"))
        self.assertIsNone(find_unit_info_for_instance_name("Scout1"))

    def test_resolve_unit_info_preserves_instance_name_and_resolves_model(self):
        state = RuntimeState()
        unit = state.unit("Scout-1")
        info = resolve_unit_info(unit)
        self.assertEqual(info.model_name, "Scout")
        self.assertEqual(unit.name, "Scout-1")
        self.assertEqual(unit.model_name, "Scout")
        self.assertEqual(unit.unit_info_name, "Scout")
        self.assertEqual(unit.unit_info_index, 42)
        self.assertEqual(unit.base_stats.mobility, 6)
        self.assertEqual(unit.base_movement_type, 2)

    def test_resolve_unit_info_defaults_native_zero_initialized_ai_policy_fields(self):
        state = RuntimeState()
        unit = state.unit("PyroKnight")

        resolve_unit_info(unit)

        self.assertEqual(unit.attack_type, 0)
        self.assertEqual(unit.attack_preference, 0)
        self.assertEqual(unit.move_pattern, 0)
        self.assertEqual(unit.repair_module, 0)
        self.assertEqual(unit.min_hp, 0)

        # Scenario #attr overrides survive later native UnitInfo resolution.
        unit.min_hp = 25
        unit.attack_type = 3
        unit.attack_preference = 2
        unit.move_pattern = 4
        unit.repair_module = 7
        resolve_unit_info(unit)
        self.assertEqual(unit.min_hp, 25)
        self.assertEqual(unit.attack_type, 3)
        self.assertEqual(unit.attack_preference, 2)
        self.assertEqual(unit.move_pattern, 4)
        self.assertEqual(unit.repair_module, 7)

    def test_resolve_unit_info_seeds_base_stats_and_zero_upgrade(self):
        state = RuntimeState()
        unit = state.unit("Tianerx")
        info = resolve_unit_info(unit)
        self.assertEqual(info.index, 0)
        self.assertEqual(unit.unit_info_index, 0)
        self.assertEqual(unit.base_stats.max_hp, 2100)
        self.assertEqual(unit.base_stats.max_energy, 150)
        self.assertEqual(unit.base_stats.mobility, 7)
        self.assertEqual(unit.base_movement_type, 1)
        self.assertEqual(
            (
                unit.upgrades.max_hp, unit.upgrades.max_energy, unit.upgrades.armor,
                unit.upgrades.barrier, unit.upgrades.power, unit.upgrades.mobility,
            ),
            (0, 0, 0, 0, 0, 0),
        )

        self.assertEqual(unit.weapon_info_set, "native_unit_id_0")
        self.assertEqual(unit.num_weapons, 4)
        self.assertEqual(unit.ammo, (-1, -1, -1, -1))

    def test_unit_info_resolution_preserves_explicit_upgrade_slots(self):
        state = RuntimeState()
        unit = state.unit("Tianerx")
        unit.upgrades.armor = 17
        info = resolve_unit_info(unit)
        self.assertEqual(info.model_name, "Tianerx")
        self.assertEqual(
            (
                unit.upgrades.max_hp, unit.upgrades.max_energy, unit.upgrades.armor,
                unit.upgrades.barrier, unit.upgrades.power, unit.upgrades.mobility,
            ),
            (0, 0, 17, 0, 0, 0),
        )

    def test_native_pilot_level_scales_non_mechanical_unit_stats(self):
        state = RuntimeState()
        unit = state.unit("Huben Draknir")  # UnitInfo ID 2: non-mechanical
        pilot = state.pilot("Luke")
        resolve_pilot_info(pilot)
        pilot.level = 8
        unit.pilot_name = pilot.name

        self.assertFalse(is_mechanical_unit(state, unit.name))
        self.assertEqual(calculate_max_hp(state, unit.name), 2380)
        self.assertEqual(calculate_max_energy(state, unit.name), 148)
        self.assertEqual(calculate_armor(state, unit.name), 50)
        self.assertEqual(calculate_barrier(state, unit.name), 190)
        self.assertEqual(calculate_power(state, unit.name), 12)

    def test_native_pilot_level_scales_mechanical_unit_stats_differently(self):
        state = RuntimeState()
        unit = state.unit("Scout-1")  # UnitInfo ID 42: mechanical
        pilot = state.pilot("Luke")
        resolve_pilot_info(pilot)
        pilot.level = 8
        unit.pilot_name = pilot.name

        self.assertTrue(is_mechanical_unit(state, unit.name))
        self.assertEqual(calculate_max_hp(state, unit.name), 1640)
        self.assertEqual(calculate_max_energy(state, unit.name), 108)
        self.assertEqual(calculate_armor(state, unit.name), 230)
        self.assertEqual(calculate_barrier(state, unit.name), 0)
        self.assertEqual(calculate_power(state, unit.name), 5)

    def test_equipment_increments_apply_to_native_stat_getters(self):
        state = RuntimeState()
        unit = state.unit("Huben Draknir")
        pilot = state.pilot("Luke")
        resolve_pilot_info(pilot)
        pilot.level = 0
        unit.pilot_name = pilot.name

        unit.equipped_item = "Fire Jewel"
        self.assertEqual(calculate_max_hp(state, unit.name), 2800)
        unit.equipped_item = "Water Jewel"
        self.assertEqual(calculate_max_energy(state, unit.name), 160)
        unit.equipped_item = "Earth Jewel"
        self.assertEqual(calculate_armor(state, unit.name), 100)
        unit.equipped_item = "Air Jewel"
        self.assertEqual(calculate_barrier(state, unit.name), 250)
        unit.equipped_item = "Divine Jewel"
        self.assertEqual(calculate_power(state, unit.name), 20)

    def test_stored_item_reference_does_not_count_as_equipped_gear(self):
        state = RuntimeState()
        unit = state.unit("Huben Draknir")
        unit.stored_item = "Fire Jewel"
        unit.stored_item_id = 2
        self.assertEqual(calculate_max_hp(state, unit.name), 2300)
        self.assertIsNone(unit.equipped_item)

    def test_divine_blessing_special_item_is_resolved_as_equipped_gear(self):
        state = RuntimeState()
        unit = state.unit("Huben Draknir")
        unit.equipped_item = "Divine Blessing"

        self.assertEqual(calculate_max_hp(state, unit.name), 3300)
        self.assertEqual(calculate_max_energy(state, unit.name), 190)
        self.assertEqual(calculate_armor(state, unit.name), 300)
        self.assertEqual(calculate_barrier(state, unit.name), 300)
        self.assertEqual(calculate_power(state, unit.name), 20)
        self.assertEqual(calculate_mobility(state, unit.name), 7)

    def test_mobility_combines_base_upgrade_and_active_pilot_pp_index_10(self):
        state = RuntimeState()
        unit = state.unit("Tianerx")
        pilot = state.pilot("Luke")
        unit.pilot_name = pilot.name
        pilot.unit_name = unit.name
        unit.upgrades.mobility = 2
        levels = [0] * 15
        flags = [0] * 15
        levels[10] = 3
        flags[10] = 1
        pilot.pp_levels = tuple(levels)
        pilot.pp_flags = tuple(flags)
        pilot.all_pp_used = False

        self.assertEqual(active_pp_level(state, "Luke", 10), 3)
        self.assertEqual(calculate_mobility(state, "Tianerx"), 12)

    def test_all_pp_used_clears_effective_pp_bonus(self):
        state = RuntimeState()
        unit = state.unit("Tianerx")
        pilot = state.pilot("Luke")
        unit.pilot_name = pilot.name
        pilot.all_pp_used = True
        self.assertEqual(calculate_mobility(state, "Tianerx"), 7)

    def test_native_item_table_decodes_mobility_and_movement_type_equipment(self):
        self.assertEqual(len(ITEM_INFOS), 29)
        self.assertEqual(item_increment_for_ability(15, 3), 1)
        self.assertEqual(item_increment_for_ability(16, 3), 2)
        self.assertEqual(item_increment_for_ability(17, 4), 1)
        self.assertEqual(item_increment_for_ability(18, 4), 2)
        self.assertEqual(item_increment_for_ability(15, 4), 0)
        self.assertEqual(item_increment_for_ability(18, 3), 0)
        self.assertEqual(len(SPECIAL_ITEM_ABILITY_INCREMENTS), 32)
        self.assertEqual(item_increment_for_ability(29, 3), 1)
        self.assertEqual(item_increment_for_ability(29, 4), 0)
        self.assertEqual(item_increment_for_ability(29, 10), 14)

    def test_equipment_ability_3_adds_native_mobility_increment(self):
        state = RuntimeState()
        unit = state.unit("Tianerx")
        unit.equipped_item = "Celerity Drive"
        self.assertEqual(calculate_mobility(state, "Tianerx"), 8)
        unit.equipped_item = "Lightning Drive"
        self.assertEqual(calculate_mobility(state, "Tianerx"), 9)

    def test_equipment_ability_3_and_pilot_pp_10_stack_with_upgrades(self):
        state = RuntimeState()
        unit = state.unit("Tianerx")
        pilot = state.pilot("Luke")
        unit.pilot_name = pilot.name
        unit.upgrades.mobility = 2
        unit.equipped_item = "Lightning Drive"
        levels = [0] * 15
        flags = [0] * 15
        levels[10] = 3
        flags[10] = 1
        pilot.pp_levels = tuple(levels)
        pilot.pp_flags = tuple(flags)
        pilot.all_pp_used = False
        self.assertEqual(calculate_mobility(state, "Tianerx"), 14)

    def test_unknown_equipment_fails_closed_without_a_verified_override(self):
        state = RuntimeState()
        unit = state.unit("Tianerx")
        unit.equipped_item = "Unknown Equipment"
        with self.assertRaisesRegex(ValueError, "does not match the decoded native item table"):
            calculate_mobility(state, "Tianerx")
        unit.equipped_item_mobility_increment = 4
        self.assertEqual(calculate_mobility(state, "Tianerx"), 11)

    def test_mobility_delegates_to_boss_and_detects_cycles(self):
        state = RuntimeState()
        boss = state.unit("Super Tianerx")
        subordinate = state.unit("Tianerx")
        subordinate.boss_unit_name = boss.name
        self.assertEqual(calculate_mobility(state, subordinate.name), 8)

        boss.boss_unit_name = subordinate.name
        with self.assertRaisesRegex(ValueError, "bossUnit mobility cycle"):
            calculate_mobility(state, subordinate.name)

    def test_movement_type_uses_equipment_ability_4_not_pilot_pp(self):
        state = RuntimeState()
        unit = state.unit("Huben Draknir")  # base Walk = 0
        pilot = state.pilot("Luke")
        unit.pilot_name = pilot.name
        pilot.all_pp_used = False
        levels = [0] * 15
        flags = [0] * 15
        levels[4] = 2
        flags[4] = 1
        pilot.pp_levels = tuple(levels)
        pilot.pp_flags = tuple(flags)
        # PP ability 4 is not consulted by Unit.movementType.
        self.assertEqual(calculate_movement_type(state, unit.name), 0)

        unit.equipped_item = "Celestial Feather"
        self.assertEqual(calculate_movement_type(state, unit.name), 1)
        unit.equipped_item = "Celestial Wing"
        self.assertEqual(calculate_movement_type(state, unit.name), 2)

    def test_movement_type_as_boss_overrides_unit_info_and_pilot(self):
        state = RuntimeState()
        unit = state.unit("Tianerx")
        unit.movement_type_as_boss = 0
        self.assertEqual(calculate_movement_type(state, unit.name), 0)

        unit.movement_type_as_boss = -1
        self.assertEqual(calculate_movement_type(state, unit.name), 1)

    def test_new_native_pilot_starts_with_zeroed_inline_pp_arrays(self):
        state = RuntimeState()
        pilot = state.pilot("Luke")
        self.assertEqual(len(pilot.pp_levels), 15)
        self.assertEqual(len(pilot.pp_flags), 15)
        self.assertEqual(pilot.pp_levels, (0,) * 15)
        self.assertEqual(pilot.pp_flags, (0,) * 15)
        self.assertEqual(active_pp_level(state, "Luke", 10), 0)

    def test_pp_arrays_are_validated_and_missing_active_data_fails_closed(self):
        state = RuntimeState()
        pilot = state.pilot("Luke")
        pilot.pp_levels = None
        pilot.pp_flags = None
        pilot.all_pp_used = False
        with self.assertRaisesRegex(ValueError, "no decoded PP"):
            active_pp_level(state, "Luke", 4)

        pilot.pp_levels = (0,) * 14
        pilot.pp_flags = (0,) * 15
        with self.assertRaisesRegex(ValueError, "15 values"):
            active_pp_level(state, "Luke", 4)

        with self.assertRaisesRegex(ValueError, "0..14"):
            active_pp_level(state, "Luke", 15)

    def test_unknown_unit_definition_is_not_guessed(self):
        state = RuntimeState()
        state.unit("Unknown-1")
        with self.assertRaisesRegex(ValueError, "no exact native UnitInfo"):
            calculate_mobility(state, "Unknown-1")

    def test_combined_getter_returns_native_order(self):
        state = RuntimeState()
        unit = state.unit("HydroKnight")
        self.assertEqual(calculate_unit_movement_stats(state, unit.name), (7, 0))


    def test_extracts_all_43_native_unit_upgrade_limit_rows(self):
        from tools.unit_upgrade_limits import UNIT_UPGRADE_LIMITS, OPTIMUS_UNIT_UPGRADE_LIMIT

        self.assertEqual(len(UNIT_UPGRADE_LIMITS), 43)
        self.assertEqual(UNIT_UPGRADE_LIMITS[0], (2500, 50, 100, 250, 25, 5))
        self.assertEqual(UNIT_UPGRADE_LIMITS[2], (1000, 30, 50, 100, 10, 5))
        self.assertEqual(UNIT_UPGRADE_LIMITS[16], (4000, 200, 0, 400, 40, 5))
        self.assertEqual(UNIT_UPGRADE_LIMITS[41], (2000, 200, 400, 200, 20, 5))
        self.assertEqual(UNIT_UPGRADE_LIMITS[42], (2000, 200, 400, 200, 20, 5))
        self.assertEqual(OPTIMUS_UNIT_UPGRADE_LIMIT, (3000, 100, 100, 300, 30, 5))

    def test_unit_upgrade_limit_uses_native_unit_id_and_optimus_powerup(self):
        from tools.unit_upgrade_limits import unit_upgrade_limit, OPTIMUS_UNIT_UPGRADE_LIMIT

        state = RuntimeState()
        state.unit("Tianerx")
        self.assertEqual(unit_upgrade_limit(state, "Tianerx"), (2500, 50, 100, 250, 25, 5))
        optimus = state.unit("Tianerx")
        optimus.unit_info_name = "Tianerx Optimus"
        optimus.power_up = 3
        self.assertEqual(unit_upgrade_limit(state, "Tianerx"), OPTIMUS_UNIT_UPGRADE_LIMIT)

    def test_upgrade_status_with_consumable_clamps_each_upgrade_to_native_limit(self):
        from tools.unit_upgrade_limits import upgrade_status_with_consumable

        state = RuntimeState()
        unit = state.unit("Tianerx")
        unit.upgrades.max_hp = 2490
        unit.upgrades.max_energy = 49
        unit.upgrades.armor = 99
        unit.upgrades.barrier = 249
        unit.upgrades.power = 24
        unit.upgrades.mobility = 4

        preview = upgrade_status_with_consumable(state, unit.name, 29)
        self.assertEqual(
            (preview.max_hp, preview.max_energy, preview.armor,
             preview.barrier, preview.power, preview.mobility),
            (2500, 50, 100, 250, 25, 5),
        )
        self.assertEqual(unit.upgrades.max_hp, 2490)
        self.assertEqual(unit.upgrades.mobility, 4)

    def test_upgrade_status_with_consumable_uses_optimus_limit_for_powerup_three(self):
        from tools.unit_upgrade_limits import upgrade_status_with_consumable

        state = RuntimeState()
        unit = state.unit("Tianerx")
        unit.unit_info_name = "Tianerx Optimus"
        unit.power_up = 3
        preview = upgrade_status_with_consumable(state, unit.name, 29)
        self.assertEqual(
            (preview.max_hp, preview.max_energy, preview.armor,
             preview.barrier, preview.power, preview.mobility),
            (1000, 50, 100, 150, 10, 1),
        )

    def test_upgrade_status_with_consumable_rejects_unknown_units_and_items(self):
        from tools.unit_upgrade_limits import upgrade_status_with_consumable

        state = RuntimeState()
        state.unit("ScenarioAlias")
        with self.assertRaisesRegex(ValueError, "no native UnitInfo"):
            upgrade_status_with_consumable(state, "ScenarioAlias", 0)
        state.unit("Scout-1")
        with self.assertRaisesRegex(ValueError, "item_id"):
            upgrade_status_with_consumable(state, "Scout-1", -1)



if __name__ == "__main__":
    unittest.main()
