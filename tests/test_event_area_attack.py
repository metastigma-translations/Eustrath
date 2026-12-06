from __future__ import annotations

import unittest

from tools.event_area_attack import (
    commit_event_area_target_hp_application,
    prepare_event_area_target_hp_application,
)
from tools.headless_runtime import EventAttackRolls, HeadlessScenarioRuntime
from tools.runtime_state import AttackResult, PilotAbility, Position
from tools.scenario_parser import parse_scenario
from tools.unit_movement_stats import calculate_max_hp
from tools.validate_maps import FieldTypeGrid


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


class GenericEventAreaCommandTests(unittest.TestCase):
    def make_runtime(self):
        runtime = HeadlessScenarioRuntime()
        attacker = runtime._unit("Legnus")
        attacker.cell_position = Position(0, 0)
        attacker.current_energy = 300
        attacker.pilot_name = "Tiana"
        pilot = runtime._pilot("Tiana")
        pilot.unit_name = attacker.name
        pilot.level = 10
        pilot.experience = 0
        pilot.will_power = 100
        pilot.will_power_change = 0
        pilot.ability = PilotAbility(
            offense_power=120,
            defense_power=80,
            accuracy=100,
            dexterity=90,
            agility=100,
            wave_power=100,
            initial_will_power=100,
            min_critical=0,
            pilot_exp=100,
        )

        targets = []
        for name, position in (
            ("Inishiard", Position(2, 0)),
            ("PyroKnight", Position(3, 0)),
            ("HydroKnight", Position(4, 0)),
            ("AeroKnight", Position(5, 5)),
        ):
            unit = runtime._unit(name)
            unit.cell_position = position
            unit.current_hp = 200
            unit.min_hp = 0
            targets.append(unit)

        runtime.state.stage.live_units[:] = [
            attacker.name, *(unit.name for unit in targets)
        ]
        grid = FieldTypeGrid(
            path="<generic-area-test>",
            width=6,
            height=1,
            field_types=(1, 1, 1, 1, 1, 1),
        )
        return runtime, attacker, pilot, targets, grid

    @staticmethod
    def rolls_for(targets):
        return {
            unit.name: EventAttackRolls(
                hit_die_roll=0,
                critical_die_roll=99,
                force_destroy_die_roll=None,
            )
            for unit in targets
        }

    def test_generic_area_attack_builds_each_result_applies_hp_then_consumes_resources_once(self):
        runtime, attacker, pilot, targets, grid = self.make_runtime()
        before_energy = attacker.current_energy
        before_ammo = attacker.ammo
        document = parse_scenario("<begin 1>\n<end 1>\n", "generic-area-command.txt")

        report = runtime.execute_generic_event_area_attack_command(
            document,
            attacker.name,
            targets[0].name,
            5,
            100,
            rolls_by_target=self.rolls_for(targets[:3]),
            field_grid=grid,
        )

        self.assertEqual(report.area_weapon_id, 4)
        self.assertEqual(report.area_class_name, "BigBangAttackArea")
        self.assertEqual(report.area_reach, 5)
        self.assertEqual(
            report.target_selection.target_unit_names,
            (targets[0].name, targets[1].name, targets[2].name),
        )
        self.assertEqual(
            tuple(item.target_unit_name for item in report.target_reports),
            report.target_selection.target_unit_names,
        )
        self.assertTrue(all(item.attack_result.hit for item in report.target_reports))
        self.assertEqual(
            tuple(target.current_hp for target in targets),
            (100, 100, 100, 200),
        )
        self.assertFalse(report.battle_created)
        self.assertTrue(report.waiting_for_user_touch)
        self.assertIsNone(runtime.state.stage.battle)
        self.assertTrue(runtime.state.stage.did_attack)
        self.assertEqual(runtime.state.stage.active_weapon, 5)
        self.assertTrue(runtime.state.stage.event_area_user_touch_pending)
        used_weapon_events = [
            event for event in runtime.state.scene_events
            if event.get("method") == "Unit.usedWeapon:"
        ]
        self.assertEqual(len(used_weapon_events), 1)
        self.assertEqual(used_weapon_events[0]["after_target_count"], 3)
        self.assertEqual(used_weapon_events[0]["unit"], attacker.name)
        self.assertEqual(attacker.ammo[:-1], before_ammo[:-1])
        self.assertEqual(attacker.ammo[-1], before_ammo[-1] - 1)
        self.assertEqual(report.resources.ammo_before, before_ammo[-1])
        self.assertEqual(report.resources.ammo_after, before_ammo[-1] - 1)
        self.assertEqual(report.resources.energy_cost, 0)
        self.assertEqual(attacker.current_energy, before_energy)
        self.assertEqual(report.resources.energy_after, attacker.current_energy)
        hp_events = [
            event for event in runtime.state.scene_events
            if event.get("method") == "adjustHP:"
        ]
        self.assertEqual([event["unit"] for event in hp_events],
                         [targets[0].name, targets[1].name, targets[2].name])
        self.assertGreater(
            runtime.state.scene_events.index(used_weapon_events[0]),
            runtime.state.scene_events.index(hp_events[-1]),
        )

        runtime.signal_event_user_touch()
        self.assertTrue(runtime.state.stage.user_touch_condition_signaled)
        self.assertFalse(runtime.state.stage.event_area_user_touch_pending)
        self.assertIsNone(runtime.state.stage.battle)

    def test_missing_target_roll_fails_atomically_before_any_hp_or_resource_change(self):
        runtime, attacker, _pilot, targets, grid = self.make_runtime()
        before = (
            tuple(unit.current_hp for unit in targets),
            attacker.ammo,
            attacker.current_energy,
            list(runtime.state.scene_events),
        )
        document = parse_scenario("<begin 1>\n<end 1>\n", "generic-area-atomic.txt")

        with self.assertRaisesRegex(ValueError, "must exactly match selected targets"):
            runtime.execute_generic_event_area_attack_command(
                document,
                attacker.name,
                targets[0].name,
                5,
                100,
                rolls_by_target=self.rolls_for(targets[:2]),
                field_grid=grid,
            )

        self.assertEqual(
            (
                tuple(unit.current_hp for unit in targets),
                attacker.ammo,
                attacker.current_energy,
                runtime.state.scene_events,
            ),
            before,
        )
        self.assertIsNone(runtime.state.stage.battle)
        self.assertFalse(runtime.state.stage.event_area_user_touch_pending)

    def test_execute_section_routes_generic_area_weapon_to_per_target_rolls_not_event_battle(self):
        runtime, attacker, _pilot, targets, grid = self.make_runtime()
        runtime._load_current_map_grid = lambda: grid
        document = parse_scenario(
            "<begin 1>\n"
            "#attack $unit(Legnus) $unit(Inishiard) $weapon(5) $hit(100)\n"
            "<end 1>\n",
            "generic-area-dispatch.txt",
        )
        line = next(
            node.line for section in document.sections for node in section.nodes
            if getattr(node, "name", None) == "attack"
        )

        report = runtime.execute_section(
            document,
            "1",
            event_area_attack_rolls={
                line: self.rolls_for(targets[:3]),
            },
            event_area_attack_field_grids={
                line: grid,
            },
        )

        self.assertTrue(report.completed, report.diagnostics)
        attack_records = [
            record for record in report.executed if record.command == "attack"
        ]
        self.assertEqual(len(attack_records), 1)
        self.assertEqual(attack_records[0].status, "partial")
        self.assertIn("generic event-area attack ID 4", attack_records[0].detail)
        self.assertIsNone(runtime.state.stage.battle)
        self.assertEqual(tuple(unit.current_hp for unit in targets), (100, 100, 100, 200))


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
