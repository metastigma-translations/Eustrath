from __future__ import annotations

import hashlib
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from tools.deterministic_replay import DeterministicReplayRecorder, runtime_state_sha256
from tools.headless_runtime import HeadlessScenarioRuntime
from tools.pilot_info import resolve_pilot_info
from tools.player_action_callbacks import (
    execute_battle_setup_command_engage,
    execute_battle_setup_engage_battle,
    execute_focused_command_area_attack,
    execute_focused_command_attack,
    execute_player_maybe_do_battle,
    prepare_focused_mass_attack_aim_mode,
    prepare_focused_player_battle_setup,
    update_focused_mass_attack_aim,
)
from tools.runtime_state import Position
from tools.scenario_parser import parse_scenario
from tools.unit_movement_stats import (
    calculate_max_energy,
    calculate_max_hp,
    resolve_unit_info,
)
from tools.validate_maps import FieldTypeGrid
from tools.weapon_info import OPTIMUS_TIANERX_WEAPONS


EMPTY_DOCUMENT_TEXT = "<begin 1>\n<end 1>\n"


def _complete_turn_replay(recorder, runtime, document, prefix: str) -> None:
    state = runtime.state

    def before_touch():
        report = runtime.finish_turn_before_user_touch(document)
        if report is None:
            raise AssertionError("finishTurn did not produce its report")
        return {
            "completed": report.completed,
            "awaiting_user_touch": report.awaiting_user_touch,
            "turn_results_shown": state.stage.turn_results_shown,
        }

    recorder.record_step(f"{prefix}-finish-turn-before-touch", {}, before_touch)
    recorder.record_step(
        f"{prefix}-signal-user-touch",
        {},
        lambda: (runtime.signal_user_touch(), {"ready": runtime.wait_for_user_touch()})[1],
    )

    def presentation():
        report = runtime.finish_turn_presentation(document)
        if report is None:
            raise AssertionError("finishTurn presentation did not complete")
        return {
            "event_flush_completed": report.event_flush.completed,
            "presentation_completed": state.stage.turn_presentation_completed,
            "battle_music_stop_requested": report.battle_music_stop_requested,
        }

    recorder.record_step(f"{prefix}-finish-turn-presentation", {}, presentation)


def run_player_ordinary_battle_replay():
    """Record the focused player ordinary-attack callbacks through turn finish."""
    runtime = HeadlessScenarioRuntime()
    state = runtime.state

    attacker = runtime._unit("Tianerx")
    attacker.unit_info_name = "Tianerx Optimus"
    attacker.pilot_name = "Tiana"
    attacker.cell_position = Position(0, 0)
    attacker.current_hp = 1200
    attacker.current_energy = 1000
    attacker.min_hp = 0
    attacker.attack_type = 3
    attacker.attack_adjust = 17
    resolve_unit_info(attacker)
    attacker.unit_info_name = "Tianerx Optimus"
    attacker.weapon_info_set = "tianerx_optimus"
    attacker.num_weapons = len(OPTIMUS_TIANERX_WEAPONS)
    attacker.ammo = (5,) * attacker.num_weapons
    attacker.current_hp = 1200
    attacker.current_energy = 1000

    opponent = runtime._unit("Defender")
    opponent.unit_info_name = "Tianerx Optimus"
    opponent.pilot_name = "Luke"
    opponent.cell_position = Position(1, 0)
    opponent.current_hp = 1000
    opponent.current_energy = 1000
    opponent.min_hp = 0
    opponent.attack_type = 1
    opponent.attack_adjust = 11
    resolve_unit_info(opponent)
    opponent.unit_info_name = "Tianerx Optimus"
    opponent.weapon_info_set = "tianerx_optimus"
    opponent.num_weapons = len(OPTIMUS_TIANERX_WEAPONS)
    opponent.ammo = (5,) * opponent.num_weapons
    opponent.current_hp = 1000
    opponent.current_energy = 1000

    tiana = runtime._pilot("Tiana")
    resolve_pilot_info(tiana)
    tiana.unit_name = attacker.name
    tiana.level = 20
    tiana.experience = 0
    tiana.will_power = 160
    tiana.will_power_change = 0
    tiana.faction = 0
    tiana.player_controlled = True
    tiana.pp_levels = (0,) * 15
    tiana.pp_flags = (0,) * 15
    tiana.temp_pp_flags = (0,) * 15

    luke = runtime._pilot("Luke")
    resolve_pilot_info(luke)
    luke.unit_name = opponent.name
    luke.level = 20
    luke.experience = 0
    luke.will_power = 120
    luke.will_power_change = 0
    luke.faction = 1
    luke.player_controlled = False
    luke.pp_levels = (0,) * 15
    luke.pp_flags = (0,) * 15
    luke.temp_pp_flags = (0,) * 15

    state.stage.active_unit = attacker.name
    state.stage.live_units[:] = [attacker.name, opponent.name]
    state.stage.map_units[:] = [attacker.name, opponent.name]
    state.stage.did_move = False
    state.stage.did_attack = False
    state.stage.did_repair = False
    state.stage.turn_finished_condition_signaled = False
    state.stage.user_touch_condition_signaled = False
    state.stage.is_game_over = False

    grid = FieldTypeGrid("<player-ordinary-replay>", 3, 1, (1, 1, 1))
    document = parse_scenario(EMPTY_DOCUMENT_TEXT, "player-ordinary-replay")
    worker: dict[str, object] = {}
    recorder = DeterministicReplayRecorder(
        state,
        metadata={
            "scenario": "player ordinary battle lifecycle",
            "fixture": "synthetic Tianerx Optimus versus Defender",
            "weapon_selection": "fixed BattleSetup seam: attacker slot 0, defender no counter",
            "random_policy": "fixed primary hit=0 and critical=99; no generated RNG",
            "ui_policy": "selector requests recorded; no UI rendering or blocking waits",
        },
    )

    recorder.record_step(
        "player-command-attack-panel",
        {"active_unit": attacker.name, "focused_unit": opponent.name},
        lambda: execute_focused_command_attack(state, opponent.name),
    )

    def setup_battle():
        def choice(index, distance=1):
            return SimpleNamespace(
                weapon_index=index,
                distance=distance,
                normal_damage=120,
                hit_chance=85,
                energy_consumption=40,
            )

        with (
            patch(
                "tools.player_action_callbacks.native_weapon_for_attack",
                side_effect=(choice(0), choice(-1)),
            ),
            patch(
                "tools.player_action_callbacks.unit_is_weapon_available",
                return_value=True,
            ),
            patch(
                "tools.player_action_callbacks.unit_is_area_weapon",
                return_value=SimpleNamespace(is_area_weapon=False),
            ),
        ):
            report = prepare_focused_player_battle_setup(state, grid)
        return {
            "active_weapon": report.active_weapon_index,
            "counter_weapon": report.opponent_weapon_index,
            "ally_unit": report.ally_unit,
            "enemy_unit": report.enemy_unit,
            "usable_weapon_count": sum(report.weapon_usable),
        }

    recorder.record_step(
        "player-battle-setup",
        {"field_grid": {"width": grid.width, "height": grid.height}},
        setup_battle,
    )
    recorder.record_step(
        "player-command-engage",
        {"temporary_pp": "all-zero"},
        lambda: execute_battle_setup_command_engage(state, grid),
    )
    recorder.record_step(
        "player-engage-battle-callback",
        {"scheduled_delay_seconds": 0.0},
        lambda: execute_battle_setup_engage_battle(state),
    )
    recorder.record_step(
        "player-maybe-do-battle",
        {"opponent": opponent.name},
        lambda: execute_player_maybe_do_battle(state),
    )

    def process_worker():
        report = runtime.process_provoking(document)
        worker["report"] = report
        return {
            "completed": report.completed,
            "main_thread_callback_requested": report.main_thread_callback_requested,
            "matched_event_lines": list(report.matched_event_lines),
        }

    recorder.record_step("player-process-provoking", {"events": []}, process_worker)

    def finish_provoking():
        report = runtime.continue_after_finished_provoking(
            worker["report"],
            grid,
            primary_hit_die_roll=0,
            primary_critical_die_roll=99,
        )
        battle = state.stage.battle
        if battle is None:
            raise AssertionError("finishedProvoking did not create Battle")
        return {
            "dispatch_selector": report.finished_provoking.dispatch_selector,
            "battle_scene_requested": report.battle_scene is not None,
            "attack_weapon": battle.attack_weapon,
            "counter_weapon": battle.counter_weapon,
        }

    recorder.record_step(
        "player-finished-provoking-enter-battle",
        {"primary_hit_die_roll": 0, "primary_critical_die_roll": 99},
        finish_provoking,
    )

    def finish_battle_scene():
        battle = state.stage.battle
        if battle is None:
            raise AssertionError("Battle missing before battleSceneFinished")
        report = runtime.finish_battle_scene()
        return {
            "turn_finished": report.turn_finished_condition_signaled,
            "did_attack": state.stage.did_attack,
            "primary_hit": battle.attack_result.hit,
            "primary_damage": battle.attack_result.damage,
            "defender_hp": opponent.current_hp,
            "primary_resources_consumed": battle.primary_weapon_resources_consumed,
        }

    recorder.record_step("player-battle-scene-finished", {}, finish_battle_scene)
    _complete_turn_replay(recorder, runtime, document, "player")
    return recorder.to_jsonl(), state


def run_player_mass_attack_replay():
    """Record a selected MassAttack through result application and turn finish."""
    runtime = HeadlessScenarioRuntime()
    state = runtime.state
    attacker = runtime._unit("Legnus")
    attacker.cell_position = Position(10, 10)
    attacker.pilot_name = "Tiana"
    resolve_unit_info(attacker)

    pilot = runtime._pilot("Tiana")
    resolve_pilot_info(pilot)
    pilot.unit_name = attacker.name
    pilot.faction = 0
    pilot.player_controlled = True
    pilot.kill_count = 0
    pilot.will_power = 100
    pilot.will_power_change = 0
    pilot.pp_levels = (0,) * 15
    pilot.pp_flags = (0,) * 15
    pilot.temp_pp_flags = (0,) * 15
    attacker.current_hp = calculate_max_hp(state, attacker.name)
    attacker.current_energy = calculate_max_energy(state, attacker.name)
    attacker.min_hp = 0

    targets = []
    for name, position in (
        ("Inishiard", Position(10, 9)),
        ("PyroKnight", Position(11, 10)),
        ("HydroKnight", Position(10, 11)),
    ):
        unit = runtime._unit(name)
        unit.cell_position = position
        resolve_unit_info(unit)
        unit.current_hp = calculate_max_hp(state, unit.name)
        unit.current_energy = calculate_max_energy(state, unit.name)
        unit.min_hp = 0
        unit.stored_item = None
        unit.stored_item_id = None
        targets.append(unit)

    state.stage.active_unit = attacker.name
    state.stage.live_units[:] = [attacker.name, *(unit.name for unit in targets)]
    state.stage.map_units[:] = [attacker.name, *(unit.name for unit in targets)]
    state.stage.did_move = False
    state.stage.did_attack = False
    state.stage.did_repair = False
    state.stage.turn_finished_condition_signaled = False
    state.stage.user_touch_condition_signaled = False
    state.stage.is_game_over = False

    grid = FieldTypeGrid("<player-mass-attack-replay>", 21, 21, (1,) * 441)
    rolls = {unit.name: (0, 99) for unit in targets}
    document = parse_scenario(EMPTY_DOCUMENT_TEXT, "player-mass-attack-replay")
    recorder = DeterministicReplayRecorder(
        state,
        metadata={
            "scenario": "player selected generic MassAttack",
            "fixture": "synthetic BigBang area with three ordered targets",
            "random_policy": "fixed hit=0 and critical=99 per target; no generated RNG",
            "ui_policy": "selector requests recorded; no overlay rendering or blocking waits",
        },
    )

    def prepare_aim():
        report = prepare_focused_mass_attack_aim_mode(state, Position(12, 12))
        return {
            "area_weapon_id": report.area_weapon_id,
            "area_class": report.attack_area.area_class_name,
            "focus_cell": [report.focus_cell.x, report.focus_cell.y],
        }

    recorder.record_step(
        "player-open-mass-attack-aim",
        {"initial_focus": [12, 12]},
        prepare_aim,
    )
    recorder.record_step(
        "player-update-mass-attack-focus",
        {"focus": [12, 12]},
        lambda: update_focused_mass_attack_aim(state, Position(12, 12)),
    )

    energy_before = attacker.current_energy
    ammo_before = attacker.ammo

    def confirm_area():
        report = execute_focused_command_area_attack(state, grid, rolls)
        produced = next(
            event for event in reversed(state.scene_events)
            if event.get("type") == "player_mass_attack_results_produced"
        )
        return {
            "area_weapon_id": report.area_weapon_id,
            "target_order": [item.unit_name for item in report.area_turn.producer.targets],
            "result_count": len(state.stage.area_attack_results),
            "energy_before": energy_before,
            "energy_after": attacker.current_energy,
            "ammo_before": ammo_before[-1],
            "ammo_after": attacker.ammo[-1],
            "did_attack": state.stage.did_attack,
            "turn_finished": state.stage.turn_finished_condition_signaled,
            "aim_source": produced["aim_source"],
        }

    recorder.record_step(
        "player-confirm-mass-attack",
        {
            "live_unit_order": [attacker.name, *(unit.name for unit in targets)],
            "field_grid_sha256": hashlib.sha256(bytes(grid.field_types)).hexdigest(),
            "rolls_by_target": [[name, list(rolls[name])] for name in sorted(rolls)],
        },
        confirm_area,
    )
    _complete_turn_replay(recorder, runtime, document, "player-mass")
    return recorder.to_jsonl(), state


class PlayerDeterministicReplayTests(unittest.TestCase):
    def test_player_ordinary_battle_lifecycle_replays_byte_identically(self):
        first_log, first_state = run_player_ordinary_battle_replay()
        second_log, second_state = run_player_ordinary_battle_replay()

        self.assertEqual(first_log, second_log)
        self.assertEqual(runtime_state_sha256(first_state), runtime_state_sha256(second_state))
        self.assertTrue(first_state.stage.turn_presentation_completed)
        self.assertTrue(first_state.stage.turn_finished_condition_signaled)
        self.assertTrue(first_state.stage.did_attack)
        self.assertLess(first_state.units["Defender"].current_hp, 1000)

        records = [json.loads(line) for line in first_log.splitlines()]
        self.assertEqual(records[0]["step_count"], 11)
        self.assertEqual(
            [record["label"] for record in records[1:]],
            [
                "player-command-attack-panel",
                "player-battle-setup",
                "player-command-engage",
                "player-engage-battle-callback",
                "player-maybe-do-battle",
                "player-process-provoking",
                "player-finished-provoking-enter-battle",
                "player-battle-scene-finished",
                "player-finish-turn-before-touch",
                "player-signal-user-touch",
                "player-finish-turn-presentation",
            ],
        )
        result = dict(records[8]["result"]["$mapping"])
        self.assertTrue(result["primary_hit"])
        self.assertGreater(result["primary_damage"], 0)
        self.assertTrue(result["primary_resources_consumed"])
        self.assertTrue(all(record["error"] is None for record in records[1:]))
        self.assertTrue(all(record["events"] for record in records[1:]))

    def test_player_mass_attack_lifecycle_replays_byte_identically(self):
        first_log, first_state = run_player_mass_attack_replay()
        second_log, second_state = run_player_mass_attack_replay()

        self.assertEqual(first_log, second_log)
        self.assertEqual(runtime_state_sha256(first_state), runtime_state_sha256(second_state))
        self.assertTrue(first_state.stage.turn_presentation_completed)
        self.assertTrue(first_state.stage.turn_finished_condition_signaled)
        self.assertTrue(first_state.stage.did_attack)
        self.assertFalse(first_state.stage.area_attack_results)

        records = [json.loads(line) for line in first_log.splitlines()]
        self.assertEqual(records[0]["step_count"], 6)
        self.assertEqual(
            [record["label"] for record in records[1:]],
            [
                "player-mass-open-mass-attack-aim",
                "player-mass-update-mass-attack-focus",
                "player-mass-confirm-mass-attack",
                "player-mass-finish-turn-before-touch",
                "player-mass-signal-user-touch",
                "player-mass-finish-turn-presentation",
            ],
        )
        result = dict(records[3]["result"]["$mapping"])
        self.assertEqual(result["target_order"], ["Inishiard", "PyroKnight", "HydroKnight"])
        self.assertEqual(result["result_count"], 3)
        self.assertEqual(result["area_weapon_id"], 4)
        self.assertEqual(result["aim_source"], "MapEffectView.massAttackArea.attackArea")
        self.assertTrue(result["did_attack"])
        self.assertTrue(result["turn_finished"])
        self.assertTrue(all(record["error"] is None for record in records[1:]))
        self.assertTrue(all(record["events"] for record in records[1:]))


if __name__ == "__main__":
    unittest.main()
