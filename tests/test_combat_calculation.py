import unittest

from tools.combat_calculation import (
    effective_pp_against_pilot,
    elemental_adjust_for_weapon,
    weapon_info_against_unit,
)
from tools.runtime_state import PilotAbility, PilotState, RuntimeState, UnitState
from tools.unit_info import UNIT_INFOS
from tools.weapon_info import OPTIMUS_TIANERX_WEAPONS
from tools.unit_movement_stats import resolve_unit_info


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

    def test_rejects_weapon_count_that_disagrees_with_native_table(self):
        state, attacker, defender = self.make_state()
        attacker.num_weapons = 5
        with self.assertRaises(ValueError):
            elemental_adjust_for_weapon(state, attacker.name, defender.name, 0)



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

    def test_arch_thunder_target_dependent_branch_is_explicitly_unsupported(self):
        state, attacker = self.make_state()
        with self.assertRaisesRegex(ValueError, "target-dependent"):
            weapon_info_against_unit(state, attacker.name, "Target", 5)

    def test_other_weapon_tables_and_non_optimus_unitinfo_are_rejected(self):
        state, attacker = self.make_state()
        attacker.weapon_info_set = None
        with self.assertRaises(ValueError):
            weapon_info_against_unit(state, attacker.name, None, 0)
        attacker.weapon_info_set = "tianerx_optimus"
        attacker.unit_info_name = "Tianerx"
        with self.assertRaises(ValueError):
            weapon_info_against_unit(state, attacker.name, None, 0)


if __name__ == "__main__":
    unittest.main()
