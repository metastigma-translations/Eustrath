import unittest

from tools.attack_result import adjust_attack_result_to_damage
from tools.runtime_state import AttackResult, RuntimeState, UnitState
from tools.unit_movement_stats import resolve_unit_info


class AttackResultAdjustmentTests(unittest.TestCase):
    def make_state(self):
        state = RuntimeState()
        defender = UnitState(name="Defender")
        defender.unit_info_name = "Tianerx Optimus"
        resolve_unit_info(defender)
        state.units[defender.name] = defender
        return state, defender

    def test_positive_override_adjusts_damage_hp_and_native_tail_word(self):
        state, defender = self.make_state()
        result = AttackResult(
            damage=100,
            hp=900,
            hit=True,
            critical=False,
            destroyed=False,
            native_word_0x20=777,
            native_word_0x28=5,
            experience=12,
        )

        adjustment = adjust_attack_result_to_damage(state, defender.name, result, 250)

        self.assertEqual(adjustment.armor, 150)
        self.assertEqual(adjustment.damage_delta, 150)
        self.assertEqual(result.damage, 250)
        self.assertEqual(result.hp, 750)
        self.assertFalse(result.destroyed)
        self.assertEqual(result.native_word_0x20, 405)
        self.assertEqual(result.native_word_0x28, 5)
        self.assertEqual(result.experience, 12)
        self.assertTrue(result.hit)
        self.assertFalse(result.critical)

    def test_reduced_damage_restores_hp_by_the_damage_delta(self):
        state, defender = self.make_state()
        result = AttackResult(damage=100, hp=900, native_word_0x28=10)

        adjust_attack_result_to_damage(state, defender.name, result, 50)

        self.assertEqual(result.damage, 50)
        self.assertEqual(result.hp, 950)
        self.assertFalse(result.destroyed)
        self.assertEqual(result.native_word_0x20, 210)

    def test_nonpositive_result_hp_marks_destroyed_and_clamps_to_zero(self):
        state, defender = self.make_state()
        result = AttackResult(damage=100, hp=90, native_word_0x28=0)

        adjustment = adjust_attack_result_to_damage(state, defender.name, result, 200)

        self.assertEqual(adjustment.damage_delta, 100)
        self.assertEqual(result.hp, 0)
        self.assertTrue(result.destroyed)

    def test_hp_that_remains_positive_clears_destroyed_flag(self):
        state, defender = self.make_state()
        result = AttackResult(damage=100, hp=90, destroyed=True, native_word_0x28=0)

        adjust_attack_result_to_damage(state, defender.name, result, 90)

        self.assertEqual(result.hp, 100)
        self.assertFalse(result.destroyed)

    def test_nonpositive_override_is_not_in_the_verified_native_call_branch(self):
        state, defender = self.make_state()
        result = AttackResult(damage=100, hp=900, native_word_0x28=0)
        before = (result.damage, result.hp, result.destroyed)
        for override in (0, -1):
            with self.assertRaises(ValueError):
                adjust_attack_result_to_damage(state, defender.name, result, override)
            self.assertEqual((result.damage, result.hp, result.destroyed), before)

    def test_unknown_native_tail_word_fails_without_mutating_result(self):
        state, defender = self.make_state()
        result = AttackResult(damage=100, hp=900, native_word_0x20=77)
        before = (result.damage, result.hp, result.destroyed, result.native_word_0x20)

        with self.assertRaises(ValueError):
            adjust_attack_result_to_damage(state, defender.name, result, 250)

        self.assertEqual(
            (result.damage, result.hp, result.destroyed, result.native_word_0x20),
            before,
        )

    def test_unknown_damage_hp_or_defender_fails_closed(self):
        state, defender = self.make_state()
        result = AttackResult(damage=None, hp=900, native_word_0x28=0)
        with self.assertRaises(ValueError):
            adjust_attack_result_to_damage(state, defender.name, result, 250)

        result = AttackResult(damage=100, hp=900, native_word_0x28=0)
        with self.assertRaises(ValueError):
            adjust_attack_result_to_damage(state, "Unknown unit", result, 250)
        self.assertEqual((result.damage, result.hp), (100, 900))


if __name__ == "__main__":
    unittest.main()
