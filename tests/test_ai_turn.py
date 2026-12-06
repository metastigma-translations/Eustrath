from __future__ import annotations

import unittest

from tools.ai_turn import prepare_non_player_turn_pp_activations
from tools.headless_runtime import HeadlessScenarioRuntime
from tools.runtime_state import PilotAbility, PilotState, RuntimeState, UnitState
from tools.unit_movement_stats import calculate_max_hp, resolve_unit_info


class NonPlayerTurnPPPreludeTests(unittest.TestCase):
    def make_state(
        self,
        *,
        will_power=140,
        hp=None,
        attack_type=2,
        move_pattern=1,
        pp8=0,
        pp13=0,
        pp7=0,
        map_attached=True,
    ):
        state = RuntimeState()
        unit = UnitState(
            name="Legnus",
            unit_info_name="Legnus",
            attack_type=attack_type,
            move_pattern=move_pattern,
            current_hp=0,
            min_hp=0,
            current_energy=100,
            map_name="Stage01",
        )
        resolve_unit_info(unit)
        state.units[unit.name] = unit
        pilot = PilotState(
            name="AI Pilot",
            template_name="Luke",
            pilot_id=1,
            ability=PilotAbility(
                offense_power=100,
                defense_power=100,
                accuracy=100,
                dexterity=100,
                agility=100,
                wave_power=100,
                initial_will_power=100,
                min_critical=0,
                pilot_exp=100,
            ),
            pp_levels=(0, 0, 0, 0, 0, 0, 0, pp7, pp8, 0, 0, 0, 0, pp13, 0),
            pp_flags=(0,) * 15,
            level=10,
            experience=0,
            will_power=will_power,
            will_power_change=0,
            faction=1,
            player_controlled=False,
            unit_name=unit.name,
            outburst=False,
            is_doom_pilot=False,
            is_mad_elemental=False,
        )
        unit.pilot_name = pilot.name
        state.pilots[pilot.name] = pilot
        maximum_hp = calculate_max_hp(state, unit.name)
        unit.current_hp = maximum_hp // 5 if hp is None else hp
        state.stage.active_unit = unit.name
        state.stage.live_units[:] = [unit.name]
        if map_attached:
            state.stage.map_units[:] = [unit.name]
        return state, unit, pilot, maximum_hp

    def test_pp7_heals_to_at_least_half_hp_while_will_exceeds_110(self):
        state, unit, pilot, maximum_hp = self.make_state(
            will_power=120, attack_type=1, pp7=1, hp=0
        )

        report = prepare_non_player_turn_pp_activations(state)

        self.assertEqual(report.activated_indices, (7, 7, 7))
        self.assertEqual(report.pp7_healing_loop_count, 3)
        self.assertGreaterEqual(unit.current_hp, (maximum_hp + 1) // 2)
        self.assertLess(pilot.will_power, 110)
        self.assertEqual(pilot.pp_flags[7], 0)  # PP7 is the native restore special-case.
        self.assertEqual(len([
            event for event in state.scene_events
            if event.get("method") == "Pilot.activatePP:"
        ]), 3)
        self.assertEqual(len([
            event for event in state.scene_events
            if event.get("method") == "animateHPChangeForUnit:from:to:"
        ]), 3)
        self.assertFalse(report.offensive_pp_gate_open)

    def test_pp13_and_pp8_use_native_random_low_nibble_thresholds(self):
        state, unit, pilot, maximum_hp = self.make_state(
            will_power=140,
            pp8=5,
            pp13=1,
            hp=None,
        )
        unit.current_hp = maximum_hp

        report = prepare_non_player_turn_pp_activations(
            state,
            random_nibbles=(0, 4),
        )

        self.assertEqual(report.activated_indices, (13, 8))
        self.assertEqual(report.random_nibbles_consumed, (0, 4))
        self.assertEqual(pilot.pp_flags[13], 1)
        self.assertEqual(pilot.pp_flags[8], 1)
        self.assertEqual(pilot.will_power, 128)  # Costs 9 + 3.
        effect_indices = [
            event["effect"] for event in state.scene_events
            if event.get("method") == "Map.addEffect:wait:"
        ]
        self.assertEqual(effect_indices, [13, 8])

    def test_nonzero_random_rolls_can_skip_both_offensive_pp_activations(self):
        state, unit, pilot, maximum_hp = self.make_state(
            will_power=140, pp8=5, pp13=1, hp=999999
        )
        unit.current_hp = maximum_hp

        report = prepare_non_player_turn_pp_activations(
            state,
            random_nibbles=(1, 5),
        )

        self.assertEqual(report.activated_indices, ())
        self.assertEqual(pilot.will_power, 140)
        self.assertEqual(pilot.pp_flags[13], 0)
        self.assertEqual(pilot.pp_flags[8], 0)
        self.assertEqual(report.random_nibbles_consumed, (1, 5))

    def test_attack_type_and_move_pattern_gate_random_pp_branches(self):
        for attack_type, move_pattern in ((1, 1), (2, 5)):
            with self.subTest(attack_type=attack_type, move_pattern=move_pattern):
                state, unit, pilot, maximum_hp = self.make_state(
                    will_power=140,
                    attack_type=attack_type,
                    move_pattern=move_pattern,
                    pp8=5,
                    pp13=1,
                    hp=999999,
                )
                unit.current_hp = maximum_hp

                report = prepare_non_player_turn_pp_activations(state)

                self.assertFalse(report.offensive_pp_gate_open)
                self.assertEqual(report.random_nibbles_consumed, ())
                self.assertEqual(report.activated_indices, ())
                self.assertEqual(pilot.will_power, 140)

    def test_missing_random_value_fails_atomically_before_any_pp_or_hp_mutation(self):
        state, unit, pilot, maximum_hp = self.make_state(
            will_power=140, pp8=5, pp13=1, hp=999999
        )
        unit.current_hp = maximum_hp
        before = (
            unit.current_hp,
            pilot.will_power,
            pilot.pp_flags,
            list(state.scene_events),
        )

        with self.assertRaisesRegex(ValueError, "PP13 random nibble is missing"):
            prepare_non_player_turn_pp_activations(state, random_nibbles=())

        self.assertEqual(
            (unit.current_hp, pilot.will_power, pilot.pp_flags, state.scene_events),
            before,
        )

    def test_pp7_is_not_activated_at_or_above_half_hp_or_below_will_threshold(self):
        state, unit, pilot, maximum_hp = self.make_state(
            will_power=110, attack_type=1, pp7=2, hp=None
        )
        unit.current_hp = (maximum_hp + 1) // 2

        report = prepare_non_player_turn_pp_activations(state)

        self.assertEqual(report.activated_indices, ())
        self.assertEqual(unit.current_hp, (maximum_hp + 1) // 2)
        self.assertEqual(pilot.will_power, 110)



    def test_headless_runtime_exposes_pp_prefix_without_claiming_full_ai_turn(self):
        state, unit, pilot, maximum_hp = self.make_state(
            will_power=140, pp8=5, pp13=1, hp=None
        )
        unit.current_hp = maximum_hp
        runtime = HeadlessScenarioRuntime(state=state)

        report = runtime.prepare_non_player_turn_pp_activations(
            random_nibbles=(0, 4)
        )

        self.assertEqual(report.activated_indices, (13, 8))
        summary = next(
            event for event in runtime.state.scene_events
            if event.get("type") == "non_player_turn_pp_prefix_completed"
        )
        self.assertFalse(summary["complete_ai_callback"])
        self.assertEqual(summary["activated_pp_indices"], [13, 8])

if __name__ == "__main__":
    unittest.main()
