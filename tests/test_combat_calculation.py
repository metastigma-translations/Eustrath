import unittest

from tools.combat_calculation import (
    effective_pp_against_pilot,
    elemental_adjust_for_weapon,
    weapon_info_against_unit,
    area_weapon_range,
    AREA_WEAPON_DISTANCE_SCALING,
    UNIT_ATTACK_ACCURACY_THRESHOLDS,
    unit_attack_accuracy_thresholds,
    unit_attack_accuracy_expectation_multiplier,
    attack_expectation_with_weapon,
    calculate_attack_with_weapon,
    arch_thunder_ranges,
    arch_thunder_manhattan_distance,
    select_arch_thunder_targets,
    arch_thunder_damage_power_for_distance,
)
from tools.runtime_state import PilotAbility, PilotState, Position, RuntimeState, UnitState
from tools.unit_info import UNIT_INFOS, find_unit_info_for_instance_name
from tools.weapon_info import OPTIMUS_TIANERX_WEAPONS, native_weapon_table_for_unit
from tools.unit_movement_stats import resolve_unit_info, calculate_max_hp
from tools.validate_maps import FieldTypeGrid


class ElementalAdjustmentTests(unittest.TestCase):
    def make_state(self, defender_model="Inishiard"):
        state = RuntimeState()
        attacker = UnitState(name="Tianerx Optimus")
        attacker.unit_info_name = "Tianerx Optimus"
        attacker.weapon_info_set = "tianerx_optimus"
        attacker.num_weapons = len(OPTIMUS_TIANERX_WEAPONS)
        resolve_unit_info(attacker)
        state.units[attacker.name] = attacker

        defender = UnitState(name="Defender")
        defender.unit_info_name = defender_model
        resolve_unit_info(defender)
        state.units[defender.name] = defender
        return state, attacker, defender

    def test_selects_all_five_elemental_slots_from_each_optimus_weapon(self):
        for info in UNIT_INFOS:
            if info.elemental_type > 4:
                continue
            state, attacker, defender = self.make_state(info.model_name)
            for weapon_index, weapon in enumerate(OPTIMUS_TIANERX_WEAPONS):
                with self.subTest(
                    element=info.elemental_type,
                    model=info.model_name,
                    weapon=weapon.name,
                ):
                    result = elemental_adjust_for_weapon(
                        state, attacker.name, defender.name, weapon_index
                    )
                    self.assertEqual(result.defender_elemental_type, info.elemental_type)
                    self.assertEqual(
                        result.adjustment, weapon.values[9 + info.elemental_type]
                    )

    def test_uses_the_defender_elemental_type_from_its_unit_info(self):
        state, attacker, defender = self.make_state("Yughelle")
        result = elemental_adjust_for_weapon(state, attacker.name, defender.name, 4)
        self.assertEqual(result.defender_elemental_type, 2)
        self.assertEqual(
            result.adjustment, OPTIMUS_TIANERX_WEAPONS[4].values[11]
        )

    def test_rejects_unknown_attacker_or_defender(self):
        state, attacker, defender = self.make_state()
        with self.assertRaises(ValueError):
            elemental_adjust_for_weapon(state, "Missing", defender.name, 0)
        with self.assertRaises(ValueError):
            elemental_adjust_for_weapon(state, attacker.name, "Missing", 0)

    def test_rejects_unknown_defender_unit_info(self):
        state, attacker, defender = self.make_state()
        defender.unit_info_name = "Unknown model"
        with self.assertRaises(ValueError):
            elemental_adjust_for_weapon(state, attacker.name, defender.name, 0)

    def test_rejects_other_weapon_tables_and_invalid_weapon_indices(self):
        state, attacker, defender = self.make_state()
        attacker.weapon_info_set = None
        with self.assertRaises(ValueError):
            elemental_adjust_for_weapon(state, attacker.name, defender.name, 0)
        attacker.weapon_info_set = "tianerx_optimus"
        for index in (-1, 6, True, 1.5):
            with self.subTest(index=index):
                with self.assertRaises(ValueError):
                    elemental_adjust_for_weapon(
                        state, attacker.name, defender.name, index
                    )

    def test_weapon_lookup_honors_a_reduced_native_num_weapons_prefix(self):
        state, attacker, defender = self.make_state()
        attacker.num_weapons = 5
        # Native lookup can address the five visible records, but not the
        # hidden final area slot after numWeapons has been reduced.
        self.assertEqual(
            elemental_adjust_for_weapon(state, attacker.name, defender.name, 0).weapon_index,
            0,
        )
        with self.assertRaises(ValueError):
            elemental_adjust_for_weapon(state, attacker.name, defender.name, 5)

    def test_uses_static_weapon_table_for_non_optimus_attacker(self):
        state = RuntimeState()
        attacker = UnitState(name="Super Huben Draknir", unit_info_name="Super Huben Draknir")
        resolve_unit_info(attacker)
        state.units[attacker.name] = attacker
        defender = UnitState(name="Inishiard", unit_info_name="Inishiard")
        resolve_unit_info(defender)
        state.units[defender.name] = defender

        result = elemental_adjust_for_weapon(state, attacker.name, defender.name, 0)

        self.assertEqual(result.defender_elemental_type, 0)
        self.assertEqual(
            result.adjustment,
            native_weapon_table_for_unit(attacker)[0].values[9],
        )



class EffectivePilotPPTests(unittest.TestCase):
    def make_state(self):
        state = RuntimeState()
        state.pilots["Pilot A"] = PilotState(
            name="Pilot A",
            pp_levels=(0, 0, 4, 0, 2, 3) + (0,) * 9,
            pp_flags=(1,) * 15,
        )
        state.pilots["Pilot B"] = PilotState(
            name="Pilot B",
            pp_levels=(0, 0, 0, 0, 5, 0) + (0,) * 9,
            pp_flags=(1,) * 15,
        )
        return state

    def test_opposing_pp4_excess_is_subtracted_from_self_index_plus_pp5(self):
        state = self.make_state()
        # max(0, 5 - 2) = 3; max(0, 4 + 3 - 3) = 4.
        self.assertEqual(effective_pp_against_pilot(state, "Pilot A", "Pilot B", 2), 4)

    def test_own_pp4_excess_does_not_create_a_bonus(self):
        state = self.make_state()
        state.pilots["Pilot A"].pp_levels = (0, 0, 4, 0, 8, 3) + (0,) * 9
        state.pilots["Pilot B"].pp_levels = (0, 0, 0, 0, 2, 0) + (0,) * 9
        # The penalty floors at zero; it is not reversed into a positive bonus.
        self.assertEqual(effective_pp_against_pilot(state, "Pilot A", "Pilot B", 2), 7)

    def test_negative_effective_pp_is_clamped_to_zero(self):
        state = self.make_state()
        state.pilots["Pilot B"].pp_levels = (0, 0, 0, 0, 20, 0) + (0,) * 9
        self.assertEqual(effective_pp_against_pilot(state, "Pilot A", "Pilot B", 2), 0)

    def test_nil_opponent_and_nil_receiver_follow_objective_c_nil_messages(self):
        state = self.make_state()
        self.assertEqual(effective_pp_against_pilot(state, "Pilot A", None, 2), 7)
        self.assertEqual(effective_pp_against_pilot(state, None, "Pilot B", 2), 0)

    def test_unresolved_named_pilot_and_bad_index_fail_closed(self):
        state = self.make_state()
        with self.assertRaises(ValueError):
            effective_pp_against_pilot(state, "Missing", "Pilot B", 2)
        with self.assertRaises(ValueError):
            effective_pp_against_pilot(state, "Pilot A", "Missing", 2)
        for index in (-1, 15, True, 2.5):
            with self.subTest(index=index):
                with self.assertRaises(ValueError):
                    effective_pp_against_pilot(state, "Pilot A", "Pilot B", index)



class DynamicWeaponInfoTests(unittest.TestCase):
    def test_native_class_global_arch_thunder_aim_point_starts_zero_initialized(self):
        self.assertEqual(RuntimeState().arch_thunder_aim_point, Position(0, 0))

    def make_state(self):
        state = RuntimeState()
        attacker = UnitState(name="Tianerx Optimus")
        attacker.unit_info_name = "Tianerx Optimus"
        attacker.weapon_info_set = "tianerx_optimus"
        attacker.num_weapons = len(OPTIMUS_TIANERX_WEAPONS)
        attacker.attack_adjust = 33
        attacker.ammo = (9, 8, 7, 6, 5, -1, 0)
        attacker.pilot_name = "Pilot A"
        resolve_unit_info(attacker)
        state.units[attacker.name] = attacker
        state.pilots[attacker.pilot_name] = PilotState(
            name=attacker.pilot_name,
            ability=PilotAbility(),
            level=11,
            pp_levels=tuple(2 if i == 9 else 1 if i in (12, 14) else 0 for i in range(15)),
            pp_flags=(1,) * 15,
        )
        return state, attacker

    def test_native_dynamic_fields_for_all_five_ordinary_optimus_weapons(self):
        state, attacker = self.make_state()
        for index, base in enumerate(OPTIMUS_TIANERX_WEAPONS[:5]):
            with self.subTest(weapon=base.name):
                result = weapon_info_against_unit(
                    state, attacker.name, "Target", index
                )
                self.assertEqual(result.attack_power, base.values[0] + 33 + 110)
                expected_range = base.values[2] + (2 if base.values[2] > 1 else 0)
                self.assertEqual(result.range_value, expected_range)
                self.assertEqual(result.energy_consumption, 0)
                self.assertEqual(result.current_ammo, attacker.ammo[index])
                self.assertEqual(result.flags, (base.flags[0], 1))
                for field_index in (1, 3, 4, 5, 7, 9, 10, 11, 12, 13):
                    self.assertEqual(
                        result.values[field_index], base.values[field_index]
                    )

    def test_pp9_only_changes_the_native_range_word_when_base_value_exceeds_one(self):
        state, attacker = self.make_state()
        result_range_gt_one = weapon_info_against_unit(state, attacker.name, None, 0)
        result_range_one = weapon_info_against_unit(state, attacker.name, None, 1)
        self.assertEqual(result_range_gt_one.range_value, 4 + 2)
        self.assertEqual(result_range_one.range_value, 1)

    def test_pp12_and_pp14_effects_are_independent(self):
        state, attacker = self.make_state()
        pilot = state.pilots[attacker.pilot_name]
        pilot.pp_levels = tuple(1 if i == 12 else 0 for i in range(15))
        with_pp12 = weapon_info_against_unit(state, attacker.name, None, 0)
        self.assertEqual(with_pp12.flags[1], 1)
        self.assertEqual(with_pp12.energy_consumption, OPTIMUS_TIANERX_WEAPONS[0].values[6])

        pilot.pp_levels = tuple(1 if i == 14 else 0 for i in range(15))
        with_pp14 = weapon_info_against_unit(state, attacker.name, None, 0)
        self.assertEqual(with_pp14.flags[1], OPTIMUS_TIANERX_WEAPONS[0].flags[1])
        self.assertEqual(with_pp14.energy_consumption, 0)

    def test_pilot_nil_uses_zero_level_and_zero_active_pp(self):
        state, attacker = self.make_state()
        attacker.pilot_name = None
        result = weapon_info_against_unit(state, attacker.name, None, 0)
        base = OPTIMUS_TIANERX_WEAPONS[0]
        self.assertEqual(result.attack_power, base.values[0] + attacker.attack_adjust)
        self.assertEqual(result.range_value, base.values[2])
        self.assertEqual(result.energy_consumption, base.values[6])
        self.assertEqual(result.flags, base.flags)
        self.assertEqual(result.current_ammo, attacker.ammo[0])

    def test_attack_adjust_none_uses_native_zero_initialized_ivar(self):
        state, attacker = self.make_state()
        attacker.attack_adjust = None
        result = weapon_info_against_unit(state, attacker.name, None, 0)
        self.assertEqual(
            result.attack_power,
            OPTIMUS_TIANERX_WEAPONS[0].values[0] + 110,
        )

    def test_unresolved_pilot_and_invalid_native_inputs_fail_closed(self):
        state, attacker = self.make_state()
        attacker.pilot_name = "Missing Pilot"
        with self.assertRaises(ValueError):
            weapon_info_against_unit(state, attacker.name, None, 0)
        attacker.pilot_name = "Pilot A"
        attacker.ammo = None
        with self.assertRaises(ValueError):
            weapon_info_against_unit(state, attacker.name, None, 0)
        attacker.ammo = (1, 2, 3, 4, 5, 6)
        for index in (-1, 6, True, 2.5):
            with self.subTest(index=index):
                with self.assertRaises(ValueError):
                    weapon_info_against_unit(state, attacker.name, None, index)

    def test_arch_thunder_weapon_copy_scales_power_from_global_aim_point(self):
        state, attacker = self.make_state()
        pilot = state.pilots[attacker.pilot_name]
        pilot.level = 11
        pilot.will_power = 113
        # The area branch does not read PP9/12/14 or replace the copied ammo word.
        pilot.pp_levels = None
        attacker.ammo = None

        defender = UnitState(
            name="Defender",
            unit_info_name="Inishiard",
            cell_position=Position(5, 7),
        )
        resolve_unit_info(defender)
        state.units[defender.name] = defender
        state.arch_thunder_aim_point = Position(5, 5)

        result = weapon_info_against_unit(
            state, attacker.name, defender.name, 5
        )

        # (base 1200 + attackAdjust 33 + 10 * level 11) * (3 + 1 - 2) / 4
        self.assertEqual(result.attack_power, 671)
        self.assertEqual(result.values[6], 150)
        self.assertEqual(result.current_ammo, -1)

    def test_arch_thunder_weapon_copy_accepts_explicit_aim_point(self):
        state, attacker = self.make_state()
        pilot = state.pilots[attacker.pilot_name]
        pilot.level = 11
        pilot.will_power = 113
        defender = UnitState(
            name="Defender",
            unit_info_name="Inishiard",
            cell_position=Position(5, 5),
        )
        resolve_unit_info(defender)
        state.units[defender.name] = defender

        result = weapon_info_against_unit(
            state,
            attacker.name,
            defender.name,
            5,
            aim_point=Position(5, 5),
        )

        self.assertEqual(result.attack_power, 1343)

    def test_arch_thunder_target_branch_rejects_unknown_aim_or_position(self):
        state, attacker = self.make_state()
        state.arch_thunder_aim_point = None
        pilot = state.pilots[attacker.pilot_name]
        pilot.level = 11
        pilot.will_power = 113
        defender = UnitState(
            name="Defender",
            unit_info_name="Inishiard",
            cell_position=Position(0, 0),
        )
        resolve_unit_info(defender)
        state.units[defender.name] = defender
        with self.assertRaisesRegex(ValueError, "aim point"):
            weapon_info_against_unit(state, attacker.name, defender.name, 5)
        state.arch_thunder_aim_point = Position(0, 0)
        defender.cell_position = None
        with self.assertRaisesRegex(ValueError, "cell position"):
            weapon_info_against_unit(state, attacker.name, defender.name, 5)

    def test_native_dynamic_weapon_copy_supports_other_static_tables(self):
        state = RuntimeState()
        attacker = UnitState(name="Tianerx", unit_info_name="Tianerx")
        attacker.attack_adjust = 7
        attacker.pilot_name = "Pilot B"
        resolve_unit_info(attacker)
        state.units[attacker.name] = attacker
        state.pilots["Pilot B"] = PilotState(
            name="Pilot B", ability=PilotAbility(), level=11,
            pp_levels=(0,) * 15, pp_flags=(0,) * 15,
        )
        result = weapon_info_against_unit(state, attacker.name, None, 0)
        self.assertEqual(result.attack_power, 600 + 7 + 110)
        self.assertEqual(result.current_ammo, attacker.ammo[0])
        self.assertEqual(result.range_value, 4)

    def test_mechanical_unit_uses_half_pilot_level_for_weapon_power(self):
        state = RuntimeState()
        attacker = UnitState(name="Centurion Altered", unit_info_name="Centurion Altered")
        attacker.pilot_name = "Pilot C"
        resolve_unit_info(attacker)
        state.units[attacker.name] = attacker
        state.pilots["Pilot C"] = PilotState(
            name="Pilot C", ability=PilotAbility(), level=11,
            pp_levels=(0,) * 15, pp_flags=(0,) * 15,
        )
        result = weapon_info_against_unit(state, attacker.name, None, 0)
        self.assertEqual(result.attack_power, 1000 + 50)
        self.assertEqual(result.current_ammo, attacker.ammo[0])

    def test_generic_area_weapon_copy_uses_native_distance_scaling_table(self):
        self.assertEqual(
            AREA_WEAPON_DISTANCE_SCALING,
            (True, False, False, False, True, True, False, True),
        )

        def make_area_state(model, *, cell_position):
            state = RuntimeState()
            attacker = UnitState(name=model, unit_info_name=model)
            attacker.cell_position = cell_position
            attacker.pilot_name = "Pilot"
            resolve_unit_info(attacker)
            state.units[model] = attacker
            state.pilots["Pilot"] = PilotState(
                name="Pilot", ability=PilotAbility(), level=11,
                will_power=100, pp_levels=(0,) * 15, pp_flags=(0,) * 15,
            )
            defender = UnitState(
                name="Target", unit_info_name="Inishiard",
                cell_position=Position(3, 0),
            )
            resolve_unit_info(defender)
            state.units[defender.name] = defender
            return state, attacker, defender

        # areaWeaponId 1 is not distance-scaled and does not need positions.
        state, attacker, defender = make_area_state(
            "Super Huben Draknir", cell_position=None
        )
        defender.cell_position = None
        unscaled = weapon_info_against_unit(state, attacker.name, defender.name, 5)
        self.assertEqual(unscaled.attack_power, 1200 + 110)

        # areaWeaponId 4 uses areaWeaponRange = willPower / 25.
        state, attacker, _ = make_area_state("Legnus", cell_position=Position(0, 0))
        self.assertEqual(area_weapon_range(state, attacker.name), 4)
        scaled_4 = weapon_info_against_unit(state, attacker.name, "Target", 5)
        self.assertEqual(scaled_4.attack_power, (1000 + 110) * (5 - 3) // 5)

        # areaWeaponId 5 has a fixed areaWeaponRange of 256.
        state, attacker, _ = make_area_state(
            "Legnus Optimus", cell_position=Position(0, 0)
        )
        self.assertEqual(area_weapon_range(state, attacker.name), 256)
        scaled_5 = weapon_info_against_unit(state, attacker.name, "Target", 5)
        self.assertEqual(scaled_5.attack_power, (1000 + 110) * (257 - 3) // 257)

    def test_remaining_generic_area_ids_keep_base_power_and_area_ranges(self):
        cases = (
            ("Super Huben Draknir", 1, 5, 100),
            ("Ignar Trakhis", 2, 16, 100),
            ("Ignar Trakhis Optimus", 3, 16, 100),
            ("Celtakroth", 6, 12, 123),
            ("Hekanticlus", 7, 10, 100),
        )
        for model, area_id, expected_range, will_power in cases:
            with self.subTest(model=model, area_id=area_id):
                state = RuntimeState()
                attacker = UnitState(name=model, unit_info_name=model)
                # The ID 7 getter's dynamic copy has a distance-scaling
                # branch even though its mass-area shape factory returns nil.
                attacker.cell_position = Position(0, 0)
                attacker.pilot_name = "Pilot"
                resolve_unit_info(attacker)
                state.units[model] = attacker
                state.pilots["Pilot"] = PilotState(
                    name="Pilot", ability=PilotAbility(), level=11,
                    will_power=will_power, pp_levels=(0,) * 15, pp_flags=(0,) * 15,
                )
                defender = UnitState(
                    name="Target", unit_info_name="Inishiard",
                    cell_position=Position(0, 0),
                )
                resolve_unit_info(defender)
                state.units[defender.name] = defender
                index = attacker.num_weapons - 1
                result = weapon_info_against_unit(state, model, defender.name, index)
                static = native_weapon_table_for_unit(attacker)[index]
                self.assertEqual(static.values[2], area_id)
                self.assertEqual(area_weapon_range(state, model), expected_range)
                self.assertEqual(result.attack_power, static.values[0] + (50 if area_id == 7 else 110))

    def test_unknown_weapon_table_and_mismatched_unitinfo_fail_closed(self):
        state, attacker = self.make_state()
        attacker.weapon_info_set = None
        with self.assertRaises(ValueError):
            weapon_info_against_unit(state, attacker.name, None, 0)
        attacker.weapon_info_set = "tianerx_optimus"
        attacker.unit_info_name = "Tianerx"
        with self.assertRaises(ValueError):
            weapon_info_against_unit(state, attacker.name, None, 0)



class AttackCalculationTests(unittest.TestCase):
    def make_state(self, *, attacker_weapon=0, attacker_field=1, defender_field=2):
        state = RuntimeState()
        attacker = UnitState(name="Tianerx Optimus")
        attacker.unit_info_name = "Tianerx Optimus"
        attacker.weapon_info_set = "tianerx_optimus"
        attacker.num_weapons = len(OPTIMUS_TIANERX_WEAPONS)
        attacker.attack_adjust = 17
        attacker.ammo = (9, 8, 7, 6, 5, -1, 0)
        attacker.pilot_name = "Attacker Pilot"
        attacker.cell_position = Position(0, 0)
        resolve_unit_info(attacker)
        state.units[attacker.name] = attacker
        state.pilots[attacker.pilot_name] = PilotState(
            name=attacker.pilot_name,
            ability=PilotAbility(
                offense_power=115, defense_power=99, accuracy=117,
                dexterity=120, agility=111, wave_power=125,
                initial_will_power=113, min_critical=5, pilot_exp=500,
            ),
            level=11,
            will_power=113,
            pp_levels=(2, 1, 2, 0, 1, 1, 0, 0, 0, 2, 0, 0, 1, 0, 0),
            pp_flags=(1,) * 15,
        )

        defender = UnitState(name="Defender")
        defender.unit_info_name = "Inishiard"
        defender.pilot_name = "Defender Pilot"
        defender.cell_position = Position(1, 0)
        resolve_unit_info(defender)
        state.units[defender.name] = defender
        state.pilots[defender.pilot_name] = PilotState(
            name=defender.pilot_name,
            ability=PilotAbility(
                offense_power=80, defense_power=90, accuracy=100,
                dexterity=92, agility=85, wave_power=94,
                initial_will_power=91, min_critical=1, pilot_exp=300,
            ),
            level=8,
            will_power=91,
            pp_levels=(0, 0, 1, 2, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0),
            pp_flags=(1,) * 15,
        )
        grid = FieldTypeGrid(
            path="<test>", width=2, height=1, field_types=(attacker_field, defender_field)
        )
        return state, attacker, defender, grid

    def test_native_calculation_returns_seven_fields_and_bounded_hit(self):
        state, attacker, defender, grid = self.make_state()
        result = calculate_attack_with_weapon(
            state, attacker.name, defender.name, 0, grid
        )
        self.assertEqual(result.weapon_index, 0)
        self.assertEqual(result.counter_weapon, -1)
        self.assertEqual(result.weapon_flag_0x3c, 1)
        self.assertEqual(result.hit_chance, max(5, min(95, result.hit_chance)))
        self.assertGreaterEqual(result.normal_damage, 0)
        self.assertGreaterEqual(result.critical_damage, 0)
        self.assertEqual(result.effective_barrier, (300 + 8 * 5) * (94 + 91) // 100)
        self.assertEqual(result.native_word_0x10, result.native_word_0x0c * 5 // 4)
        self.assertEqual(attacker.current_hp, None)
        self.assertEqual(defender.current_hp, None)
        self.assertEqual(attacker.ammo, (9, 8, 7, 6, 5, -1, 0))

    def test_armor_is_subtracted_only_when_weapon_flag_zero(self):
        state, attacker, defender, grid = self.make_state(attacker_field=1, defender_field=1)
        bypass_before = calculate_attack_with_weapon(
            state, attacker.name, defender.name, 0, grid
        )
        normal_before = calculate_attack_with_weapon(
            state, attacker.name, defender.name, 1, grid
        )
        defender.upgrades.armor += 100
        bypass_after = calculate_attack_with_weapon(
            state, attacker.name, defender.name, 0, grid
        )
        normal_after = calculate_attack_with_weapon(
            state, attacker.name, defender.name, 1, grid
        )
        self.assertEqual(bypass_before.weapon_flag_0x3c, 1)
        self.assertEqual(normal_before.weapon_flag_0x3c, 0)
        self.assertEqual(bypass_after.normal_damage, bypass_before.normal_damage)
        self.assertEqual(bypass_after.critical_damage, bypass_before.critical_damage)
        self.assertEqual(normal_after.normal_damage, normal_before.normal_damage - 100)
        self.assertEqual(normal_after.critical_damage, normal_before.critical_damage - 100)

    def test_nil_pilot_uses_unit_barrier_without_wave_scaling_and_zero_pilot_stats(self):
        state, attacker, defender, grid = self.make_state()
        defender.pilot_name = None
        result = calculate_attack_with_weapon(
            state, attacker.name, defender.name, 0, grid
        )
        self.assertEqual(result.effective_barrier, defender.base_stats.barrier)


    def test_nonnegative_counter_weapon_slot_uses_default_damage_modifier(self):
        state, attacker, defender, grid = self.make_state()
        baseline = calculate_attack_with_weapon(
            state, attacker.name, defender.name, 0, grid, counter_weapon=-1
        )
        selected_counter_slot = calculate_attack_with_weapon(
            state, attacker.name, defender.name, 0, grid, counter_weapon=0
        )
        self.assertEqual(selected_counter_slot.normal_damage, baseline.normal_damage)
        self.assertEqual(selected_counter_slot.critical_damage, baseline.critical_damage)
        self.assertEqual(selected_counter_slot.hit_chance, baseline.hit_chance)
        self.assertEqual(selected_counter_slot.counter_weapon, 0)

    def test_counter_weapon_sentinel_minus_three_doubles_hit_and_halves_damage(self):
        state, attacker, defender, grid = self.make_state()
        normal = calculate_attack_with_weapon(
            state, attacker.name, defender.name, 0, grid, counter_weapon=-1
        )
        special = calculate_attack_with_weapon(
            state, attacker.name, defender.name, 0, grid, counter_weapon=-3
        )
        self.assertEqual(special.hit_chance, max(5, min(95, normal.hit_chance * 2)))
        self.assertEqual(special.normal_damage, normal.normal_damage // 2)
        self.assertEqual(special.critical_damage, normal.critical_damage // 2)

    def test_counter_weapon_sentinel_minus_two_halves_hit_and_scales_damage(self):
        state, attacker, defender, grid = self.make_state()
        state.pilots[attacker.pilot_name].ability.accuracy = 0
        normal = calculate_attack_with_weapon(
            state, attacker.name, defender.name, 0, grid, counter_weapon=-1
        )
        special = calculate_attack_with_weapon(
            state, attacker.name, defender.name, 0, grid, counter_weapon=-2
        )
        self.assertLess(normal.hit_chance, 95)
        self.assertEqual(special.hit_chance, max(5, min(95, normal.hit_chance // 2)))
        self.assertEqual(special.normal_damage, (normal.normal_damage * 5 + 3) // 4)
        self.assertEqual(special.critical_damage, (normal.critical_damage * 5 + 3) // 4)

    def test_terrain_elemental_values_are_selected_from_each_units_elemental_type(self):
        state, attacker, defender, _grid = self.make_state(attacker_field=1, defender_field=2)
        a_info = find_unit_info_for_instance_name(attacker.unit_info_name)
        d_info = find_unit_info_for_instance_name(defender.unit_info_name)
        same_terrain = FieldTypeGrid("<same>", 2, 1, (1, 1))
        mixed_terrain = FieldTypeGrid("<mixed>", 2, 1, (1, 4))
        same = calculate_attack_with_weapon(
            state, attacker.name, defender.name, 0, same_terrain
        )
        mixed = calculate_attack_with_weapon(
            state, attacker.name, defender.name, 0, mixed_terrain
        )
        self.assertEqual(a_info.elemental_type, 1)
        self.assertEqual(d_info.elemental_type, 0)
        # Plain vs Forest changes the elemental-indexed FieldInfo adjustment
        # (Plain raw[2]-raw[1] == 0; Forest raw[2]-raw[1] == -1).
        self.assertNotEqual(same.normal_damage, mixed.normal_damage)

    def test_rejects_missing_positions_unknown_weapon_and_bad_grid(self):
        state, attacker, defender, grid = self.make_state()
        attacker.cell_position = None
        with self.assertRaises(ValueError):
            calculate_attack_with_weapon(state, attacker.name, defender.name, 0, grid)
        attacker.cell_position = Position(0, 0)
        with self.assertRaises(ValueError):
            calculate_attack_with_weapon(state, attacker.name, defender.name, 6, grid)
        bad_grid = FieldTypeGrid("<bad>", 2, 1, (1,))
        with self.assertRaises(ValueError):
            calculate_attack_with_weapon(state, attacker.name, defender.name, 0, bad_grid)



    def test_calculates_with_non_optimus_static_weapon_table(self):
        state = RuntimeState()
        attacker = UnitState(name="Tianerx", unit_info_name="Tianerx")
        attacker.attack_adjust = 17
        attacker.pilot_name = "Attacker Pilot"
        attacker.cell_position = Position(0, 0)
        resolve_unit_info(attacker)
        state.units[attacker.name] = attacker
        state.pilots[attacker.pilot_name] = PilotState(
            name=attacker.pilot_name,
            ability=PilotAbility(
                offense_power=115, accuracy=117, wave_power=125,
                min_critical=5,
            ),
            level=11,
            will_power=113,
            pp_levels=(0,) * 15,
            pp_flags=(1,) * 15,
        )

        defender = UnitState(name="Defender", unit_info_name="Inishiard")
        defender.cell_position = Position(1, 0)
        resolve_unit_info(defender)
        state.units[defender.name] = defender
        grid = FieldTypeGrid(
            path="<test>", width=2, height=1, field_types=(1, 2)
        )

        result = calculate_attack_with_weapon(
            state, attacker.name, defender.name, 0, grid
        )

        self.assertEqual(result.attacker_unit_name, attacker.name)
        self.assertEqual(result.weapon_index, 0)
        self.assertTrue(5 <= result.hit_chance <= 95)
        self.assertGreaterEqual(result.normal_damage, 0)
        self.assertGreaterEqual(result.critical_damage, 0)


class AttackExpectationTests(unittest.TestCase):
    def make_expectation_state(self, *, attack_type: int = 2):
        state = RuntimeState()
        attacker = UnitState(name="Tianerx Optimus")
        attacker.unit_info_name = "Tianerx Optimus"
        attacker.weapon_info_set = "tianerx_optimus"
        attacker.num_weapons = len(OPTIMUS_TIANERX_WEAPONS)
        attacker.attack_adjust = 17
        attacker.ammo = (9, 8, 7, 6, 5, -1, 0)
        attacker.pilot_name = "Attacker Pilot"
        attacker.cell_position = Position(0, 0)
        attacker.attack_type = attack_type
        resolve_unit_info(attacker)
        state.units[attacker.name] = attacker
        state.pilots[attacker.pilot_name] = PilotState(
            name=attacker.pilot_name,
            ability=PilotAbility(
                offense_power=115, defense_power=99, accuracy=117,
                dexterity=120, agility=111, wave_power=125,
                initial_will_power=113, min_critical=5, pilot_exp=500,
            ),
            level=11,
            will_power=113,
            pp_levels=(2, 1, 2, 0, 1, 1, 0, 0, 0, 2, 0, 0, 1, 0, 0),
            pp_flags=(1,) * 15,
        )
        defender = UnitState(name="Defender")
        defender.unit_info_name = "Inishiard"
        defender.pilot_name = "Defender Pilot"
        defender.cell_position = Position(1, 0)
        resolve_unit_info(defender)
        state.units[defender.name] = defender
        state.pilots[defender.pilot_name] = PilotState(
            name=defender.pilot_name,
            ability=PilotAbility(
                offense_power=80, defense_power=90, accuracy=100,
                dexterity=92, agility=85, wave_power=94,
                initial_will_power=91, min_critical=1, pilot_exp=300,
            ),
            level=8,
            will_power=91,
            pp_levels=(0, 0, 1, 2, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0),
            pp_flags=(1,) * 15,
        )
        attacker.current_hp = calculate_max_hp(state, attacker.name)
        defender.current_hp = calculate_max_hp(state, defender.name) // 2
        grid = FieldTypeGrid(
            path="<test>", width=2, height=1, field_types=(1, 2)
        )
        return state, attacker, defender, grid

    def test_native_accuracy_thresholds_are_indexed_by_attack_type(self):
        self.assertEqual(
            UNIT_ATTACK_ACCURACY_THRESHOLDS,
            (
                (95, 90, 50),
                (90, 80, 40),
                (85, 70, 30),
                (70, 50, 15),
            ),
        )
        for attack_type, expected in enumerate(UNIT_ATTACK_ACCURACY_THRESHOLDS):
            state, attacker, _defender, _grid = self.make_expectation_state(
                attack_type=attack_type
            )
            self.assertEqual(
                unit_attack_accuracy_thresholds(state, attacker.name),
                expected,
            )

    def test_nonlethal_expectation_uses_damage_hit_chance_and_accuracy_multiplier(self):
        state, attacker, defender, grid = self.make_expectation_state()
        calculation = calculate_attack_with_weapon(
            state, attacker.name, defender.name, 0, grid, counter_weapon=-1
        )
        defender.current_hp = calculation.normal_damage + 1

        report = attack_expectation_with_weapon(
            state, attacker.name, defender.name, 0, grid
        )

        self.assertFalse(report.lethal)
        self.assertEqual(report.defender_hp, calculation.normal_damage + 1)
        self.assertEqual(report.expectation_damage_value, calculation.normal_damage)
        self.assertEqual(report.expectation_hit_chance, calculation.hit_chance)
        excellent, good, poor = UNIT_ATTACK_ACCURACY_THRESHOLDS[attacker.attack_type]
        expected_multiplier = (
            1.5 if calculation.hit_chance >= excellent
            else 1.2 if calculation.hit_chance >= good
            else 1.0 if calculation.hit_chance >= poor
            else 0.5
        )
        self.assertEqual(report.accuracy_multiplier, expected_multiplier)
        self.assertEqual(
            report.score,
            (float(calculation.hit_chance) * expected_multiplier)
            * float(calculation.normal_damage),
        )

    def test_all_four_native_accuracy_multiplier_bands_are_used(self):
        state, attacker, _defender, _grid = self.make_expectation_state(attack_type=2)
        expected_bands = (
            (95, 1.5),
            (85, 1.5),
            (70, 1.2),
            (30, 1.0),
            (29, 0.5),
        )
        for desired_hit, expected_multiplier in expected_bands:
            with self.subTest(hit_chance=desired_hit):
                self.assertEqual(
                    unit_attack_accuracy_expectation_multiplier(
                        state, attacker.name, desired_hit
                    ),
                    expected_multiplier,
                )

    def test_lethal_expectation_adds_attacker_max_hp_and_rewards_non_counter_tenfold(self):
        state, attacker, defender, grid = self.make_expectation_state(attack_type=0)
        calculation = calculate_attack_with_weapon(
            state, attacker.name, defender.name, 0, grid, counter_weapon=-1
        )
        defender.current_hp = calculation.normal_damage
        attacker_max_hp = calculate_max_hp(state, attacker.name)
        excellent, good, poor = UNIT_ATTACK_ACCURACY_THRESHOLDS[0]

        normal = attack_expectation_with_weapon(
            state, attacker.name, defender.name, 0, grid, is_counter=False
        )
        counter = attack_expectation_with_weapon(
            state, attacker.name, defender.name, 0, grid, is_counter=True
        )

        expected_hit = calculation.hit_chance * 2
        expected_multiplier = (
            1.5 if expected_hit >= excellent
            else 1.2 if expected_hit >= good
            else 1.0 if expected_hit >= poor
            else 0.5
        )
        base = calculation.normal_damage + attacker_max_hp
        self.assertTrue(normal.lethal)
        self.assertTrue(counter.lethal)
        self.assertEqual(normal.expectation_hit_chance, expected_hit)
        self.assertEqual(counter.expectation_hit_chance, expected_hit)
        self.assertEqual(normal.expectation_damage_value, base * 10)
        self.assertEqual(counter.expectation_damage_value, base)
        self.assertEqual(normal.accuracy_multiplier, expected_multiplier)
        self.assertEqual(counter.accuracy_multiplier, expected_multiplier)
        self.assertEqual(normal.score, (float(expected_hit) * expected_multiplier) * float(base * 10))
        self.assertEqual(counter.score, (float(expected_hit) * expected_multiplier) * float(base))

    def test_attack_expectation_fails_closed_for_invalid_attack_type_and_unknown_hp(self):
        state, attacker, defender, grid = self.make_expectation_state()
        attacker.attack_type = 4
        with self.assertRaisesRegex(ValueError, "attackType"):
            attack_expectation_with_weapon(
                state, attacker.name, defender.name, 0, grid
            )
        attacker.attack_type = 2
        defender.current_hp = None
        with self.assertRaisesRegex(ValueError, "HP is unresolved"):
            attack_expectation_with_weapon(
                state, attacker.name, defender.name, 0, grid
            )


class ArchThunderAreaTests(unittest.TestCase):
    def make_state(self, *, will_power=100, pending_will=0, with_pilot=True):
        state = RuntimeState()
        attacker = UnitState(name="Tianerx Optimus")
        attacker.unit_info_name = "Tianerx Optimus"
        attacker.weapon_info_set = "tianerx_optimus"
        attacker.num_weapons = len(OPTIMUS_TIANERX_WEAPONS)
        resolve_unit_info(attacker)
        state.units[attacker.name] = attacker
        if with_pilot:
            attacker.pilot_name = "Arch Pilot"
            state.pilots[attacker.pilot_name] = PilotState(
                name=attacker.pilot_name,
                will_power=will_power,
                will_power_change=pending_will,
            )
        state.stage.live_units.append(attacker.name)
        return state, attacker

    def test_attack_calculation_accepts_only_the_six_extracted_weapon_indices(self):
        state, attacker = self.make_state()
        defender = UnitState(
            name="Defender",
            unit_info_name="Inishiard",
            cell_position=Position(1, 0),
        )
        resolve_unit_info(defender)
        state.units[defender.name] = defender
        attacker.cell_position = Position(0, 0)
        grid = FieldTypeGrid("<indices>", 2, 1, (1, 1))
        for invalid in (-1, 6, True, 6.0):
            with self.subTest(weapon_index=invalid):
                with self.assertRaises(ValueError):
                    calculate_attack_with_weapon(
                        state, attacker.name, defender.name, invalid, grid
                    )

    def test_native_arch_thunder_range_formula_and_area_range_sum(self):
        for will, attack_range, aim_range in (
            (20, 0, 1),
            (100, 2, 5),
            (113, 3, 5),
            (180, 4, 9),
            (300, 7, 15),
        ):
            with self.subTest(will_power=will):
                state, attacker = self.make_state(will_power=will)
                result = arch_thunder_ranges(state, attacker.name)
                self.assertEqual(result.will_power, will)
                self.assertEqual(result.attack_range, attack_range)
                self.assertEqual(result.aim_range, aim_range)
                self.assertEqual(result.aim_plus_attack_range, attack_range + aim_range)

    def test_range_uses_current_pilot_will_not_pending_will_change(self):
        state, attacker = self.make_state(will_power=100, pending_will=80)
        result = arch_thunder_ranges(state, attacker.name)
        self.assertEqual(result.will_power, 100)
        self.assertEqual(result.attack_range, 2)
        self.assertEqual(result.aim_range, 5)

    def test_nil_pilot_follows_native_zero_message_result(self):
        state, attacker = self.make_state(with_pilot=False)
        result = arch_thunder_ranges(state, attacker.name)
        self.assertEqual(result.will_power, 0)
        self.assertEqual(result.attack_range, 0)
        self.assertEqual(result.aim_range, 0)
        self.assertEqual(result.aim_plus_attack_range, 0)

    def test_unresolved_pilot_and_unverified_weapon_state_fail_closed(self):
        state, attacker = self.make_state()
        state.pilots[attacker.pilot_name].will_power = None
        with self.assertRaisesRegex(ValueError, "will_power"):
            arch_thunder_ranges(state, attacker.name)
        state.pilots[attacker.pilot_name].will_power = 100
        attacker.weapon_info_set = None
        with self.assertRaises(ValueError):
            arch_thunder_ranges(state, attacker.name)
        attacker.weapon_info_set = "tianerx_optimus"
        attacker.num_weapons = 5
        with self.assertRaises(ValueError):
            arch_thunder_ranges(state, attacker.name)

    def test_arch_thunder_distance_is_native_manhattan_not_euclidean(self):
        self.assertEqual(
            arch_thunder_manhattan_distance(Position(1, 2), Position(4, 6)),
            7,
        )
        self.assertEqual(
            arch_thunder_manhattan_distance(Position(-2, 4), Position(1, 0)),
            7,
        )

    def test_target_selection_uses_focus_cell_live_order_and_no_faction_filter(self):
        state, attacker = self.make_state(will_power=130)
        attacker.cell_position = Position(0, 0)
        state.stage.live_units.extend(("Enemy", "Ally", "Outside"))
        state.units["Enemy"] = UnitState(
            name="Enemy", cell_position=Position(8, 5), faction=1
        )
        state.units["Ally"] = UnitState(
            name="Ally", cell_position=Position(5, 8), faction=0
        )
        state.units["Outside"] = UnitState(
            name="Outside", cell_position=Position(7, 7), faction=1
        )
        result = select_arch_thunder_targets(
            state, attacker.name, Position(5, 5)
        )
        self.assertEqual(result.attack_range, 3)
        self.assertEqual(
            [(target.unit_name, target.distance) for target in result.targets],
            [("Enemy", 3), ("Ally", 3)],
        )

    def test_missing_live_unit_position_fails_closed(self):
        state, attacker = self.make_state(will_power=100)
        state.stage.live_units.append("Unknown position")
        state.units["Unknown position"] = UnitState(name="Unknown position")
        with self.assertRaisesRegex(ValueError, "cell position"):
            select_arch_thunder_targets(state, attacker.name, Position(0, 0))

    def test_distance_attenuation_matches_native_integer_ratio(self):
        self.assertEqual(arch_thunder_damage_power_for_distance(1500, 0, 3), 1500)
        self.assertEqual(arch_thunder_damage_power_for_distance(1500, 1, 3), 1125)
        self.assertEqual(arch_thunder_damage_power_for_distance(1500, 3, 3), 375)
        self.assertEqual(arch_thunder_damage_power_for_distance(1000, 2, 4), 600)
        self.assertEqual(arch_thunder_damage_power_for_distance(101, 2, 4), 60)

    def test_distance_attenuation_rejects_targets_outside_range_and_bad_words(self):
        for args in ((100, 4, 3), (100, -1, 3), (100, 0, -1), (True, 0, 3)):
            with self.subTest(args=args):
                with self.assertRaises(ValueError):
                    arch_thunder_damage_power_for_distance(*args)



if __name__ == "__main__":
    unittest.main()
