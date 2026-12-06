from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tools.headless_runtime import EventAttackRolls, HeadlessScenarioRuntime
from tools.runtime_state import Position, UnitState
from tools.scenario_parser import parse_scenario
from tools.unit_movement_stats import resolve_unit_info
from tools.pilot_info import resolve_pilot_info
from tools.unit_movement_stats import calculate_max_energy, calculate_max_hp
from tools.weapon_info import OPTIMUS_TIANERX_WEAPONS


class ScriptedEventAttackCommandTests(unittest.TestCase):
    def make_runtime(
        self, directory: Path, *, target_hp: int | None = None,
        target_model: str = "PyroKnight",
    ):
        width, height = 9, 7
        (directory / "EventMove.fd").write_text(
            ("pl " * width + "\n") * height,
            encoding="utf-8",
        )
        runtime = HeadlessScenarioRuntime(map_directory=directory)

        attacker = UnitState(name="Tianerx")
        attacker.unit_info_name = "Tianerx Optimus"
        resolve_unit_info(attacker)
        attacker.weapon_info_set = "tianerx_optimus"
        attacker.num_weapons = len(OPTIMUS_TIANERX_WEAPONS)
        attacker.ammo = (-1, -1, -1, -1, -1, 2)
        attacker.cell_position = Position(1, 3)
        attacker.min_hp = 0
        runtime.state.units[attacker.name] = attacker

        pilot = runtime.state.pilot("Tiana")
        resolve_pilot_info(pilot)
        pilot.level = 10
        pilot.experience = 100
        pilot.will_power = 100
        pilot.will_power_change = 0
        pilot.faction = 0
        pilot.player_controlled = True
        pilot.unit_name = attacker.name
        attacker.pilot_name = pilot.name
        attacker.current_hp = calculate_max_hp(runtime.state, attacker.name)
        attacker.current_energy = calculate_max_energy(runtime.state, attacker.name)

        opponent = UnitState(name="Target")
        opponent.unit_info_name = target_model
        resolve_unit_info(opponent)
        opponent.cell_position = Position(6, 3)
        opponent.min_hp = 0
        runtime.state.units[opponent.name] = opponent
        opponent.current_hp = (
            target_hp if target_hp is not None
            else calculate_max_hp(runtime.state, opponent.name)
        )

        runtime.state.stage.live_units[:] = [attacker.name, opponent.name]
        runtime.state.stage.map_units[:] = [attacker.name, opponent.name]
        runtime.state.stage.scenario_name = "EventMove"
        runtime.state.stage.map_data_filename = "EventMove"

        source = (
            "<begin header>\n"
            "#mapfield: EventMove\n"
            "<end header>\n"
            "<begin 1>\n"
            "#attack $unit(Tianerx) $unit(Target) $weapon(0) $hit(1)\n"
            "<end 1>\n"
        )
        document = parse_scenario(source, "event-attack-command.isn")
        section = next(item for item in document.sections if item.label == "1")
        attack_line = next(
            node.line
            for node in section.nodes
            if getattr(node, "name", None) == "attack"
        )
        return runtime, document, attack_line, attacker, opponent, pilot, source

    def test_execute_section_builds_event_battle_and_waits_for_touch(self):
        with tempfile.TemporaryDirectory() as temp:
            runtime, document, line, attacker, opponent, pilot, _source = self.make_runtime(Path(temp))
            energy_before = attacker.current_energy
            ammo_before = attacker.ammo
            result = runtime.execute_section(
                document,
                "1",
                event_attack_rolls={line: EventAttackRolls(
                    hit_die_roll=0,
                    critical_die_roll=99,
                )},
            )

        self.assertTrue(result.completed)
        self.assertEqual(len(result.executed), 1)
        self.assertEqual(result.executed[0].command, "attack")
        self.assertEqual(result.executed[0].status, "partial")
        self.assertIsNotNone(runtime.state.stage.battle)
        battle = runtime.state.stage.battle
        self.assertTrue(battle.is_event)
        self.assertEqual(battle.attack_unit, attacker.name)
        self.assertEqual(battle.opponent_unit, opponent.name)
        self.assertEqual(battle.attack_weapon, 0)
        self.assertEqual(battle.counter_weapon, -1)
        self.assertTrue(battle.attack_result.hit)
        self.assertTrue(runtime.state.stage.user_touch_wait_prepared)
        self.assertFalse(runtime.state.stage.user_touch_condition_signaled)
        self.assertNotEqual(attacker.cell_position, Position(1, 3))
        self.assertEqual(attacker.current_energy, energy_before - 10)
        self.assertEqual(attacker.ammo, ammo_before)
        self.assertEqual(pilot.will_power_change, 0)
        # Event Battle stores a projected result; the event finish callback is
        # not the normal Battle.battleSceneFinished HP application path.
        hp_before_touch = opponent.current_hp
        self.assertIsNone(runtime.finish_event_attack(document))
        runtime.signal_event_user_touch()
        finish = runtime.finish_event_attack(document)
        self.assertIsNotNone(finish)
        self.assertFalse(finish.destroyed)
        self.assertTrue(finish.battle_cleared)
        self.assertIsNone(runtime.state.stage.battle)
        self.assertEqual(opponent.current_hp, hp_before_touch)

        kinds = [event["type"] for event in runtime.state.scene_events]
        self.assertLess(kinds.index("event_attack_movement_processed"), kinds.index("event_attack_result_built"))
        self.assertLess(kinds.index("event_attack_result_built"), kinds.index("event_attack_weapon_resources_consumed"))
        self.assertLess(kinds.index("event_attack_weapon_resources_consumed"), kinds.index("event_battle_created"))
        self.assertLess(kinds.index("event_battle_created"), kinds.index("event_battle_scene_requested"))

    def test_positive_hit_override_is_applied_before_weapon_resource_use(self):
        with tempfile.TemporaryDirectory() as temp:
            runtime, document, line, _attacker, _opponent, _pilot, source = self.make_runtime(Path(temp))
            source = source.replace("$hit(1)", "$hit(150)")
            document = parse_scenario(source, document.source)
            section = next(item for item in document.sections if item.label == "1")
            line = next(
                item.line for item in section.nodes
                if getattr(item, "name", None) == "attack"
            )
            result = runtime.execute_section(
                document,
                "1",
                event_attack_rolls={line: EventAttackRolls(
                    hit_die_roll=0,
                    critical_die_roll=99,
                )},
            )

        self.assertTrue(result.completed)
        battle = runtime.state.stage.battle
        self.assertEqual(battle.attack_result.damage, 150)
        event = next(
            item for item in runtime.state.scene_events
            if item.get("type") == "event_attack_result_built"
        )
        self.assertEqual(event["damage_override_branch"], "positive_override")

    def test_minus_one_hit_argument_forces_destroy_using_injected_die(self):
        with tempfile.TemporaryDirectory() as temp:
            runtime, document, _line, _attacker, opponent, _pilot, source = self.make_runtime(
                Path(temp), target_model="Legnus Optimus"
            )
            source = source.replace("$hit(1)", "$hit(-1)")
            document = parse_scenario(source, document.source)
            section = next(item for item in document.sections if item.label == "1")
            line = next(
                item.line for item in section.nodes
                if getattr(item, "name", None) == "attack"
            )
            result = runtime.execute_section(
                document,
                "1",
                event_attack_rolls={line: EventAttackRolls(
                    hit_die_roll=0,
                    critical_die_roll=99,
                    force_destroy_die_roll=7,
                )},
            )

        self.assertTrue(result.completed)
        battle = runtime.state.stage.battle
        self.assertTrue(battle.attack_result.destroyed)
        event = next(
            item for item in runtime.state.scene_events
            if item.get("type") == "event_attack_result_built"
        )
        self.assertEqual(event["damage_override_branch"], "force_destroy")
        runtime.signal_event_user_touch()
        finish = runtime.finish_event_attack(document)
        self.assertTrue(finish.destroyed)
        self.assertIn(opponent.name, runtime.state.stage.destroyed_units)
        self.assertNotIn(opponent.name, runtime.state.stage.live_units)

    def test_missing_deterministic_rolls_fail_before_any_movement_or_resource_use(self):
        with tempfile.TemporaryDirectory() as temp:
            runtime, document, _line, attacker, _opponent, pilot, _source = self.make_runtime(Path(temp))
            before = (
                attacker.cell_position,
                attacker.ammo,
                attacker.current_energy,
                pilot.will_power_change,
            )
            report = runtime.execute_section(document, "1")

        self.assertFalse(report.completed)
        self.assertIsNotNone(report.stopped_at)
        self.assertEqual(report.stopped_at.status, "error")
        self.assertIsNone(runtime.state.stage.battle)
        self.assertEqual(
            (
                attacker.cell_position,
                attacker.ammo,
                attacker.current_energy,
                pilot.will_power_change,
            ),
            before,
        )

    def test_area_weapon_is_rejected_without_using_ordinary_event_battle(self):
        with tempfile.TemporaryDirectory() as temp:
            runtime, document, _line, attacker, _opponent, _pilot, source = self.make_runtime(Path(temp))
            source = source.replace("$weapon(0)", "$weapon(5)")
            document = parse_scenario(source, document.source)
            section = next(item for item in document.sections if item.label == "1")
            line = next(
                item.line for item in section.nodes
                if getattr(item, "name", None) == "attack"
            )
            before = attacker.cell_position
            result = runtime.execute_section(
                document,
                "1",
                event_attack_rolls={line: EventAttackRolls(
                    hit_die_roll=0,
                    critical_die_roll=99,
                )},
            )

        self.assertFalse(result.completed)
        self.assertIsNone(runtime.state.stage.battle)
        self.assertEqual(attacker.cell_position, before)


if __name__ == "__main__":
    unittest.main()
