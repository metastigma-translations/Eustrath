from __future__ import annotations

import unittest

from tools.event_area_attack import (
    commit_event_area_target_hp_application,
    prepare_event_area_target_hp_application,
)
from tools.headless_runtime import HeadlessScenarioRuntime
from tools.runtime_state import AttackResult
from tools.scenario_parser import parse_scenario
from tools.unit_movement_stats import calculate_max_hp


class EventAreaTargetHPTests(unittest.TestCase):
    def make_state(self):
        runtime = HeadlessScenarioRuntime()
        attacker = runtime._unit("Huben Draknir")
        target = runtime._unit("PyroKnight")
        target.current_hp = 100
        target.min_hp = 0
        target.current_energy = 50
        runtime.state.stage.live_units[:] = [attacker.name, target.name]
        return runtime.state, attacker, target

    def test_hit_preflights_and_commits_direct_adjust_hp_without_battle_or_exp(self):
        state, _attacker, target = self.make_state()
        result = AttackResult(
            damage=35, hp=65, experience=999, level=8,
            hit=True, critical=True, destroyed=False,
        )
        target_ammo_before = target.ammo

        application = prepare_event_area_target_hp_application(
            state, target.name, result
        )
        self.assertEqual((target.current_hp, application.hp_before, application.hp_after),
                         (100, 100, 65))
        commit_event_area_target_hp_application(state, application)

        self.assertEqual(target.current_hp, 65)
        self.assertEqual(result.experience, 999)
        self.assertIsNone(state.stage.battle)
        self.assertEqual(target.ammo, target_ammo_before)

    def test_hit_uses_native_adjusted_hp_clamp_and_signed_negation(self):
        state, _attacker, target = self.make_state()
        target.current_hp = 100
        target.min_hp = 20
        application = prepare_event_area_target_hp_application(
            state, target.name,
            AttackResult(damage=500, hp=0, hit=True, critical=False, destroyed=True),
        )
        self.assertEqual(application.hp_after, 20)

    def test_miss_does_not_read_or_mutate_target_hp(self):
        state, _attacker, target = self.make_state()
        target.current_hp = None
        application = prepare_event_area_target_hp_application(
            state, target.name,
            AttackResult(damage=0, hit=False, critical=False, destroyed=False),
        )
        self.assertFalse(application.hit)
        self.assertIsNone(application.hp_after)
        commit_event_area_target_hp_application(state, application)
        self.assertIsNone(target.current_hp)

    def test_commit_rejects_stale_preflight_without_overwriting_hp(self):
        state, _attacker, target = self.make_state()
        application = prepare_event_area_target_hp_application(
            state, target.name,
            AttackResult(damage=10, hit=True, critical=False, destroyed=False),
        )
        target.current_hp = 80
        with self.assertRaisesRegex(ValueError, "changed after result preflight"):
            commit_event_area_target_hp_application(state, application)
        self.assertEqual(target.current_hp, 80)

    def test_unknown_hit_fields_fail_before_mutation(self):
        state, _attacker, target = self.make_state()
        with self.assertRaisesRegex(ValueError, "critical must be known"):
            prepare_event_area_target_hp_application(
                state, target.name,
                AttackResult(damage=10, hit=True, critical=None, destroyed=False),
            )
        self.assertEqual(target.current_hp, 100)

        with self.assertRaisesRegex(ValueError, "destroyed must be known"):
            prepare_event_area_target_hp_application(
                state, target.name,
                AttackResult(damage=10, hit=True, critical=False, destroyed=None),
            )
        self.assertEqual(target.current_hp, 100)


class GenericEventAreaTargetRuntimeTests(unittest.TestCase):
    def make_runtime(self):
        runtime = HeadlessScenarioRuntime()
        attacker = runtime._unit("Huben Draknir")
        target = runtime._unit("PyroKnight")
        target.current_hp = 100
        target.min_hp = 0
        runtime.state.stage.live_units[:] = [attacker.name, target.name]
        return runtime, attacker, target

    @staticmethod
    def empty_document():
        return parse_scenario("<begin 1>\n<end 1>\n", "generic-event-area.txt")

    def test_hit_requests_native_effects_then_commits_hp_without_battle(self):
        runtime, attacker, target = self.make_runtime()
        result = AttackResult(
            damage=25, hp=75, hit=True, critical=True, destroyed=False
        )

        report = runtime.process_generic_event_area_target(
            self.empty_document(), attacker.name, target.name, result
        )

        self.assertTrue(report.hit)
        self.assertFalse(report.destroyed)
        self.assertEqual(target.current_hp, 75)
        self.assertIsNone(runtime.state.stage.battle)
        methods = [event.get("method") for event in runtime.state.scene_events]
        self.assertLess(methods.index("dismissFormationOfUnit:"),
                        methods.index("showHitEffectWithDamage:isCritical:"))
        self.assertLess(methods.index("showHitEffectWithDamage:isCritical:"),
                        methods.index("adjustHP:"))
        self.assertFalse(next(
            event for event in runtime.state.scene_events
            if event.get("method") == "showHitEffectWithDamage:isCritical:"
        )["wait_simulated"])

    def test_destroyed_hit_runs_crash_and_kill_event_path(self):
        runtime, attacker, target = self.make_runtime()
        result = AttackResult(
            damage=100, hp=0, hit=True, critical=False, destroyed=True
        )

        report = runtime.process_generic_event_area_target(
            self.empty_document(), attacker.name, target.name, result
        )

        self.assertTrue(report.destroyed)
        self.assertIsNotNone(report.kill_event)
        self.assertEqual(target.current_hp, 0)
        self.assertIn(target.name, runtime.state.stage.destroyed_units)
        self.assertNotIn(target.name, runtime.state.stage.live_units)
        self.assertIsNone(runtime.state.stage.battle)
        methods = [event.get("method") for event in runtime.state.scene_events]
        self.assertLess(methods.index("adjustHP:"), methods.index("crashUnit:"))
        self.assertLess(methods.index("crashUnit:"), methods.index("unitGotDestroyed:"))

    def test_miss_only_requests_evade_and_keeps_hp(self):
        runtime, attacker, target = self.make_runtime()
        result = AttackResult(
            damage=0, hp=100, hit=False, critical=False, destroyed=False
        )

        report = runtime.process_generic_event_area_target(
            self.empty_document(), attacker.name, target.name, result
        )

        self.assertFalse(report.hit)
        self.assertEqual(target.current_hp, 100)
        self.assertIsNone(report.kill_event)
        self.assertIn("showEvadeEffect", [
            event.get("method") for event in runtime.state.scene_events
        ])
        self.assertNotIn("adjustHP:", [
            event.get("method") for event in runtime.state.scene_events
        ])

    def test_rejects_non_live_target_before_any_side_effect(self):
        runtime, attacker, target = self.make_runtime()
        runtime.state.stage.live_units.remove(target.name)
        before_events = list(runtime.state.scene_events)
        with self.assertRaisesRegex(ValueError, "not in GameStage.liveUnits"):
            runtime.process_generic_event_area_target(
                self.empty_document(), attacker.name, target.name,
                AttackResult(damage=5, hp=95, hit=True, critical=False, destroyed=False),
            )
        self.assertEqual(runtime.state.scene_events, before_events)
        self.assertEqual(target.current_hp, 100)


if __name__ == "__main__":
    unittest.main()
