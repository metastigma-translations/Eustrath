import unittest

from tools.combat_calculation import elemental_adjust_for_weapon
from tools.runtime_state import RuntimeState, UnitState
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


if __name__ == "__main__":
    unittest.main()
