import unittest

from tools.attack_result import (
    adjusted_hp,
    adjust_attack_result_to_damage,
    apply_event_attack_damage_argument,
    attack_result_against_unit,
    attack_result_with_weapon,
    area_attack_result_with_weapon,
    apply_attack_result,
    apply_battle_scene_results,
    calculate_attack_experience_award,
    pilot_level_after_experience,
    roll_attack_hit,
    critical_ratio_with_weapon,
    roll_critical_with_weapon,
)
from tools.runtime_state import (
    AttackResult, BattleState, PilotAbility, PilotState, RuntimeState, UnitState,
)
from tools.weapon_info import OPTIMUS_TIANERX_WEAPONS
from tools.unit_movement_stats import resolve_unit_info, calculate_max_hp, calculate_max_energy
from tools.pilot_info import pilot_pp_level
from tools.combat_calculation import AttackCalculation, calculate_attack_with_weapon
from tools.runtime_state import Position
from tools.validate_maps import FieldTypeGrid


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



class EventAttackDamageArgumentTests(unittest.TestCase):
    def make_state(self):
        state = RuntimeState()
        defender = UnitState(name="Defender")
        defender.unit_info_name = "Tianerx Optimus"
        resolve_unit_info(defender)
        state.units[defender.name] = defender
        return state, defender

    @staticmethod
    def make_result(*, damage=100, hp=900, destroyed=False):
        return AttackResult(
            damage=damage,
            hp=hp,
            destroyed=destroyed,
            native_word_0x28=5,
            hit=True,
            critical=False,
        )

    def result_snapshot(self, result):
        return (
            result.damage, result.hp, result.destroyed,
            result.native_word_0x20, result.native_word_0x28,
            result.hit, result.critical,
        )

    def test_nil_zero_and_other_negative_arguments_keep_calculated_result(self):
        state, defender = self.make_state()
        for value in (None, 0, -2, -10):
            result = self.make_result()
            before = self.result_snapshot(result)
            report = apply_event_attack_damage_argument(
                state, defender.name, result, value
            )
            self.assertEqual(report.branch, "calculated")
            self.assertIsNone(report.adjustment)
            self.assertEqual(self.result_snapshot(result), before)

    def test_positive_argument_uses_existing_native_adjuster(self):
        state, defender = self.make_state()
        result = self.make_result()
        report = apply_event_attack_damage_argument(
            state, defender.name, result, 250
        )
        self.assertEqual(report.branch, "positive_override")
        self.assertEqual(report.damage_argument, 250)
        self.assertEqual(report.adjustment.damage_after, 250)
        self.assertEqual(result.damage, 250)
        self.assertEqual(result.hp, 750)
        self.assertFalse(result.destroyed)

    def test_minus_one_force_destroy_uses_base_damage_hp_and_injected_roll(self):
        state, defender = self.make_state()
        result = self.make_result(damage=100, hp=900)
        report = apply_event_attack_damage_argument(
            state, defender.name, result, -1, force_destroy_die_roll=55
        )
        self.assertEqual(report.branch, "force_destroy")
        self.assertEqual(report.forced_damage, 1255)
        self.assertEqual(report.force_destroy_die_roll, 55)
        self.assertEqual(result.damage, 1255)
        self.assertEqual(result.hp, 0)
        self.assertTrue(result.destroyed)
        self.assertEqual(report.adjustment.damage_delta, 1155)

    def test_minus_one_already_destroyed_does_not_consume_a_die(self):
        state, defender = self.make_state()
        result = self.make_result(damage=100, hp=0, destroyed=True)
        before = self.result_snapshot(result)
        report = apply_event_attack_damage_argument(
            state, defender.name, result, -1
        )
        self.assertEqual(report.branch, "already_destroyed")
        self.assertIsNone(report.force_destroy_die_roll)
        self.assertEqual(self.result_snapshot(result), before)

    def test_minus_one_requires_known_destroyed_flag_and_roll(self):
        state, defender = self.make_state()
        result = self.make_result()
        result.destroyed = None
        before = self.result_snapshot(result)
        with self.assertRaisesRegex(ValueError, "destroyed must be known"):
            apply_event_attack_damage_argument(
                state, defender.name, result, -1, force_destroy_die_roll=0
            )
        self.assertEqual(self.result_snapshot(result), before)

        result = self.make_result()
        with self.assertRaisesRegex(ValueError, "die roll must be a known integer"):
            apply_event_attack_damage_argument(state, defender.name, result, -1)
        self.assertEqual(self.result_snapshot(result), (
            100, 900, False, None, 5, True, False
        ))

    def test_minus_one_rejects_out_of_range_roll_without_mutation(self):
        state, defender = self.make_state()
        result = self.make_result()
        before = self.result_snapshot(result)
        for die in (-1, 100):
            with self.assertRaisesRegex(ValueError, "must be in 0..99"):
                apply_event_attack_damage_argument(
                    state, defender.name, result, -1, force_destroy_die_roll=die
                )
            self.assertEqual(self.result_snapshot(result), before)


class AdjustedHpTests(unittest.TestCase):
    def make_state(self):
        state = RuntimeState()
        unit = UnitState(name="Defender")
        unit.unit_info_name = "Tianerx Optimus"
        unit.current_hp = 1200
        unit.min_hp = 1000
        resolve_unit_info(unit)
        state.units[unit.name] = unit
        return state, unit

    def test_adjusted_hp_clamps_damage_at_native_minimum_without_mutating_unit(self):
        state, unit = self.make_state()
        result = adjusted_hp(state, unit.name, -5000)
        self.assertEqual(result, 1000)
        self.assertEqual(unit.current_hp, 1200)

    def test_adjusted_hp_clamps_healing_at_derived_maximum(self):
        state, unit = self.make_state()
        unit.current_hp = 6900
        result = adjusted_hp(state, unit.name, 1000)
        self.assertEqual(result, 7000)
        self.assertEqual(unit.current_hp, 6900)

    def test_adjusted_hp_uses_signed_32_bit_addition(self):
        state, unit = self.make_state()
        unit.current_hp = 0x7FFFFFFF
        self.assertEqual(adjusted_hp(state, unit.name, 1), 1000)

    def test_adjusted_hp_fails_closed_when_minimum_or_current_hp_is_unknown(self):
        state, unit = self.make_state()
        unit.min_hp = None
        with self.assertRaises(ValueError):
            adjusted_hp(state, unit.name, -1)
        unit.min_hp = 0
        unit.current_hp = None
        with self.assertRaises(ValueError):
            adjusted_hp(state, unit.name, -1)


class CriticalCalculationTests(unittest.TestCase):
    def make_state(self):
        state = RuntimeState()
        attacker = UnitState(name="Tianerx")
        attacker.unit_info_name = "Tianerx Optimus"
        attacker.weapon_info_set = "tianerx_optimus"
        attacker.num_weapons = len(OPTIMUS_TIANERX_WEAPONS)
        attacker.pilot_name = "Attacker Pilot"
        resolve_unit_info(attacker)
        state.units[attacker.name] = attacker
        defender = UnitState(name="Defender")
        defender.unit_info_name = "Defender"
        defender.pilot_name = "Defender Pilot"
        resolve_unit_info(defender)
        state.units[defender.name] = defender
        state.pilots[attacker.pilot_name] = PilotState(
            name=attacker.pilot_name,
            ability=PilotAbility(wave_power=20, min_critical=6),
            will_power=100,
        )
        state.pilots[defender.pilot_name] = PilotState(
            name=defender.pilot_name,
            ability=PilotAbility(wave_power=10, min_critical=0),
            will_power=80,
        )
        return state, attacker, defender

    def test_critical_ratio_uses_quartered_effective_wave_delta_and_weapon_field(self):
        state, attacker, defender = self.make_state()
        self.assertEqual(
            critical_ratio_with_weapon(state, attacker.name, defender.name, 4),
            22,
        )

    def test_critical_ratio_caps_at_25_and_floors_at_pilot_min_critical(self):
        state, attacker, defender = self.make_state()
        state.pilots[attacker.pilot_name].ability.wave_power = 1000
        self.assertEqual(
            critical_ratio_with_weapon(state, attacker.name, defender.name, 4),
            25,
        )
        state.pilots[attacker.pilot_name].ability.wave_power = -1000
        state.pilots[attacker.pilot_name].ability.min_critical = 12
        self.assertEqual(
            critical_ratio_with_weapon(state, attacker.name, defender.name, 0),
            12,
        )

    def test_critical_ratio_handles_nil_pilots_as_zero_getters(self):
        state, attacker, defender = self.make_state()
        attacker.pilot_name = None
        defender.pilot_name = None
        self.assertEqual(
            critical_ratio_with_weapon(state, attacker.name, defender.name, 4),
            15,
        )

    def test_roll_critical_uses_zero_based_die_and_strict_greater_than(self):
        state, attacker, defender = self.make_state()
        critical = roll_critical_with_weapon(
            state, attacker.name, defender.name, 4, 21
        )
        not_critical = roll_critical_with_weapon(
            state, attacker.name, defender.name, 4, 22
        )
        self.assertEqual(critical.critical_ratio, 22)
        self.assertTrue(critical.critical)
        self.assertFalse(not_critical.critical)

    def test_critical_inputs_fail_closed_for_unknown_weapon_table_and_die(self):
        state, attacker, defender = self.make_state()
        attacker.weapon_info_set = None
        with self.assertRaises(ValueError):
            critical_ratio_with_weapon(state, attacker.name, defender.name, 0)
        attacker.weapon_info_set = "tianerx_optimus"
        with self.assertRaises(ValueError):
            roll_critical_with_weapon(state, attacker.name, defender.name, 0, 100)



class AttackResultCalculationConsumerTests(unittest.TestCase):
    def make_state(self):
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
        defender.current_hp = 2500
        defender.min_hp = 0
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
        grid = FieldTypeGrid("<test>", 2, 1, (1, 1))
        calculation = calculate_attack_with_weapon(
            state, attacker.name, defender.name, 0, grid
        )
        return state, attacker, defender, calculation

    def test_noncritical_path_selects_normal_channel_and_native_tail_words(self):
        state, attacker, defender, calculation = self.make_state()
        before_hp = defender.current_hp
        before_ammo = attacker.ammo
        result = attack_result_against_unit(
            state, attacker.name, defender.name, calculation, 99
        )
        self.assertFalse(result.critical)
        self.assertTrue(result.hit)
        self.assertEqual(result.damage, calculation.normal_damage)
        self.assertEqual(result.native_word_0x20, calculation.native_word_0x0c)
        self.assertEqual(result.native_word_0x14, calculation.normal_damage)
        self.assertEqual(result.native_word_0x18, calculation.critical_damage)
        self.assertEqual(result.native_word_0x1c, calculation.hit_chance)
        self.assertEqual(result.native_word_0x24, calculation.native_word_0x10)
        self.assertEqual(result.native_word_0x28, calculation.effective_barrier)
        self.assertEqual(result.native_word_0x2c, calculation.weapon_flag_0x3c)
        self.assertEqual(result.hp, adjusted_hp(state, defender.name, -result.damage))
        self.assertEqual(defender.current_hp, before_hp)
        self.assertEqual(attacker.ammo, before_ammo)
        self.assertEqual((result.experience, result.level), (0, 0))

    def test_critical_path_selects_critical_channel_and_selected_raw_word(self):
        state, attacker, defender, calculation = self.make_state()
        result = attack_result_against_unit(
            state, attacker.name, defender.name, calculation, 0
        )
        self.assertTrue(result.critical)
        self.assertEqual(result.damage, calculation.critical_damage)
        self.assertEqual(result.native_word_0x20, calculation.native_word_0x10)
        self.assertEqual(result.native_word_0x24, calculation.native_word_0x10)
        self.assertTrue(result.hit)

    def test_zero_hp_is_marked_destroyed_without_mutating_current_hp(self):
        state, attacker, defender, calculation = self.make_state()
        defender.current_hp = 0
        result = attack_result_against_unit(
            state, attacker.name, defender.name, calculation, 99
        )
        self.assertEqual(result.hp, 0)
        self.assertTrue(result.destroyed)
        self.assertEqual(defender.current_hp, 0)

    def test_mismatched_calculation_and_unknown_hp_fail_closed(self):
        state, attacker, defender, calculation = self.make_state()
        with self.assertRaises(ValueError):
            attack_result_against_unit(
                state, "Different attacker", defender.name, calculation, 99
            )
        defender.current_hp = None
        with self.assertRaises(ValueError):
            attack_result_against_unit(
                state, attacker.name, defender.name, calculation, 99
            )


class AttackResultWithWeaponTests(unittest.TestCase):
    def test_area_attack_result_wrapper_accepts_generic_native_area_weapon(self):
        state = RuntimeState()
        attacker = UnitState(
            name="Legnus",
            unit_info_name="Legnus",
            cell_position=Position(0, 0),
            pilot_name="Attacker Pilot",
        )
        attacker.attack_adjust = 0
        resolve_unit_info(attacker)
        state.units[attacker.name] = attacker
        state.pilots[attacker.pilot_name] = PilotState(
            name=attacker.pilot_name,
            ability=PilotAbility(
                offense_power=115, accuracy=117, wave_power=125,
                min_critical=5, pilot_exp=500,
            ),
            level=11,
            experience=850,
            will_power=100,
            pp_levels=(0,) * 15,
            pp_flags=(1,) * 15,
            unit_name=attacker.name,
        )

        defender = UnitState(
            name="Defender",
            unit_info_name="Inishiard",
            cell_position=Position(1, 0),
            pilot_name="Defender Pilot",
        )
        resolve_unit_info(defender)
        defender.current_hp = 2800
        defender.min_hp = 0
        state.units[defender.name] = defender
        state.pilots[defender.pilot_name] = PilotState(
            name=defender.pilot_name,
            ability=PilotAbility(
                offense_power=80, defense_power=90, accuracy=100,
                dexterity=92, agility=85, wave_power=94,
                initial_will_power=91, min_critical=1, pilot_exp=300,
            ),
            level=8,
            experience=700,
            will_power=91,
            pp_levels=(0,) * 15,
            pp_flags=(1,) * 15,
            unit_name=defender.name,
        )
        grid = FieldTypeGrid("<generic-area-result>", 2, 1, (1, 1))
        before_hp = defender.current_hp
        before_ammo = attacker.ammo

        result = area_attack_result_with_weapon(
            state,
            attacker.name,
            defender.name,
            5,
            grid,
            hit_die_roll=0,
            critical_die_roll=99,
        )

        self.assertTrue(result.hit)
        self.assertIsInstance(result.damage, int)
        self.assertEqual(result.experience, max(10, result.experience))
        self.assertEqual(defender.current_hp, before_hp)
        self.assertEqual(attacker.ammo, before_ammo)
        with self.assertRaisesRegex(ValueError, "not a native area-weapon"):
            area_attack_result_with_weapon(
                state,
                attacker.name,
                defender.name,
                0,
                grid,
                hit_die_roll=0,
                critical_die_roll=99,
            )



    def make_state(self, *, destroyed_target=False):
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
            experience=850,
            will_power=113,
            pp_levels=(2, 1, 2, 0, 1, 1, 0, 0, 0, 2, 0, 0, 1, 0, 0),
            pp_flags=(1,) * 15,
            unit_name=attacker.name,
        )
        defender = UnitState(name="Defender")
        defender.unit_info_name = "Inishiard"
        defender.pilot_name = "Defender Pilot"
        defender.cell_position = Position(1, 0)
        defender.current_hp = 1 if destroyed_target else 2500
        defender.min_hp = 0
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
            experience=700,
            will_power=91,
            pp_levels=(0, 0, 1, 2, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0),
            pp_flags=(1,) * 15,
            unit_name=defender.name,
        )
        grid = FieldTypeGrid("<test>", 2, 1, (1, 1))
        return state, attacker, defender, grid


    def test_positive_counter_weapon_slot_uses_the_unmodified_primary_calculation(self):
        state, attacker, defender, grid = self.make_state()
        baseline = attack_result_with_weapon(
            state,
            attacker.name,
            defender.name,
            0,
            grid,
            hit_die_roll=0,
            critical_die_roll=99,
            counter_weapon=-1,
        )
        with_selected_counter = attack_result_with_weapon(
            state,
            attacker.name,
            defender.name,
            0,
            grid,
            hit_die_roll=0,
            critical_die_roll=99,
            counter_weapon=0,
        )
        self.assertEqual(with_selected_counter, baseline)

    def test_hit_gate_uses_zero_based_die_and_strict_less_than(self):
        calculation = AttackCalculation(
            attacker_unit_name="A",
            defender_unit_name="D",
            weapon_index=0,
            counter_weapon=-1,
            normal_damage=100,
            critical_damage=125,
            hit_chance=10,
            native_word_0x0c=120,
            native_word_0x10=150,
            effective_barrier=20,
            weapon_flag_0x3c=0,
        )
        self.assertTrue(roll_attack_hit(calculation, 9).hit)
        self.assertFalse(roll_attack_hit(calculation, 10).hit)
        self.assertFalse(roll_attack_hit(calculation, 99).hit)

    def test_miss_returns_zero_top_level_fields_and_preserves_calculation_words(self):
        state, attacker, defender, grid = self.make_state()
        before_hp = defender.current_hp
        before_ammo = attacker.ammo
        result = attack_result_with_weapon(
            state, attacker.name, defender.name, 0, grid,
            hit_die_roll=99,
        )
        self.assertFalse(result.hit)
        self.assertFalse(result.critical)
        self.assertFalse(result.destroyed)
        self.assertEqual((result.damage, result.hp, result.experience, result.level), (0, 0, 0, 0))
        self.assertIsNotNone(result.native_word_0x14)
        self.assertEqual(defender.current_hp, before_hp)
        self.assertEqual(attacker.ammo, before_ammo)

    def test_hit_awards_reduced_experience_for_surviving_target_and_projects_level(self):
        state, attacker, defender, grid = self.make_state()
        before_exp = state.pilots[attacker.pilot_name].experience
        before_level = state.pilots[attacker.pilot_name].level
        result = attack_result_with_weapon(
            state, attacker.name, defender.name, 0, grid,
            hit_die_roll=0, critical_die_roll=99,
        )
        # defenderLevel 8 < attackerLevel 11:
        # (Unit.unitExp 263 + Pilot.pilotExp 300) / (1 + 11 - 8) = 140;
        # surviving target awards trunc(140/5) = 28.
        self.assertTrue(result.hit)
        self.assertFalse(result.destroyed)
        self.assertEqual(result.experience, 28)
        # PP6 is inactive in this fixture; 850 + 28 is below 1,000 EXP.
        self.assertEqual(result.level, 11)
        self.assertEqual(state.pilots[attacker.pilot_name].experience, before_exp)
        self.assertEqual(state.pilots[attacker.pilot_name].level, before_level)
        self.assertEqual(defender.current_hp, 2500)

    def test_destroyed_target_awards_full_experience(self):
        state, attacker, defender, grid = self.make_state(destroyed_target=True)
        result = attack_result_with_weapon(
            state, attacker.name, defender.name, 0, grid,
            hit_die_roll=0, critical_die_roll=99,
        )
        self.assertTrue(result.destroyed)
        self.assertEqual(result.experience, 140)

    def test_higher_level_target_uses_native_positive_level_difference_branch(self):
        state, attacker, defender, _grid = self.make_state()
        state.pilots[defender.pilot_name].level = 14
        # diff = +3; raw EXP = 263 + ((3 + 2) * 300) / 3 = 763;
        # a surviving target divides that by 5, truncated to 152.
        dummy = AttackResult(hit=True, destroyed=False)
        award = calculate_attack_experience_award(
            state, attacker.name, defender.name, dummy
        )
        self.assertEqual(award.raw_experience, 763)
        self.assertEqual(award.awarded_experience, 152)

    def test_level_after_experience_uses_pp6_and_thousand_point_threshold(self):
        state, attacker, _defender, _grid = self.make_state()
        pilot = state.pilots[attacker.pilot_name]
        # PP6 is inactive: 850 + 28 = 878, so no level is gained.
        self.assertEqual(pilot_level_after_experience(state, pilot.name, 28), 11)
        # 50,000 EXP advances by 50 levels at a 1,000 EXP threshold.
        self.assertEqual(pilot_level_after_experience(state, pilot.name, 50000), 61)
        # PP6=2 adds half again per level: 100,000 -> 200,000 adjusted EXP.
        levels = list(pilot.pp_levels)
        levels[6] = 2
        pilot.pp_levels = tuple(levels)
        self.assertEqual(pilot_level_after_experience(state, pilot.name, 100000), 100)
        self.assertEqual((pilot.level, pilot.experience), (11, 850))

    def test_nil_pilot_experience_helpers_follow_objective_c_nil(self):
        state, _attacker, defender, _grid = self.make_state()
        self.assertEqual(pilot_level_after_experience(state, None, 25), 0)
        defender.pilot_name = None
        dummy = AttackResult(hit=True, destroyed=False)
        award = calculate_attack_experience_award(
            state, "Tianerx Optimus", defender.name, dummy
        )
        self.assertEqual(award.defender_pilot_exp, 0)
        self.assertEqual(award.defender_level, 0)

    def test_unknown_pilot_experience_and_bad_rolls_fail_closed(self):
        state, attacker, defender, _grid = self.make_state()
        state.pilots[attacker.pilot_name].experience = None
        with self.assertRaises(ValueError):
            pilot_level_after_experience(
                state, attacker.pilot_name, 20
            )
        dummy_calc = AttackCalculation(
            attacker_unit_name=attacker.name,
            defender_unit_name=defender.name,
            weapon_index=0,
            counter_weapon=-1,
            normal_damage=1,
            critical_damage=1,
            hit_chance=95,
            native_word_0x0c=1,
            native_word_0x10=1,
            effective_barrier=0,
            weapon_flag_0x3c=0,
        )
        with self.assertRaises(ValueError):
            roll_attack_hit(dummy_calc, 100)



class ApplyAttackResultMutationTests(unittest.TestCase):
    def make_state(self):
        state, attacker, defender, _grid = AttackResultWithWeaponTests().make_state()
        attacker_info_pilot = state.pilots[attacker.pilot_name]
        attacker_info_pilot.template_name = "Tiana"
        attacker_info_pilot.pilot_id = 0
        defender_info_pilot = state.pilots[defender.pilot_name]
        defender_info_pilot.template_name = "Luke"
        defender_info_pilot.pilot_id = 1
        attacker_info_pilot.unit_name = attacker.name
        defender_info_pilot.unit_name = defender.name
        return state, attacker, defender, attacker_info_pilot

    def test_battle_mutator_applies_live_hp_pp6_experience_level_and_full_refill(self):
        state, attacker, defender, pilot = self.make_state()
        pilot.level = 11
        pilot.experience = 980
        levels = list(pilot.pp_levels)
        levels[6] = 1
        pilot.pp_levels = tuple(levels)
        attacker.current_hp = calculate_max_hp(state, attacker.name)
        attacker.current_energy = calculate_max_energy(state, attacker.name)
        defender.current_hp = 2500
        result = AttackResult(
            damage=100, hp=1, experience=28, level=11,
            hit=True, critical=False, destroyed=False,
        )

        application = apply_attack_result(
            state, attacker.name, defender.name, result
        )

        # PP6=1 scales 28 to 42; 980+42 crosses 1,000, leaving 22 EXP.
        self.assertEqual(result.experience, 42)
        self.assertEqual(result.level, 12)
        self.assertEqual(pilot.experience, 22)
        self.assertEqual(pilot.level, 12)
        self.assertEqual(application.defender_hp_after, 2400)
        self.assertEqual(defender.current_hp, 2400)
        self.assertEqual(pilot.pp_levels[6], pilot_pp_level(0, 6, 12))
        self.assertEqual(attacker.current_hp, calculate_max_hp(state, attacker.name))
        self.assertEqual(attacker.current_energy, calculate_max_energy(state, attacker.name))
        self.assertFalse(application.pilot_levelled_up is False)

    def test_battle_mutator_only_refills_resources_that_were_full_before_levelup(self):
        state, attacker, defender, pilot = self.make_state()
        pilot.level = 11
        pilot.experience = 980
        hp_before = calculate_max_hp(state, attacker.name) - 1
        energy_before = calculate_max_energy(state, attacker.name) - 1
        attacker.current_hp = hp_before
        attacker.current_energy = energy_before
        result = AttackResult(
            damage=0, hp=2500, experience=28, level=11,
            hit=True, critical=False, destroyed=False,
        )
        apply_attack_result(state, attacker.name, defender.name, result)
        # Non-full resources are preserved as absolute values; only their
        # maxima increase with the Pilot level.
        self.assertEqual(attacker.current_hp, hp_before)
        self.assertEqual(attacker.current_energy, energy_before)
        self.assertGreater(calculate_max_hp(state, attacker.name), hp_before)
        self.assertGreater(calculate_max_energy(state, attacker.name), energy_before)

    def test_pilot_add_experience_calls_set_level_at_99_cap_and_returns_99(self):
        state, attacker, defender, pilot = self.make_state()
        pilot.level = 99
        pilot.experience = 980
        levels = list(pilot.pp_levels)
        levels[6] = 1
        pilot.pp_levels = tuple(levels)
        attacker.current_hp = calculate_max_hp(state, attacker.name)
        attacker.current_energy = calculate_max_energy(state, attacker.name)
        result = AttackResult(
            damage=0, hp=2500, experience=28, level=99,
            hit=True, critical=False, destroyed=False,
        )

        application = apply_attack_result(
            state, attacker.name, defender.name, result
        )

        # PP6=1 -> 42 EXP; 980+42 >= 1000 invokes setLevel even though
        # the proposed level 100 is capped to 99. Native addExperience:
        # returns the actual (capped) level, not zero.
        self.assertEqual(result.experience, 42)
        self.assertEqual(result.level, 99)
        self.assertEqual(pilot.level, 99)
        self.assertEqual(pilot.experience, 22)
        self.assertFalse(application.pilot_levelled_up)

    def test_destroyed_target_increments_attacker_kill_count(self):
        state, attacker, defender, pilot = self.make_state()
        pilot.level = 11
        pilot.experience = 100
        defender.current_hp = 1
        result = AttackResult(
            damage=5000, hp=0, experience=10, level=11,
            hit=True, critical=False, destroyed=True,
        )
        apply_attack_result(state, attacker.name, defender.name, result)
        self.assertEqual(defender.current_hp, 0)
        self.assertEqual(pilot.kill_count, 1)
        self.assertEqual(result.level, 0)

    def test_nil_attacker_pilot_leaves_experience_word_and_skips_kill_count(self):
        state, attacker, defender, _pilot = self.make_state()
        attacker.pilot_name = None
        result = AttackResult(
            damage=100, hp=99, experience=55, level=11,
            hit=True, critical=False, destroyed=True,
        )
        apply_attack_result(state, attacker.name, defender.name, result)
        self.assertEqual(defender.current_hp, 2400)
        self.assertEqual(result.experience, 55)
        self.assertEqual(result.level, 0)

    def test_missing_current_hp_or_unknown_pilot_fails_before_mutation(self):
        state, attacker, defender, pilot = self.make_state()
        result = AttackResult(
            damage=100, hp=1, experience=30, level=11,
            hit=True, critical=False, destroyed=False,
        )
        defender.current_hp = None
        with self.assertRaises(ValueError):
            apply_attack_result(state, attacker.name, defender.name, result)
        defender.current_hp = 2500
        attacker.pilot_name = "Missing Pilot"
        before = (defender.current_hp, result.experience, result.level)
        with self.assertRaises(ValueError):
            apply_attack_result(state, attacker.name, defender.name, result)
        self.assertEqual(
            (defender.current_hp, result.experience, result.level), before
        )


class BattleSceneResultsApplicationTests(unittest.TestCase):
    def make_state(self):
        state, attacker, defender, _grid = AttackResultWithWeaponTests().make_state()
        attacker_pilot = state.pilots[attacker.pilot_name]
        attacker_pilot.template_name = "Tiana"
        attacker_pilot.pilot_id = 0
        defender_pilot = state.pilots[defender.pilot_name]
        defender_pilot.template_name = "Luke"
        defender_pilot.pilot_id = 1
        attacker.current_hp = 2500
        attacker.min_hp = 0
        attacker.current_energy = calculate_max_energy(state, attacker.name)
        state.stage.battle = BattleState(
            attack_unit=attacker.name,
            opponent_unit=defender.name,
            attack_result=AttackResult(
                damage=100, hp=1, experience=0, level=11,
                hit=True, critical=False, destroyed=False,
            ),
            counter_result=AttackResult(
                damage=-1, hp=0, experience=0, level=0,
                hit=False, critical=False, destroyed=False,
            ),
        )
        return state, attacker, defender

    def test_scene_finished_applies_primary_result_and_skips_negative_counter_sentinel(self):
        state, attacker, opponent = self.make_state()

        applied = apply_battle_scene_results(state)

        self.assertFalse(applied.opponent_countered)
        self.assertIsNone(applied.counter_application)
        self.assertEqual(opponent.current_hp, 2400)
        self.assertEqual(attacker.current_hp, 2500)
        self.assertEqual(state.pilots[attacker.pilot_name].experience, 850)

    def test_scene_finished_applies_counter_result_in_reverse_unit_order(self):
        state, attacker, opponent = self.make_state()
        state.stage.battle.counter_result = AttackResult(
            damage=25, hp=1, experience=0, level=8,
            hit=True, critical=False, destroyed=False,
        )

        applied = apply_battle_scene_results(state)

        self.assertTrue(applied.opponent_countered)
        self.assertIsNotNone(applied.counter_application)
        self.assertEqual(applied.counter_application.attacker_unit_name, opponent.name)
        self.assertEqual(applied.counter_application.defender_unit_name, attacker.name)
        self.assertEqual(opponent.current_hp, 2400)
        self.assertEqual(attacker.current_hp, 2475)

    def test_zero_damage_counter_result_still_takes_native_counter_branch(self):
        state, attacker, opponent = self.make_state()
        state.stage.battle.counter_result = AttackResult(
            damage=0, hp=attacker.current_hp, experience=0, level=8,
            hit=False, critical=False, destroyed=False,
        )

        applied = apply_battle_scene_results(state)

        self.assertTrue(applied.opponent_countered)
        self.assertIsNotNone(applied.counter_application)
        self.assertEqual(attacker.current_hp, 2500)

    def test_unknown_counter_result_word_fails_before_primary_mutation(self):
        state, _attacker, opponent = self.make_state()
        state.stage.battle.counter_result.damage = None
        before_hp = opponent.current_hp

        with self.assertRaises(ValueError):
            apply_battle_scene_results(state)

        self.assertEqual(opponent.current_hp, before_hp)


if __name__ == "__main__":
    unittest.main()
