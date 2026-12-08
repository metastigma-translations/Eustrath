from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import patch

from tools.ai_expectation import (
    NativeBattleExpectation,
    try_activate_pp_for_better_expectation,
    evaluate_native_defensive_pp_sequence,
    native_unit_is_enemy,
    native_weapon_for_attack,
    evaluate_native_battle_expectation_of_unit,
    evaluate_native_map_battle_expectation,
)
from tools.runtime_state import PilotState, Position, RuntimeState, UnitState
from tools.pilot_info import resolve_pilot_info
from tools.unit_movement_stats import resolve_unit_info


class NativeAIPPExpectationTests(unittest.TestCase):
    def make_state(self, *, will_power: int = 150, ability_index: int = 9):
        state = RuntimeState()
        unit = UnitState(
            name="Legnus",
            unit_info_name="Legnus",
            pilot_name="Tiana",
            cell_position=Position(4, 4),
            current_hp=1000,
            current_energy=100,
            min_hp=0,
            move_pattern=1,
        )
        resolve_unit_info(unit)
        pilot = PilotState(
            name="Tiana",
            level=20,
            experience=0,
            will_power=will_power,
            unit_name=unit.name,
            faction=0,
            pp_flags=(0,) * 15,
            temp_pp_flags=(0,) * 15,
        )
        resolve_pilot_info(pilot)
        levels = [0] * 15
        levels[ability_index] = 2
        pilot.pp_levels = tuple(levels)
        pilot.pp_flags = (0,) * 15
        pilot.temp_pp_flags = (0,) * 15
        unit.map_name = "Stage01"
        state.units[unit.name] = unit
        state.pilots[pilot.name] = pilot
        state.stage.active_unit = unit.name
        state.stage.map_units[:] = [unit.name]
        return state, unit, pilot

    def test_strictly_better_expectation_cancels_probe_then_activates_real_pp(self):
        state, unit, pilot = self.make_state()
        baseline = NativeBattleExpectation(
            4.0,
            bytes.fromhex("0102030405060708090a0b0c0d0e0f1011121314"),
        )
        candidate = NativeBattleExpectation(
            6.5,
            bytes.fromhex("14131211100f0e0d0c0b0a090807060504030201"),
        )
        will_before = pilot.will_power
        observed = []

        def evaluate(candidate_state, active_name):
            self.assertEqual(active_name, unit.name)
            p = candidate_state.pilots[pilot.name]
            self.assertEqual(p.pp_flags[9], 1)
            self.assertEqual(p.temp_pp_flags[9], 1)
            self.assertEqual(p.will_power, will_before)
            observed.append(NativeBattleExpectation.from_native_bytes(
                candidate.to_native_bytes()
            ))
            return candidate

        report = try_activate_pp_for_better_expectation(
            state, unit.name, 9, 110, baseline, evaluate
        )

        self.assertTrue(report.can_use_pp)
        self.assertTrue(report.will_gate_passed)
        self.assertTrue(report.temporary_activation_succeeded)
        self.assertTrue(report.temporary_activation_cancelled)
        self.assertTrue(report.expectation_improved)
        self.assertTrue(report.activated)
        self.assertEqual(report.candidate_expectation, candidate)
        self.assertEqual(observed, [candidate])
        self.assertEqual(pilot.pp_flags[9], 1, "real activatePP leaves ordinary PP flag active")
        self.assertEqual(pilot.temp_pp_flags[9], 0, "temporary PP marker is cleared")
        self.assertEqual(pilot.will_power, will_before - 2)
        self.assertEqual(
            report.candidate_expectation.to_native_bytes(),
            candidate.to_native_bytes(),
            "the full 28-byte expectation result is retained",
        )
        event_types = [event["type"] for event in state.scene_events]
        self.assertLess(
            event_types.index("pilot_temp_pp_activated"),
            event_types.index("ai_pp_expectation_temporary_state_cancelled"),
        )
        self.assertLess(
            event_types.index("ai_pp_expectation_temporary_state_cancelled"),
            event_types.index("pilot_pp_activated"),
        )

    def test_equal_or_worse_expectation_cancels_probe_without_real_activation(self):
        state, unit, pilot = self.make_state()
        baseline = NativeBattleExpectation(8.0, b"a" * 20)
        candidate = NativeBattleExpectation(8.0, b"b" * 20)
        flags_before = pilot.pp_flags
        will_before = pilot.will_power

        report = try_activate_pp_for_better_expectation(
            state, unit.name, 9, 110, baseline,
            lambda _state, _unit: candidate,
        )

        self.assertTrue(report.temporary_activation_cancelled)
        self.assertFalse(report.expectation_improved)
        self.assertFalse(report.activated)
        self.assertEqual(pilot.pp_flags, flags_before)
        self.assertEqual(pilot.temp_pp_flags, (0,) * 15)
        self.assertEqual(pilot.will_power, will_before)

    def test_will_requirement_is_strictly_greater_than_minimum(self):
        state, unit, pilot = self.make_state(will_power=110)
        called = []

        report = try_activate_pp_for_better_expectation(
            state, unit.name, 9, 110, NativeBattleExpectation(1.0),
            lambda *_: called.append(True) or NativeBattleExpectation(2.0),
        )

        self.assertTrue(report.can_use_pp)
        self.assertFalse(report.will_gate_passed)
        self.assertFalse(report.temporary_activation_succeeded)
        self.assertEqual(called, [])
        self.assertEqual(pilot.pp_flags[9], 0)
        self.assertEqual(pilot.temp_pp_flags[9], 0)

    def test_used_pp_slot_skips_expectation_without_evaluator_call(self):
        state, unit, pilot = self.make_state()
        flags = list(pilot.pp_flags)
        flags[9] = 1
        pilot.pp_flags = tuple(flags)
        called = []

        report = try_activate_pp_for_better_expectation(
            state, unit.name, 9, 110, NativeBattleExpectation(1.0),
            lambda *_: called.append(True) or NativeBattleExpectation(2.0),
        )

        self.assertFalse(report.can_use_pp)
        self.assertFalse(report.temporary_activation_succeeded)
        self.assertEqual(called, [])
        self.assertEqual(pilot.pp_flags[9], 1)
        self.assertEqual(pilot.temp_pp_flags[9], 0)

    def test_evaluator_exception_still_cancels_temporary_activation(self):
        state, unit, pilot = self.make_state()
        flags_before = pilot.pp_flags
        will_before = pilot.will_power

        def fail(_state, _unit):
            self.assertEqual(pilot.pp_flags[9], 1)
            self.assertEqual(pilot.temp_pp_flags[9], 1)
            raise RuntimeError("expectation scorer unavailable")

        with self.assertRaisesRegex(RuntimeError, "scorer unavailable"):
            try_activate_pp_for_better_expectation(
                state, unit.name, 9, 110, NativeBattleExpectation(1.0), fail
            )

        self.assertEqual(pilot.pp_flags, flags_before)
        self.assertEqual(pilot.temp_pp_flags, (0,) * 15)
        self.assertEqual(pilot.will_power, will_before)

    def test_unpiloted_unit_returns_no_without_running_expectation(self):
        state, unit, _pilot = self.make_state()
        unit.pilot_name = None
        called = []

        report = try_activate_pp_for_better_expectation(
            state, unit.name, 9, 110, NativeBattleExpectation(1.0),
            lambda *_: called.append(True) or NativeBattleExpectation(2.0),
        )

        self.assertIsNone(report.pilot_name)
        self.assertFalse(report.can_use_pp)
        self.assertEqual(called, [])


class NativeBattleExpectationLayoutTests(unittest.TestCase):
    def test_native_struct_round_trips_double_and_all_20_opaque_bytes(self):
        raw = bytes.fromhex(
            "0000000000001440"  # binary64 5.0
            "00112233445566778899aabbccddeeff10203040"
        )

        value = NativeBattleExpectation.from_native_bytes(raw)

        self.assertEqual(value.score, 5.0)
        self.assertEqual(value.opaque_tail, raw[8:])
        self.assertEqual(value.to_native_bytes(), raw)

    def test_rejects_wrong_native_struct_size(self):
        for raw in (b"", bytes(24), bytes(27), bytes(29)):
            with self.subTest(length=len(raw)):
                with self.assertRaisesRegex(ValueError, "28 bytes"):
                    NativeBattleExpectation.from_native_bytes(raw)


class NativeDefensivePPSequenceTests(unittest.TestCase):
    def make_state(self, *, will_power: int = 150, ability_index: int = 9):
        state = RuntimeState()
        unit = UnitState(
            name="Legnus",
            unit_info_name="Legnus",
            pilot_name="Tiana",
            cell_position=Position(4, 4),
            current_hp=1000,
            current_energy=100,
            min_hp=0,
            move_pattern=1,
        )
        resolve_unit_info(unit)
        pilot = PilotState(
            name="Tiana",
            level=20,
            experience=0,
            will_power=will_power,
            unit_name=unit.name,
            faction=0,
            pp_flags=(0,) * 15,
            temp_pp_flags=(0,) * 15,
        )
        resolve_pilot_info(pilot)
        levels = [0] * 15
        for index in (9, 10, 12):
            levels[index] = 2
        pilot.pp_levels = tuple(levels)
        pilot.pp_flags = (0,) * 15
        pilot.temp_pp_flags = (0,) * 15
        unit.map_name = "Stage01"
        state.units[unit.name] = unit
        state.pilots[pilot.name] = pilot
        state.stage.active_unit = unit.name
        state.stage.map_units[:] = [unit.name]
        return state, unit, pilot

    def test_pp9_success_short_circuits_pp10_and_pp12(self):
        state, unit, pilot = self.make_state()
        baseline = NativeBattleExpectation(4.0)
        seen = []

        def evaluate(candidate_state, _unit):
            flags = candidate_state.pilots[pilot.name].temp_pp_flags
            active = tuple(i for i, flag in enumerate(flags) if flag)
            seen.append(active)
            return NativeBattleExpectation(5.0 if active == (9,) else 0.0)

        report = evaluate_native_defensive_pp_sequence(
            state, unit.name, baseline, evaluate
        )

        self.assertEqual(tuple(a.ability_index for a in report.attempts), (9,))
        self.assertEqual(report.activated_indices, (9,))
        self.assertEqual(report.final_expectation.score, 5.0)
        self.assertEqual(seen, [(9,)])
        self.assertEqual(pilot.pp_flags[9], 1)
        self.assertEqual(pilot.pp_flags[10], 0)
        self.assertEqual(pilot.pp_flags[12], 0)
        self.assertEqual(pilot.temp_pp_flags, (0,) * 15)

    def test_pp10_improvement_becomes_baseline_for_following_pp12_probe(self):
        state, unit, pilot = self.make_state(will_power=150)
        baseline = NativeBattleExpectation(4.0)
        seen = []

        def evaluate(candidate_state, _unit):
            p = candidate_state.pilots[pilot.name]
            active = tuple(i for i, flag in enumerate(p.temp_pp_flags) if flag)
            seen.append((active, tuple(i for i, flag in enumerate(p.pp_flags) if flag)))
            if active == (9,):
                return NativeBattleExpectation(3.0)
            if active == (10,):
                return NativeBattleExpectation(6.0)
            if active == (12,):
                return NativeBattleExpectation(5.5)
            self.fail(f"unexpected temporary PP state: {active}")

        report = evaluate_native_defensive_pp_sequence(
            state, unit.name, baseline, evaluate
        )

        self.assertEqual(tuple(a.ability_index for a in report.attempts), (9, 10, 12))
        self.assertEqual(report.activated_indices, (10,))
        self.assertEqual(report.final_expectation.score, 6.0)
        self.assertEqual(
            seen,
            [
                ((9,), (9,)),
                ((10,), (10,)),
                ((12,), (10, 12)),
            ],
        )
        self.assertEqual(pilot.pp_flags[9], 0)
        self.assertEqual(pilot.pp_flags[10], 1)
        self.assertEqual(pilot.pp_flags[12], 0)
        self.assertEqual(pilot.temp_pp_flags, (0,) * 15)

    def test_pp12_can_improve_after_pp9_and_pp10_do_not(self):
        state, unit, pilot = self.make_state(will_power=160)
        baseline = NativeBattleExpectation(4.0)

        def evaluate(candidate_state, _unit):
            temp_flags = candidate_state.pilots[pilot.name].temp_pp_flags
            active = next(i for i, flag in enumerate(temp_flags) if flag)
            return NativeBattleExpectation({
                9: 2.0,
                10: 3.0,
                12: 7.0,
            }[active])

        report = evaluate_native_defensive_pp_sequence(
            state, unit.name, baseline, evaluate
        )

        self.assertEqual(tuple(a.ability_index for a in report.attempts), (9, 10, 12))
        self.assertEqual(report.activated_indices, (12,))
        self.assertEqual(report.final_expectation.score, 7.0)
        self.assertEqual(pilot.pp_flags[12], 1)
        self.assertEqual(pilot.pp_flags[9], 0)
        self.assertEqual(pilot.pp_flags[10], 0)
        self.assertEqual(pilot.temp_pp_flags, (0,) * 15)

    def test_pp12_uses_strict_will_threshold_125(self):
        state, unit, pilot = self.make_state(will_power=125)
        baseline = NativeBattleExpectation(4.0)

        report = evaluate_native_defensive_pp_sequence(
            state, unit.name, baseline,
            lambda *_: NativeBattleExpectation(3.0),
        )

        self.assertEqual(tuple(a.ability_index for a in report.attempts), (9, 10, 12))
        self.assertFalse(report.attempts[2].will_gate_passed)
        self.assertEqual(report.activated_indices, ())
        self.assertEqual(pilot.pp_flags, (0,) * 15)
        self.assertEqual(pilot.temp_pp_flags, (0,) * 15)


class NativeMapBattleExpectationLeafTests(unittest.TestCase):
    def make_pair(self, *, attack_type=0):
        state = RuntimeState()
        active = UnitState(
            name="Active", cell_position=Position(1, 1),
            current_hp=100, current_energy=100, attack_type=attack_type,
            num_weapons=3, pilot_name="OwnPilot",
        )
        target = UnitState(
            name="Target", cell_position=Position(4, 1),
            current_hp=50, current_energy=100, attack_type=0,
            num_weapons=3, pilot_name="EnemyPilot",
        )
        state.units[active.name] = active
        state.units[target.name] = target
        state.pilots["OwnPilot"] = PilotState(name="OwnPilot", faction=0)
        state.pilots["EnemyPilot"] = PilotState(name="EnemyPilot", faction=1)
        state.stage.live_units[:] = ["Active", "Target"]
        from tools.validate_maps import FieldTypeGrid
        grid = FieldTypeGrid(path="test.fd", width=8, height=8, field_types=(0,) * 64)
        return state, active, target, grid

    def test_native_enemy_predicate_uses_pilot_faction_not_unit_flags(self):
        state, active, target, _grid = self.make_pair()
        active.player_controlled = False
        target.player_controlled = False
        self.assertTrue(native_unit_is_enemy(state, active.name, target.name))
        state.pilots["EnemyPilot"].faction = 0
        self.assertFalse(native_unit_is_enemy(state, active.name, target.name))
        target.pilot_name = None
        self.assertTrue(native_unit_is_enemy(state, active.name, target.name))
        active.pilot_name = None
        self.assertFalse(native_unit_is_enemy(state, active.name, target.name))

    def test_weapon_selector_skips_area_entries_and_applies_good_accuracy_gate(self):
        state, active, target, grid = self.make_pair()
        calculations = {
            0: SimpleNamespace(normal_damage=20, hit_chance=35),
            1: SimpleNamespace(normal_damage=100, hit_chance=100),
            2: SimpleNamespace(normal_damage=25, hit_chance=90),
        }
        energy = {0: 20, 2: 15}
        with (
            patch("tools.ai_expectation.unit_is_weapon_available", return_value=True),
            patch("tools.ai_expectation.unit_is_area_weapon",
                  side_effect=lambda _s, _u, i: SimpleNamespace(is_area_weapon=i == 1)),
            patch("tools.ai_expectation.calculate_attack_with_weapon",
                  side_effect=lambda _s, _u, _t, i, _g: calculations[i]) as calc,
            patch("tools.ai_expectation.weapon_info_against_unit",
                  side_effect=lambda _s, _u, _t, i: SimpleNamespace(energy_consumption=energy[i])),
        ):
            report = native_weapon_for_attack(
                state, active.name, target.name, grid, moved=False, is_counter=False
            )
        self.assertEqual(report.weapon_index, 2)
        self.assertEqual((report.normal_damage, report.hit_chance), (25, 90))
        self.assertEqual([call.args[3] for call in calc.call_args_list], [0, 2])

    def test_weapon_selector_lethal_choice_uses_excellent_accuracy_and_lower_energy(self):
        state, active, target, grid = self.make_pair()
        calculations = {
            0: SimpleNamespace(normal_damage=20, hit_chance=98),
            1: SimpleNamespace(normal_damage=60, hit_chance=95),
            2: SimpleNamespace(normal_damage=60, hit_chance=92),
        }
        energy = {0: 20, 1: 10, 2: 5}
        with (
            patch("tools.ai_expectation.unit_is_weapon_available", return_value=True),
            patch("tools.ai_expectation.unit_is_area_weapon",
                  return_value=SimpleNamespace(is_area_weapon=False)),
            patch("tools.ai_expectation.calculate_attack_with_weapon",
                  side_effect=lambda _s, _u, _t, i, _g: calculations[i]),
            patch("tools.ai_expectation.weapon_info_against_unit",
                  side_effect=lambda _s, _u, _t, i: SimpleNamespace(energy_consumption=energy[i])),
        ):
            report = native_weapon_for_attack(
                state, active.name, target.name, grid, moved=False, is_counter=False
            )
        self.assertEqual(report.weapon_index, 1)

    def test_weapon_selector_prefers_accuracy_above_good_after_good_choice(self):
        state, active, target, grid = self.make_pair()
        calculations = {
            0: SimpleNamespace(normal_damage=35, hit_chance=95),
            1: SimpleNamespace(normal_damage=10, hit_chance=96),
            2: SimpleNamespace(normal_damage=40, hit_chance=89),
        }
        energy = {0: 20, 1: 30, 2: 10}
        with (
            patch("tools.ai_expectation.unit_is_weapon_available", return_value=True),
            patch("tools.ai_expectation.unit_is_area_weapon",
                  return_value=SimpleNamespace(is_area_weapon=False)),
            patch("tools.ai_expectation.calculate_attack_with_weapon",
                  side_effect=lambda _s, _u, _t, i, _g: calculations[i]),
            patch("tools.ai_expectation.weapon_info_against_unit",
                  side_effect=lambda _s, _u, _t, i: SimpleNamespace(energy_consumption=energy[i])),
        ):
            report = native_weapon_for_attack(
                state, active.name, target.name, grid, moved=False, is_counter=False
            )
        self.assertEqual(report.weapon_index, 0)

    def test_weapon_selector_nonlethal_damage_gain_needs_good_accuracy_or_hit_gain(self):
        state, active, target, grid = self.make_pair()
        calculations = {
            0: SimpleNamespace(normal_damage=20, hit_chance=95),
            1: SimpleNamespace(normal_damage=35, hit_chance=90),
            2: SimpleNamespace(normal_damage=40, hit_chance=89),
        }
        energy = {0: 20, 1: 10, 2: 5}
        with (
            patch("tools.ai_expectation.unit_is_weapon_available", return_value=True),
            patch("tools.ai_expectation.unit_is_area_weapon",
                  return_value=SimpleNamespace(is_area_weapon=False)),
            patch("tools.ai_expectation.calculate_attack_with_weapon",
                  side_effect=lambda _s, _u, _t, i, _g: calculations[i]),
            patch("tools.ai_expectation.weapon_info_against_unit",
                  side_effect=lambda _s, _u, _t, i: SimpleNamespace(energy_consumption=energy[i])),
        ):
            report = native_weapon_for_attack(
                state, active.name, target.name, grid, moved=False, is_counter=False
            )
        self.assertEqual(report.weapon_index, 1)

    def test_per_unit_expectation_combines_attack_and_counter_and_restores_position(self):
        state, active, _target, grid = self.make_pair(attack_type=3)
        ally = UnitState(name="Ally", cell_position=Position(2, 1), pilot_name="AllyPilot")
        enemy2 = UnitState(name="Enemy2", cell_position=Position(5, 1), pilot_name="Enemy2Pilot")
        state.units[ally.name] = ally
        state.units[enemy2.name] = enemy2
        state.pilots["AllyPilot"] = PilotState(name="AllyPilot", faction=0)
        state.pilots["Enemy2Pilot"] = PilotState(name="Enemy2Pilot", faction=2)
        state.stage.live_units[:] = ["Active", "Ally", "Target", "Enemy2"]

        def choose(_state, attacker, defender, _grid, *, moved, is_counter):
            self.assertEqual(moved, attacker == "Active")
            self.assertEqual(is_counter, attacker != "Active")
            index = 1 if attacker == "Target" else (2 if attacker == "Enemy2" else 0)
            return SimpleNamespace(weapon_index=index)

        def score(_state, attacker, defender, _index, _grid, *, is_counter):
            values = {
                ("Target", "Active"): 20.0,
                ("Active", "Target"): 100.0,
                ("Enemy2", "Active"): 10.0,
                ("Active", "Enemy2"): 60.0,
            }
            return SimpleNamespace(score=values[(attacker, defender)])

        with (
            patch("tools.ai_expectation.native_weapon_for_attack", side_effect=choose),
            patch("tools.ai_expectation.attack_expectation_with_weapon", side_effect=score),
        ):
            report = evaluate_native_battle_expectation_of_unit(
                state, "Active", Position(3, 3), True, grid
            )
        self.assertEqual(report.expectation.score, 98.0)
        self.assertEqual(report.opponent_unit_name, "Target")
        self.assertEqual(report.selected_weapon_index, 0)
        self.assertEqual(report.opponent_weapon_index, 1)
        self.assertEqual(active.cell_position, Position(1, 1))

    def test_per_unit_expectation_keeps_first_equal_target_and_defaults_without_enemy(self):
        state, active, _target, grid = self.make_pair(attack_type=0)
        second = UnitState(name="Second", cell_position=Position(6, 1), pilot_name="SecondPilot")
        state.units[second.name] = second
        state.pilots["SecondPilot"] = PilotState(name="SecondPilot", faction=2)
        state.stage.live_units[:] = ["Active", "Target", "Second"]
        with (
            patch("tools.ai_expectation.native_weapon_for_attack",
                  return_value=SimpleNamespace(weapon_index=0)),
            patch("tools.ai_expectation.attack_expectation_with_weapon",
                  return_value=SimpleNamespace(score=12.0)),
        ):
            report = evaluate_native_battle_expectation_of_unit(
                state, "Active", Position(2, 2), True, grid
            )
        self.assertEqual(report.opponent_unit_name, "Target")
        self.assertEqual(report.expectation.score, 12.0)
        self.assertEqual(active.cell_position, Position(1, 1))

        state.stage.live_units[:] = ["Active"]
        empty = evaluate_native_battle_expectation_of_unit(
            state, "Active", Position(2, 2), True, grid
        )
        self.assertEqual(empty.expectation.score, 0.0)
        self.assertEqual(empty.selected_weapon_index, -1)
        self.assertIsNone(empty.opponent_unit_name)
        self.assertEqual(active.cell_position, Position(1, 1))

    def test_per_unit_expectation_skips_enemy_when_neither_side_has_a_weapon(self):
        state, active, _target, grid = self.make_pair(attack_type=3)
        with patch(
            "tools.ai_expectation.native_weapon_for_attack",
            return_value=SimpleNamespace(weapon_index=-1),
        ), patch("tools.ai_expectation.attack_expectation_with_weapon") as score:
            report = evaluate_native_battle_expectation_of_unit(
                state, "Active", Position(2, 2), False, grid
            )
        score.assert_not_called()
        self.assertEqual(report.expectation.score, 0.0)
        self.assertIsNone(report.opponent_unit_name)
        self.assertEqual(report.selected_weapon_index, -1)
        self.assertEqual(report.opponent_weapon_index, -1)
        self.assertEqual(active.cell_position, Position(1, 1))

    def test_per_unit_expectation_does_not_select_counter_only_enemy(self):
        state, active, _target, grid = self.make_pair(attack_type=1)

        def choose(_state, attacker, _defender, _grid, *, moved, is_counter):
            self.assertFalse(moved)
            if attacker == "Target":
                self.assertTrue(is_counter)
                return SimpleNamespace(weapon_index=0)
            self.assertEqual(attacker, "Active")
            self.assertFalse(is_counter)
            return SimpleNamespace(weapon_index=-1)

        def score(_state, attacker, defender, _index, _grid, *, is_counter):
            self.assertEqual((attacker, defender, is_counter), ("Target", "Active", True))
            return SimpleNamespace(score=50.0)

        with (
            patch("tools.ai_expectation.native_weapon_for_attack", side_effect=choose),
            patch("tools.ai_expectation.attack_expectation_with_weapon", side_effect=score) as scoring,
        ):
            report = evaluate_native_battle_expectation_of_unit(
                state, "Active", Position(2, 2), False, grid
            )

        self.assertEqual(scoring.call_count, 1)
        self.assertEqual(report.expectation.score, 0.0)
        self.assertIsNone(report.opponent_unit_name)
        self.assertEqual(report.selected_weapon_index, -1)
        self.assertEqual(report.opponent_weapon_index, -1)
        self.assertEqual(active.cell_position, Position(1, 1))

    def test_per_unit_expectation_restores_position_when_evaluation_raises(self):
        state, active, _target, grid = self.make_pair()
        with patch(
            "tools.ai_expectation.native_weapon_for_attack",
            side_effect=RuntimeError("test failure"),
        ):
            with self.assertRaisesRegex(RuntimeError, "test failure"):
                evaluate_native_battle_expectation_of_unit(
                    state, "Active", Position(3, 3), False, grid
                )
        self.assertEqual(active.cell_position, Position(1, 1))





class NativeMapBattleExpectationOuterTests(unittest.TestCase):
    def make_state(self):
        state = RuntimeState()
        active = UnitState(
            name="Active", cell_position=Position(1, 1),
            current_hp=100, current_energy=100, attack_type=0,
        )
        enemy = UnitState(
            name="Enemy", cell_position=Position(4, 1),
            current_hp=50, current_energy=100, attack_type=0,
        )
        mapped_only = UnitState(
            name="MapOnly", cell_position=Position(0, 1),
            current_hp=50, current_energy=100, attack_type=0,
        )
        live_only = UnitState(
            name="LiveOnly", cell_position=Position(1, 0),
            current_hp=50, current_energy=100, attack_type=0,
        )
        state.units.update({
            active.name: active,
            enemy.name: enemy,
            mapped_only.name: mapped_only,
            live_only.name: live_only,
        })
        state.stage.map_units[:] = ["Active", "Enemy", "MapOnly"]
        # The inner scorer has its own liveUnits source. The outer occupied
        # bitmap must not accidentally use this list.
        state.stage.live_units[:] = ["Active", "Enemy", "LiveOnly"]
        from tools.validate_maps import FieldTypeGrid
        grid = FieldTypeGrid(
            path="outer-battle-test.fd",
            width=5,
            height=3,
            field_types=(1,) * 15,
        )
        return state, active, grid

    def test_outer_scorer_uses_fifo_queue_map_unit_list_and_excludes_active_unit(self):
        state, active, grid = self.make_state()
        score_by_position = {
            Position(1, 1): 10.0,  # native seed is evaluated with moved=NO
            Position(2, 1): 10.0,  # first right neighbour
            Position(1, 2): 10.0,  # then down
            Position(1, 0): 10.0,  # then up; MapOnly blocks the left cell
        }
        seen = []

        def evaluate(_state, _unit, position, moved, _grid):
            seen.append((position, moved))
            return SimpleNamespace(
                expectation=NativeBattleExpectation(
                    score=score_by_position.get(position, -1.0),
                ),
                opponent_unit_name="Enemy",
            )

        with (
            patch("tools.ai_expectation.calculate_unit_movement_stats",
                  return_value=(2, 0)),
            patch("tools.ai_expectation.evaluate_native_battle_expectation_of_unit",
                  side_effect=evaluate),
        ):
            report = evaluate_native_map_battle_expectation(state, "Active", grid)

        # The outer PointQueue is reset and seeded with the active origin.
        # addPoint: appends at the tail; the native fixed order is R,D,L,U.
        self.assertEqual(
            [position for position, _moved in seen[:4]],
            [
                Position(1, 1),
                Position(2, 1),
                Position(1, 2),
                Position(1, 0),
            ],
        )
        self.assertTrue(all(
            moved == (position != Position(1, 1))
            for position, moved in seen
        ))
        self.assertEqual(report.selected_position, Position(1, 1))
        self.assertEqual(report.expectation.score, 10.0)
        self.assertEqual(report.mobility, 2)
        self.assertEqual(report.movement_type, 0)
        self.assertEqual(report.mobility_occupancy[1 * grid.width + 1], 1)
        self.assertEqual(report.unit_placed[1 * grid.width + 1], 0)
        self.assertEqual(report.unit_placed[1 * grid.width + 0], 1)
        self.assertEqual(report.unit_placed[0 * grid.width + 1], 0)
        self.assertNotIn(Position(0, 1), [position for position, _moved in seen])
        # Native seeding leaves origin.cellMobility positive. The first
        # adjacent point can therefore enqueue the origin one additional time;
        # that duplicate is later harmless to the strict-greater reduction.
        self.assertEqual(
            [position for position, _moved in seen].count(Position(1, 1)),
            2,
        )

    def test_outer_scorer_accepts_first_valid_negative_score_and_then_requires_strict_gain(self):
        state, _active, grid = self.make_state()
        values = iter([-4.0, -4.0, -8.0, -2.0])

        def evaluate(_state, _unit, _position, _moved, _grid):
            return SimpleNamespace(
                expectation=NativeBattleExpectation(score=next(values, -9.0)),
                opponent_unit_name="Enemy",
            )

        with (
            patch("tools.ai_expectation.calculate_unit_movement_stats",
                  return_value=(1, 0)),
            patch("tools.ai_expectation.evaluate_native_battle_expectation_of_unit",
                  side_effect=evaluate),
        ):
            report = evaluate_native_map_battle_expectation(state, "Active", grid)

        self.assertIsNotNone(report.selected_position)
        self.assertEqual(report.expectation.score, -2.0)

    def test_outer_scorer_returns_zero_struct_when_no_candidate_has_an_opponent(self):
        state, _active, grid = self.make_state()
        with (
            patch("tools.ai_expectation.calculate_unit_movement_stats",
                  return_value=(1, 0)),
            patch("tools.ai_expectation.evaluate_native_battle_expectation_of_unit",
                  return_value=SimpleNamespace(
                      expectation=NativeBattleExpectation(score=123.0),
                      opponent_unit_name=None,
                  )),
        ):
            report = evaluate_native_map_battle_expectation(state, "Active", grid)

        self.assertIsNone(report.selected_position)
        self.assertIsNone(report.selected_unit_report)
        self.assertEqual(report.expectation.score, 0.0)
        self.assertEqual(report.expectation.opaque_tail, bytes(20))

    def test_outer_scorer_rejects_unresolved_map_unit_occupancy(self):
        state, _active, grid = self.make_state()
        state.stage.map_units.append("MissingMapUnit")
        with patch("tools.ai_expectation.calculate_unit_movement_stats",
                   return_value=(1, 0)):
            with self.assertRaisesRegex(ValueError, "Map.unitList references unloaded Unit"):
                evaluate_native_map_battle_expectation(state, "Active", grid)


