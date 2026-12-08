from __future__ import annotations

import hashlib
import json
import unittest
from unittest.mock import patch

from tools.deterministic_replay import (
    DeterministicReplayRecorder,
    canonical_replay_json,
    runtime_state_sha256,
)
from tools.headless_runtime import HeadlessScenarioRuntime
from tools.combat_calculation import AttackCalculation
from tools.ai_expectation import (
    NativeBattleExpectation,
    NativeBattleExpectationOfUnitReport,
    NativeMapBattleExpectationReport,
)
from tools.mobility_map import MobilityMap
from tools.pilot_info import resolve_pilot_info
from tools.unit_movement_stats import calculate_max_hp, resolve_unit_info
from tools.runtime_state import AttackResult, BattleState, Position, Region
from tools.validate_maps import FieldTypeGrid
from tools.runtime_state import RuntimeState, UnitState
from tools.scenario_parser import parse_scenario
from tools.player_action_callbacks import prepare_focused_player_battle_setup


STAGE01_EVENT_SLICE = """<begin 1>
#when $unit(any-enemy) isdestroyed, go 2
#when $time(100) timeelapsed, go 7
<end 1>
<begin 2>
#if $unit(PyroKnight), $unit(Scout-1)
#elseif $unit(PyroKnight)
#save $flag(stage01_destroyed_branch)
#endif
<end 2>
<begin 7>
#save $flag(stage01_time_branch)
<end 7>
"""


def run_stage01_event_slice() -> tuple[str, RuntimeState]:
    document = parse_scenario(STAGE01_EVENT_SLICE, "stage01-replay-fixture.txt")
    runtime = HeadlessScenarioRuntime()

    luke_pilot = runtime.state.pilot("Luke")
    resolve_pilot_info(luke_pilot)
    luke_pilot.pilot_id = 1
    luke_pilot.faction = 0

    luke = runtime.state.unit("Huben Draknir")
    luke.pilot_name = luke_pilot.name
    luke_pilot.unit_name = luke.name

    for unit_name in ("PyroKnight", "Scout-1", "Huben Draknir"):
        runtime.state.unit(unit_name)
        runtime.state.stage.live_units.append(unit_name)
    runtime.state.stage.active_unit = "Huben Draknir"

    source_sha256 = hashlib.sha256(STAGE01_EVENT_SLICE.encode("utf-8")).hexdigest()
    recorder = DeterministicReplayRecorder(
        runtime.state,
        metadata={
            "scenario": "Stage01 event lifecycle fixture",
            "source_sha256": source_sha256,
            "seed_policy": "no random inputs; fixed timer delta 100",
        },
    )
    recorder.record_step(
        "register-startup-events",
        {"section": "1"},
        lambda: runtime.execute_section(document, "1"),
    )
    recorder.record_step(
        "destroy-unpiloted-enemy",
        {"unit": "Scout-1"},
        lambda: runtime.killed_unit("Scout-1"),
    )
    recorder.record_step(
        "flush-destroyed-event",
        {"expected_section": "2"},
        lambda: runtime.flush_scene_events(document),
    )
    recorder.record_step(
        "collect-timeelapsed-100",
        {"ticks": 100},
        lambda: runtime.collect_timeelapsed_events(100),
    )
    recorder.record_step(
        "flush-timer-event",
        {"expected_section": "7"},
        lambda: runtime.flush_scene_events(document),
    )

    return recorder.to_jsonl(), runtime.state


def run_npc_area_attack_replay() -> tuple[str, RuntimeState]:
    """Replay the existing native NPC area-weapon branch with fixed rolls."""
    runtime = HeadlessScenarioRuntime()
    attacker = runtime._unit("Legnus")
    attacker.cell_position = Position(10, 10)
    attacker.pilot_name = "Tiana"
    attacker.attack_type = 2
    attacker.attack_preference = 2
    attacker.move_pattern = 1
    attacker.repair_module = 0
    resolve_unit_info(attacker)
    attacker.current_hp = 3000
    attacker.current_energy = 5000
    ammo = list(attacker.ammo)
    ammo[-1] = 2
    attacker.ammo = tuple(ammo)

    pilot = runtime._pilot("Tiana")
    resolve_pilot_info(pilot)
    pilot.unit_name = attacker.name
    pilot.level = 11
    pilot.experience = 0
    pilot.will_power = 300
    pilot.will_power_change = 0
    pilot.faction = 1
    pilot.player_controlled = False
    pilot.pp_levels = (0,) * 15
    pilot.pp_flags = (0,) * 15

    targets = []
    for name, position in (
        ("Inishiard", Position(10, 9)),
        ("PyroKnight", Position(11, 10)),
        ("HydroKnight", Position(10, 11)),
    ):
        unit = runtime._unit(name)
        unit.cell_position = position
        resolve_unit_info(unit)
        unit.current_hp = 3000
        unit.current_energy = 1000
        unit.min_hp = 0
        targets.append(unit)

    stage = runtime.state.stage
    stage.active_unit = attacker.name
    stage.live_units[:] = [attacker.name, *(unit.name for unit in targets)]
    stage.map_units[:] = [attacker.name, *(unit.name for unit in targets)]
    stage.active_weapon = None
    stage.did_attack = False
    stage.attack_area = Region(0, 0, 20, 20)
    stage.turn_finished_condition_signaled = False
    stage.area_attack_results.clear()
    stage.area_attack_resources_consumed = False

    grid = FieldTypeGrid(
        path="<npc-area-replay-fixture>",
        width=21,
        height=21,
        field_types=(1,) * (21 * 21),
    )
    rolls = {unit.name: (0, 99) for unit in targets}
    terrain_costs = {1: (1, 1, 1)}
    recorder = DeterministicReplayRecorder(
        runtime.state,
        metadata={
            "scenario": "NPC area-weapon callback",
            "fixture": "synthetic fixed-state combat slice",
            "random_policy": "explicit per-target rolls; no generated RNG",
        },
    )

    def execute_branch() -> dict[str, object]:
        report = runtime.execute_non_player_turn_area_attack_branch(
            [0] * (grid.width * grid.height),
            grid.width,
            grid.height,
            field_grid=grid,
            rolls_by_target=rolls,
            terrain_costs=terrain_costs,
        )
        return {
            "callback_returned_early": report.callback_returned_early,
            "area_weapon_id": report.area_weapon_id,
            "did_attack": runtime.state.stage.did_attack,
            "turn_finished": runtime.state.stage.turn_finished_condition_signaled,
            "resource_consumed": runtime.state.stage.area_attack_resources_consumed,
            "result_targets": [
                result.unit_name
                for result in runtime.state.stage.area_attack_results
            ],
        }

    recorder.record_step(
        "execute-npc-area-weapon-branch",
        {
            "active_unit": attacker.name,
            "live_unit_order": list(stage.live_units),
            "field_grid": {
                "width": grid.width,
                "height": grid.height,
                "field_types_sha256": hashlib.sha256(
                    bytes(grid.field_types)
                ).hexdigest(),
            },
            "rolls_by_target": [
                [name, list(rolls[name])] for name in sorted(rolls)
            ],
            "terrain_costs": {"1": [1, 1, 1]},
        },
        execute_branch,
    )
    return recorder.to_jsonl(), runtime.state


def run_npc_defensive_pp_replay() -> tuple[str, RuntimeState]:
    """Replay the NPC selected-target continuation with a defensive PP choice."""
    runtime = HeadlessScenarioRuntime()
    attacker = runtime._unit("Legnus")
    attacker.cell_position = Position(0, 0)
    attacker.pilot_name = "Tiana"
    attacker.attack_type = 1
    attacker.attack_preference = 1
    attacker.move_pattern = 1
    attacker.repair_module = 0
    resolve_unit_info(attacker)
    attacker.current_hp = 700
    attacker.current_energy = 5000

    attacker_pilot = runtime._pilot("Tiana")
    resolve_pilot_info(attacker_pilot)
    attacker_pilot.unit_name = attacker.name
    attacker_pilot.level = 11
    attacker_pilot.experience = 0
    attacker_pilot.will_power = 160
    attacker_pilot.will_power_change = 0
    attacker_pilot.faction = 1
    attacker_pilot.player_controlled = False
    pp_levels = [0] * 15
    pp_levels[1] = 1
    pp_levels[3] = 2
    attacker_pilot.pp_levels = tuple(pp_levels)
    attacker_pilot.pp_flags = (0,) * 15
    attacker_pilot.temp_pp_flags = (0,) * 15

    opponent = runtime._unit("Inishiard")
    opponent.cell_position = Position(1, 0)
    opponent.unit_info_name = "Tianerx Optimus"
    opponent.attack_type = 1
    resolve_unit_info(opponent)
    opponent.weapon_info_set = "tianerx_optimus"
    opponent.num_weapons = 6
    opponent.attack_adjust = 11
    opponent.ammo = (4, 4, 4, 4, 4, -1)
    opponent.current_energy = 300
    opponent.current_hp = 100000
    opponent.min_hp = 0

    opponent_pilot = runtime._pilot("Luke")
    resolve_pilot_info(opponent_pilot)
    opponent_pilot.unit_name = opponent.name
    opponent_pilot.level = 8
    opponent_pilot.experience = 700
    opponent_pilot.will_power = 120
    opponent_pilot.will_power_change = 0
    opponent_pilot.faction = 0
    opponent_pilot.player_controlled = False
    opponent_pilot.pp_levels = (0,) * 15
    opponent_pilot.pp_flags = (0,) * 15
    opponent.pilot_name = opponent_pilot.name

    stage = runtime.state.stage
    stage.active_unit = attacker.name
    stage.live_units[:] = [attacker.name, opponent.name]
    stage.map_units[:] = [attacker.name, opponent.name]
    stage.is_resuming = False
    stage.active_weapon = None
    stage.opponent_unit = None
    stage.opponent_weapon = -1
    stage.did_attack = False
    stage.did_move = False
    stage.did_repair = False
    stage.turn_finished_condition_signaled = False

    origin = attacker.cell_position
    assert origin is not None
    grid = FieldTypeGrid(
        path="<npc-defensive-pp-replay>",
        width=2,
        height=1,
        field_types=(1, 1),
    )
    mobility_map = MobilityMap(
        width=2,
        height=1,
        cell_mobility=(1, 0),
        backpointers=bytes(2),
        start=origin,
    )
    selected_target = NativeBattleExpectationOfUnitReport(
        unit_name=attacker.name,
        queried_position=origin,
        moved=False,
        expectation=NativeBattleExpectation(25.0),
        selected_weapon_index=0,
        opponent_unit_name=opponent.name,
        opponent_weapon_index=0,
        own_attack_score=30.0,
        counter_attack_score=5.0,
    )
    map_report = NativeMapBattleExpectationReport(
        unit_name=attacker.name,
        origin=origin,
        mobility=1,
        movement_type=0,
        mobility_map=mobility_map,
        mobility_occupancy=bytes(2),
        unit_placed=bytes(2),
        queue_positions=(origin,),
        evaluated_positions=(origin,),
        selected_position=origin,
        selected_unit_report=selected_target,
        expectation=NativeBattleExpectation(25.0),
    )

    # Match the recovered PP1/PP3 comparison with explicit calculation words.
    # This isolates the policy branch from the independent combat-calculation
    # implementation while preserving the original selector and activation path.
    baseline = AttackCalculation(
        attacker_unit_name=opponent.name,
        defender_unit_name=attacker.name,
        weapon_index=0,
        counter_weapon=-1,
        normal_damage=501,
        critical_damage=626,
        hit_chance=30,
        native_word_0x0c=501,
        native_word_0x10=626,
        effective_barrier=0,
        weapon_flag_0x3c=0,
    )
    pp1_candidate = AttackCalculation(
        attacker_unit_name=opponent.name,
        defender_unit_name=attacker.name,
        weapon_index=0,
        counter_weapon=-1,
        normal_damage=501,
        critical_damage=626,
        hit_chance=30,
        native_word_0x0c=501,
        native_word_0x10=626,
        effective_barrier=0,
        weapon_flag_0x3c=0,
    )
    pp3_candidate = AttackCalculation(
        attacker_unit_name=opponent.name,
        defender_unit_name=attacker.name,
        weapon_index=0,
        counter_weapon=-1,
        normal_damage=400,
        critical_damage=500,
        hit_chance=30,
        native_word_0x0c=400,
        native_word_0x10=500,
        effective_barrier=0,
        weapon_flag_0x3c=0,
    )

    recorder = DeterministicReplayRecorder(
        runtime.state,
        metadata={
            "scenario": "NPC selected-target defensive PP callback",
            "fixture": "synthetic fixed-state combat slice",
            "incoming_weapon": "selected expectation opponent weapon slot 0",
            "defensive_calculations": "explicit baseline / PP1 / PP3 words",
        },
    )
    recorder.record_step(
        "prepare-npc-turn",
        {"active_unit": attacker.name},
        lambda: {
            "dispatch_selector": runtime.prepare_active_unit_turn().dispatch_selector,
            "condition_prepared": runtime.state.stage.turn_finished_condition_signaled is False,
        },
    )

    def execute_defensive_policy() -> dict[str, object]:
        with (
            patch(
                "tools.headless_runtime.evaluate_native_map_battle_expectation",
                return_value=map_report,
            ) as scorer,
            patch(
                "tools.ai_psychics.calculate_attack_with_weapon",
                side_effect=(baseline, pp1_candidate, pp3_candidate),
            ) as calculations,
            patch(
                "tools.ai_psychics.calculate_max_hp",
                return_value=1000,
            ),
        ):
            report = runtime.execute_non_player_turn_area_then_defensive_pp_fallback(
                [0, 0],
                2,
                1,
                field_grid=grid,
                terrain_costs={1: (1, 1, 1)},
            )
        if scorer.call_count != 1:
            raise AssertionError("native Map expectation boundary was not called once")
        if calculations.call_count != 3:
            raise AssertionError("Elude/Fortify must evaluate baseline, PP1 and PP3 once")
        post = report.post_pp_action
        if post is None or post.ai_use_elude_fortify_report is None:
            raise AssertionError("native Elude/Fortify callback was not reached")
        defensive = post.ai_use_elude_fortify_report
        return {
            "action": post.action,
            "selected_opponent": post.opponent_unit_name,
            "incoming_weapon_for_defense": selected_target.opponent_weapon_index,
            "defensive_branch": defensive.branch,
            "selected_pp_indices": list(defensive.selected_pp_indices),
            "activation_results": [
                {"ability_index": index, "succeeded": succeeded}
                for index, succeeded in defensive.final_activation_results
            ],
            "pp_flags": list(attacker_pilot.pp_flags),
            "temp_pp_flags": list(attacker_pilot.temp_pp_flags),
            "battle_counter_weapon": stage.opponent_weapon,
            "maybe_do_battle": post.maybe_do_battle_requested,
        }

    recorder.record_step(
        "run-npc-selected-target-defensive-pp",
        {
            "active_unit": attacker.name,
            "opponent": opponent.name,
            "selected_own_weapon": 0,
            "incoming_opponent_weapon": 0,
            "active_hp": attacker.current_hp,
            "maximum_hp_for_policy": 1000,
            "incoming_attack_words": {
                "baseline": [501, 30],
                "pp1": [501, 30],
                "pp3": [400, 30],
            },
        },
        execute_defensive_policy,
    )
    return recorder.to_jsonl(), runtime.state


def run_npc_reverse_counter_replay() -> tuple[str, RuntimeState]:
    """Replay native BattleSetup counter selection and ordinary reverse attack."""
    runtime = HeadlessScenarioRuntime()
    attacker = runtime.state.unit("Tianerx Optimus")
    attacker.unit_info_name = "Tianerx Optimus"
    resolve_unit_info(attacker)
    attacker.weapon_info_set = "tianerx_optimus"
    attacker.num_weapons = 6
    attacker.attack_adjust = 17
    attacker.attack_type = 1
    attacker.ammo = (9, 8, 7, 6, 5, -1)
    attacker.current_energy = 300
    attacker.current_hp = 2500
    attacker.min_hp = 0
    attacker.cell_position = Position(0, 0)
    attacker_pilot = runtime.state.pilot("Tiana")
    resolve_pilot_info(attacker_pilot)
    attacker_pilot.level = 11
    attacker_pilot.experience = 850
    attacker_pilot.will_power = 113
    attacker_pilot.will_power_change = 0
    attacker_pilot.unit_name = attacker.name
    attacker_pilot.player_controlled = True
    attacker_pilot.faction = 0
    attacker.pilot_name = attacker_pilot.name

    defender = runtime.state.unit("Inishiard")
    defender.unit_info_name = "Tianerx Optimus"
    resolve_unit_info(defender)
    defender.weapon_info_set = "tianerx_optimus"
    defender.num_weapons = 6
    defender.attack_adjust = 11
    defender.attack_type = 1
    defender.ammo = (4, 4, 4, 4, 4, -1)
    defender.current_energy = 300
    defender.current_hp = 2500
    defender.min_hp = 0
    defender.cell_position = Position(1, 0)
    defender_pilot = runtime.state.pilot("Luke")
    resolve_pilot_info(defender_pilot)
    defender_pilot.level = 8
    defender_pilot.experience = 700
    defender_pilot.will_power = 91
    defender_pilot.will_power_change = 0
    defender_pilot.unit_name = defender.name
    defender_pilot.player_controlled = False
    defender_pilot.faction = 1
    defender.pilot_name = defender_pilot.name

    stage = runtime.state.stage
    stage.active_unit = attacker.name
    stage.opponent_unit = defender.name
    stage.did_attack = False
    stage.did_move = False
    stage.did_repair = False
    stage.turn_finished_condition_signaled = False
    stage.battle = None
    stage.map_units[:] = [attacker.name, defender.name]
    stage.live_units[:] = [attacker.name, defender.name]

    grid = FieldTypeGrid(
        path="<native-counter-choice-replay>",
        width=2,
        height=1,
        field_types=(1, 1),
    )
    recorder = DeterministicReplayRecorder(
        runtime.state,
        metadata={
            "scenario": "native BattleSetup NPC counter selection and reverse attack",
            "fixture": "synthetic fixed-state ordinary Battle",
            "counter_choice": "native Unit.weaponForAttackAgainst:hasMoved:isCounter: via BattleSetupController.selectWeapons",
            "random_policy": "fixed primary/counter hit=0 and critical=99",
        },
    )

    def select_counter_and_enter_battle() -> dict[str, object]:
        setup = prepare_focused_player_battle_setup(runtime.state, grid)
        entered = runtime.enter_battle()
        if setup.opponent_weapon_index != entered.opponent_weapon_index:
            raise AssertionError("BattleSetup counter selection did not reach enterBattle")
        return {
            "selected_primary_weapon": setup.active_weapon_index,
            "selected_counter_weapon": setup.opponent_weapon_index,
            "counter_selection_moved": False,
            "counter_selection_is_counter": True,
            "battle_counter_weapon": entered.opponent_weapon_index,
            "battle_created": entered.battle_created,
        }

    recorder.record_step(
        "native-battle-setup-select-counter-and-enter-battle",
        {
            "active_unit": attacker.name,
            "opponent_unit": defender.name,
            "active_position": [0, 0],
            "opponent_position": [1, 0],
            "did_move": False,
            "weapon_scan_order": "ascending native slot index",
        },
        select_counter_and_enter_battle,
    )

    def show_battle_scene() -> dict[str, object]:
        report = runtime.execute_battle_show_battle_scene(
            grid,
            primary_hit_die_roll=0,
            primary_critical_die_roll=99,
            counter_hit_die_roll=0,
            counter_critical_die_roll=99,
        )
        battle = stage.battle
        if battle is None:
            raise AssertionError("ordinary Battle state disappeared during showBattleScene")
        if report.counter_attack is None:
            raise AssertionError("native counter selection did not produce a reverse attack")
        return {
            "primary_weapon": battle.attack_weapon,
            "counter_weapon": battle.counter_weapon,
            "primary_hit": report.primary_attack.result.hit,
            "counter_hit": report.counter_attack.result.hit,
            "primary_damage": report.primary_attack.result.damage,
            "counter_damage": report.counter_attack.result.damage,
            "primary_ammo_after": attacker.ammo[battle.attack_weapon],
            "counter_ammo_after": defender.ammo[battle.counter_weapon],
            "primary_resources_consumed": battle.primary_weapon_resources_consumed,
            "counter_resources_consumed": battle.counter_weapon_resources_consumed,
            "animation_requested": report.animation_requested,
        }

    recorder.record_step(
        "ordinary-battle-build-primary-and-selected-npc-counter",
        {
            "primary_dice": [0, 99],
            "counter_dice": [0, 99],
        },
        show_battle_scene,
    )

    def finish_scene() -> dict[str, object]:
        report = runtime.finish_battle_scene()
        battle = stage.battle
        if battle is None:
            raise AssertionError("Battle state unexpectedly disappeared at finish callback")
        return {
            "opponent_countered": report.results.opponent_countered,
            "counter_result_applied": report.results.counter_application is not None,
            "selected_counter_weapon": battle.counter_weapon,
            "counter_result_damage": battle.counter_result.damage,
            "primary_hp_after": defender.current_hp,
            "counter_hp_after": attacker.current_hp,
            "did_attack": stage.did_attack,
            "turn_finished": stage.turn_finished_condition_signaled,
            "primary_counter_resource_guards": [
                battle.primary_weapon_resources_consumed,
                battle.counter_weapon_resources_consumed,
            ],
        }

    recorder.record_step(
        "battle-scene-finished-apply-both-results",
        {},
        finish_scene,
    )
    return recorder.to_jsonl(), runtime.state



def run_npc_single_target_battle_replay() -> tuple[str, RuntimeState]:
    """Replay the selected-target NPC ordinary-weapon path through turn finish."""
    runtime = HeadlessScenarioRuntime()
    attacker = runtime._unit("Legnus")
    attacker.cell_position = Position(10, 10)
    attacker.pilot_name = "Tiana"
    attacker.attack_type = 1
    attacker.attack_preference = 1
    attacker.move_pattern = 1
    attacker.repair_module = 0
    resolve_unit_info(attacker)
    attacker.current_energy = 5000
    attacker.action_gauge = 10000.0
    ammo = list(attacker.ammo)
    ammo[0] = 8
    attacker.ammo = tuple(ammo)

    attacker_pilot = runtime._pilot("Tiana")
    resolve_pilot_info(attacker_pilot)
    attacker_pilot.unit_name = attacker.name
    attacker_pilot.level = 11
    attacker_pilot.experience = 0
    attacker_pilot.will_power = 130
    attacker_pilot.will_power_change = 0
    attacker_pilot.faction = 0
    attacker_pilot.player_controlled = False
    attacker_pilot.pp_levels = (0,) * 15
    attacker_pilot.pp_flags = (0,) * 15
    attacker.current_hp = calculate_max_hp(runtime.state, attacker.name)

    opponent = runtime._unit("Inishiard")
    opponent.cell_position = Position(11, 10)
    opponent.attack_type = 1
    resolve_unit_info(opponent)
    opponent.current_hp = 100000
    opponent.current_energy = 1000
    opponent.min_hp = 0

    opponent_pilot = runtime._pilot("Luke")
    resolve_pilot_info(opponent_pilot)
    opponent_pilot.unit_name = opponent.name
    opponent_pilot.faction = 1
    opponent_pilot.level = 8
    opponent_pilot.experience = 700
    opponent_pilot.will_power = 91
    opponent_pilot.will_power_change = 0
    opponent_pilot.player_controlled = False
    opponent.pilot_name = opponent_pilot.name

    stage = runtime.state.stage
    stage.active_unit = attacker.name
    stage.live_units[:] = [attacker.name, opponent.name]
    stage.map_units[:] = [attacker.name, opponent.name]
    stage.is_resuming = False
    stage.active_weapon = None
    stage.opponent_unit = None
    stage.opponent_weapon = -1
    stage.did_attack = False
    stage.did_move = False
    stage.did_repair = False
    stage.turn_finished_condition_signaled = False

    grid = FieldTypeGrid(
        path="<npc-single-target-replay-fixture>",
        width=21,
        height=21,
        field_types=(1,) * (21 * 21),
    )
    origin = attacker.cell_position
    assert origin is not None
    document = parse_scenario(
        "<begin 1>\\n<end 1>\\n",
        "npc-single-target-replay",
    )

    recorder = DeterministicReplayRecorder(
        runtime.state,
        metadata={
            "scenario": "NPC ordinary single-target battle lifecycle",
            "fixture": "synthetic fixed-state combat slice",
            "target_selection": "native Map.battleExpectation: mobility and per-Unit scoring",
            "random_policy": "fixed primary hit=0 and critical=99; no generated RNG",
        },
    )

    def prepare_turn() -> dict[str, object]:
        report = runtime.prepare_active_unit_turn()
        return {
            "dispatch_selector": report.dispatch_selector,
            "player_controlled": report.player_controlled,
            "condition_prepared": report.wait_condition_prepared,
        }

    recorder.record_step(
        "prepare-npc-turn",
        {"active_unit": attacker.name},
        prepare_turn,
    )

    worker_holder: dict[str, object] = {}

    def execute_ai_turn() -> dict[str, object]:
        report = runtime.execute_non_player_turn_area_then_defensive_pp_fallback(
            [0] * (grid.width * grid.height),
            grid.width,
            grid.height,
            field_grid=grid,
            terrain_costs={1: (1, 1, 1)},
            full_force_random_value=0,
        )
        post = report.post_pp_action
        defensive = report.defensive_pp
        if post is None or defensive is None:
            raise AssertionError("native selected-target continuation was not reached")
        map_report = defensive.map_expectation_report
        if not isinstance(map_report, NativeMapBattleExpectationReport):
            raise AssertionError("native Map.battleExpectation: report was not produced")
        selected = map_report.selected_unit_report
        if selected is None or selected.opponent_unit_name is None:
            raise AssertionError("native Map expectation did not select an enemy Unit")
        return {
            "area_branch_continued": report.area_branch.ai_policy_continues,
            "evaluated_positions": len(map_report.evaluated_positions),
            "map_expectation_score": map_report.expectation.score,
            "selected_opponent": selected.opponent_unit_name,
            "selected_position": [map_report.selected_position.x, map_report.selected_position.y],
            "selected_weapon": selected.selected_weapon_index,
            "selected_incoming_weapon": selected.opponent_weapon_index,
            "game_stage_counter_weapon": runtime.state.stage.opponent_weapon,
            "action": post.action,
            "maybe_do_battle": post.maybe_do_battle_requested,
            "provoking_background_requested": post.provoking_background_requested,
            "turn_finished": runtime.state.stage.turn_finished_condition_signaled,
            "did_attack": runtime.state.stage.did_attack,
        }

    recorder.record_step(
        "run-non-player-turn-selected-target",
        {
            "active_unit": attacker.name,
            "live_unit_order": [attacker.name, opponent.name],
            "field_grid": {
                "width": grid.width,
                "height": grid.height,
                "field_types_sha256": hashlib.sha256(
                    bytes(grid.field_types)
                ).hexdigest(),
            },
            "full_force_random_value": 0,
        },
        execute_ai_turn,
    )

    def run_provoking_worker() -> dict[str, object]:
        worker = runtime.process_provoking(document)
        worker_holder["worker"] = worker
        return {
            "completed": worker.completed,
            "main_thread_callback_requested": worker.main_thread_callback_requested,
            "matched_event_lines": list(worker.matched_event_lines),
        }

    recorder.record_step(
        "process-provoking",
        {"scenario": "empty event slice"},
        run_provoking_worker,
    )

    def enter_battle() -> dict[str, object]:
        worker = worker_holder["worker"]
        handoff = runtime.continue_after_finished_provoking(
            worker,
            grid,
            primary_hit_die_roll=0,
            primary_critical_die_roll=99,
        )
        battle = runtime.state.stage.battle
        return {
            "dispatch_selector": handoff.finished_provoking.dispatch_selector,
            "battle_created": battle is not None,
            "awaiting_battle_scene_finish": handoff.awaiting_battle_scene_finish,
            "attack_weapon": None if battle is None else battle.attack_weapon,
            "counter_weapon": None if battle is None else battle.counter_weapon,
        }

    recorder.record_step(
        "finished-provoking-enter-battle",
        {
            "primary_hit_die_roll": 0,
            "primary_critical_die_roll": 99,
        },
        enter_battle,
    )

    recorder.record_step(
        "battle-scene-finished",
        {},
        lambda: {
            "turn_finished": runtime.finish_battle_scene().turn_finished_condition_signaled,
            "did_attack": runtime.state.stage.did_attack,
            "opponent_hp": opponent.current_hp,
        },
    )

    def finish_turn() -> dict[str, object]:
        report = runtime.finish_turn_before_user_touch(document)
        if report is None:
            raise AssertionError("finishTurn did not produce its report")
        return {
            "completed": report.completed,
            "awaiting_user_touch": report.awaiting_user_touch,
            "turn_results_shown": runtime.state.stage.turn_results_shown,
        }

    recorder.record_step(
        "finish-turn-before-user-touch",
        {},
        finish_turn,
    )
    recorder.record_step(
        "signal-user-touch",
        {},
        lambda: (
            runtime.signal_user_touch(),
            {"user_touch_ready": runtime.wait_for_user_touch()},
        )[1],
    )
    def finish_presentation() -> dict[str, object]:
        report = runtime.finish_turn_presentation(document)
        if report is None:
            raise AssertionError("finishTurn presentation did not produce its report")
        return {
            "battle_screen_cleared": report.battle_screen_cleared,
            "battle_music_stop_requested": report.battle_music_stop_requested,
            "event_flush_completed": report.event_flush.completed,
            "presentation_completed": runtime.state.stage.turn_presentation_completed,
        }

    recorder.record_step(
        "finish-turn-presentation",
        {},
        finish_presentation,
    )

    return recorder.to_jsonl(), runtime.state




def run_npc_targetless_move_pattern_replay() -> tuple[str, RuntimeState]:
    """Replay the native no-attackable-target fallback into MovePattern routing."""
    runtime = HeadlessScenarioRuntime()
    attacker = runtime._unit("Legnus")
    attacker.unit_info_name = "Legnus"
    resolve_unit_info(attacker)
    attacker.cell_position = Position(2, 2)
    attacker.pilot_name = "Tiana"
    # MovePattern 4 is a scenario #attr override; the other AI policy ivars
    # retain the native zero defaults from Unit initialization.
    attacker.move_pattern = 4
    attacker.target.kind = "region"
    attacker.target.region = Region(23, 23, 2, 2)
    attacker.current_energy = 5000
    attacker.action_gauge = 10000.0
    ammo = list(attacker.ammo)
    ammo[0] = 8
    attacker.ammo = tuple(ammo)

    attacker_pilot = runtime._pilot("Tiana")
    resolve_pilot_info(attacker_pilot)
    attacker_pilot.unit_name = attacker.name
    attacker_pilot.level = 11
    attacker_pilot.experience = 0
    attacker_pilot.will_power = 130
    attacker_pilot.will_power_change = 0
    attacker_pilot.faction = 0
    attacker_pilot.player_controlled = False
    attacker_pilot.pp_levels = (0,) * 15
    attacker_pilot.pp_flags = (0,) * 15
    attacker.current_hp = calculate_max_hp(runtime.state, attacker.name)

    opponent = runtime._unit("Inishiard")
    opponent.unit_info_name = "Tianerx Optimus"
    resolve_unit_info(opponent)
    opponent.cell_position = Position(27, 27)
    opponent.attack_preference = 2
    opponent.current_hp = 100000
    opponent.current_energy = 1000
    opponent.min_hp = 0
    opponent.attack_adjust = 11
    opponent.ammo = (4, 4, 4, 4, 4, -1)

    opponent_pilot = runtime._pilot("Luke")
    resolve_pilot_info(opponent_pilot)
    opponent_pilot.unit_name = opponent.name
    opponent_pilot.level = 8
    opponent_pilot.experience = 700
    opponent_pilot.will_power = 91
    opponent_pilot.will_power_change = 0
    opponent_pilot.faction = 1
    opponent_pilot.player_controlled = False

    stage = runtime.state.stage
    stage.active_unit = attacker.name
    stage.live_units[:] = [attacker.name, opponent.name]
    stage.map_units[:] = [attacker.name, opponent.name]
    stage.is_resuming = False
    stage.active_weapon = None
    # Simulate the stale opponentUnit left by a previous Battle; native
    # runNonPlayerTurn must clear it before discovering there is no target.
    stage.opponent_unit = opponent.name
    stage.opponent_weapon = -1
    stage.did_attack = False
    stage.did_move = False
    stage.did_repair = False
    stage.turn_finished_condition_signaled = False
    stage.battle = None

    grid = FieldTypeGrid(
        path="<npc-targetless-move-pattern-replay>",
        width=30,
        height=30,
        field_types=(1,) * (30 * 30),
    )
    document = parse_scenario(
        "<begin 1>\\n<end 1>\\n",
        "npc-targetless-move-pattern-replay",
    )
    recorder = DeterministicReplayRecorder(
        runtime.state,
        metadata={
            "scenario": "NPC targetless MovePattern fallback",
            "fixture": "synthetic 30x30 plain map, two faction-separated Units",
            "target_selection": "real native Map.battleExpectation:; active Unit has no in-range own weapon",
            "stale_previous_turn_opponent": opponent.name,
            "move_pattern": "4 / targetRegion",
            "random_policy": "no random PP rolls; full-force value fixed at zero",
        },
    )

    def prepare_turn() -> dict[str, object]:
        report = runtime.prepare_active_unit_turn()
        return {
            "dispatch_selector": report.dispatch_selector,
            "player_controlled": report.player_controlled,
            "condition_prepared": report.wait_condition_prepared,
        }

    recorder.record_step(
        "prepare-targetless-npc-turn",
        {"active_unit": attacker.name},
        prepare_turn,
    )

    def run_ai_fallback() -> dict[str, object]:
        report = runtime.execute_non_player_turn_area_then_defensive_pp_fallback(
            [1] * (grid.width * grid.height),
            grid.width,
            grid.height,
            field_grid=grid,
            full_force_random_value=0,
        )
        defensive = report.defensive_pp
        post = report.post_pp_action
        if defensive is None or defensive.map_expectation_report is None:
            raise AssertionError("native Map expectation was not connected")
        map_report = defensive.map_expectation_report
        if map_report.selected_unit_report is not None:
            raise AssertionError("unattackable enemy was retained as a selected target")
        if post is None or post.movement_pattern_selection is None:
            raise AssertionError("targetless MovePattern fallback was not executed")
        route = post.movement_pattern_route
        if route is None:
            raise AssertionError("native MovePattern approach-routing phase was not executed")
        return {
            "evaluated_positions": len(map_report.evaluated_positions),
            "map_opponent_selected": map_report.selected_unit_report is not None,
            "map_selected_position": (
                None if map_report.selected_position is None
                else [map_report.selected_position.x, map_report.selected_position.y]
            ),
            "action": post.action,
            "opponent": post.opponent_unit_name,
            "move_pattern": post.movement_pattern_selection.move_pattern,
            "selection_kind": post.movement_pattern_selection.selection_kind,
            "move_target": (
                None if post.movement_pattern_selection.selected_position is None
                else [
                    post.movement_pattern_selection.selected_position.x,
                    post.movement_pattern_selection.selected_position.y,
                ]
            ),
            "approach_position": (
                None if route.selected_approach_position is None
                else [route.selected_approach_position.x, route.selected_approach_position.y]
            ),
            "move_unit_requested": route.move_unit_requested_position is not None,
            "movement_waypoints": [
                [point.x, point.y] for point in post.movement_waypoints
            ],
            "maybe_do_battle": post.maybe_do_battle_requested,
            "turn_finished": stage.turn_finished_condition_signaled,
            "stage_opponent": stage.opponent_unit,
            "stale_opponent_cleared": stage.opponent_unit is None,
        }

    recorder.record_step(
        "native-map-expectation-to-targetless-movepattern",
        {
            "active_unit": attacker.name,
            "opponent": opponent.name,
            "active_position": [2, 2],
            "opponent_position": [27, 27],
            "target_region": [23, 23, 2, 2],
            "terrain_costs": "native FIELD_MOVEMENT_COSTS default table",
        },
        run_ai_fallback,
    )

    def finish_turn() -> dict[str, object]:
        report = runtime.finish_turn_before_user_touch(document)
        if report is None:
            raise AssertionError("finishTurn did not produce its report")
        return {
            "completed": report.completed,
            "awaiting_user_touch": report.awaiting_user_touch,
            "turn_results_shown": stage.turn_results_shown,
            "turn_finished": stage.turn_finished_condition_signaled,
        }

    recorder.record_step("finish-targetless-turn", {}, finish_turn)
    recorder.record_step(
        "signal-targetless-user-touch",
        {},
        lambda: (
            runtime.signal_user_touch(),
            {"user_touch_ready": runtime.wait_for_user_touch()},
        )[1],
    )
    def finish_presentation() -> dict[str, object]:
        report = runtime.finish_turn_presentation(document)
        if report is None:
            raise AssertionError("targetless finishTurn presentation did not produce its report")
        return {
            "battle_screen_cleared": report.battle_screen_cleared,
            "event_flush_completed": report.event_flush.completed,
            "turn_presentation_completed": stage.turn_presentation_completed,
        }

    recorder.record_step(
        "finish-targetless-presentation",
        {},
        finish_presentation,
    )
    return recorder.to_jsonl(), runtime.state

class DeterministicReplayTests(unittest.TestCase):
    def test_runtime_hash_sorts_maps_and_sets_but_preserves_native_list_order(self):
        first = RuntimeState()
        first.units["B"] = UnitState(name="B")
        first.units["A"] = UnitState(name="A")
        first.flags.update(("zeta", "alpha"))
        first.scene_events.append({"z": 2, "a": 1})

        second = RuntimeState()
        second.units["A"] = UnitState(name="A")
        second.units["B"] = UnitState(name="B")
        second.flags.update(("alpha", "zeta"))
        second.scene_events.append({"a": 1, "z": 2})

        self.assertEqual(runtime_state_sha256(first), runtime_state_sha256(second))

        first.stage.live_units[:] = ["A", "B"]
        second.stage.live_units[:] = ["B", "A"]
        self.assertNotEqual(runtime_state_sha256(first), runtime_state_sha256(second))

    def test_canonical_json_rejects_unknown_objects_instead_of_using_repr(self):
        with self.assertRaisesRegex(TypeError, "unsupported replay value"):
            canonical_replay_json(object())

    def test_stage01_destroyed_and_timer_slice_replays_byte_identically(self):
        first_log, first_state = run_stage01_event_slice()
        second_log, second_state = run_stage01_event_slice()

        self.assertEqual(first_log, second_log)
        self.assertEqual(
            runtime_state_sha256(first_state),
            runtime_state_sha256(second_state),
        )
        self.assertIn("stage01_destroyed_branch", first_state.flags)
        self.assertIn("stage01_time_branch", first_state.flags)
        self.assertEqual(first_state.stage.destroyed_units, ["Scout-1"])
        self.assertNotIn("Scout-1", first_state.stage.live_units)

        records = [json.loads(line) for line in first_log.splitlines()]
        self.assertEqual(records[0]["record"], "header")
        self.assertEqual(records[0]["schema"], "eustrath-headless-replay/v1")
        self.assertEqual(records[0]["step_count"], 5)
        self.assertEqual(
            [record["label"] for record in records[1:]],
            [
                "register-startup-events",
                "destroy-unpiloted-enemy",
                "flush-destroyed-event",
                "collect-timeelapsed-100",
                "flush-timer-event",
            ],
        )
        self.assertNotEqual(
            records[1]["before_state_sha256"],
            records[1]["after_state_sha256"],
        )
        self.assertTrue(any(record["events"] for record in records[1:]))

    def test_npc_area_attack_slice_replays_byte_identically(self):
        first_log, first_state = run_npc_area_attack_replay()
        second_log, second_state = run_npc_area_attack_replay()

        self.assertEqual(first_log, second_log)
        self.assertEqual(
            runtime_state_sha256(first_state),
            runtime_state_sha256(second_state),
        )
        self.assertTrue(first_state.stage.did_attack)
        self.assertTrue(first_state.stage.turn_finished_condition_signaled)
        self.assertTrue(first_state.stage.area_attack_resources_consumed)
        self.assertEqual(
            [result.unit_name for result in first_state.stage.area_attack_results],
            ["Inishiard", "PyroKnight", "HydroKnight"],
        )

        records = [json.loads(line) for line in first_log.splitlines()]
        self.assertEqual(records[0]["step_count"], 1)
        self.assertEqual(
            records[1]["label"],
            "execute-npc-area-weapon-branch",
        )
        self.assertNotEqual(
            records[1]["before_state_sha256"],
            records[1]["after_state_sha256"],
        )
        self.assertTrue(records[1]["events"])
        self.assertIsNone(records[1]["error"])



    def test_npc_reverse_counter_replays_byte_identically(self):
        first_log, first_state = run_npc_reverse_counter_replay()
        second_log, second_state = run_npc_reverse_counter_replay()

        self.assertEqual(first_log, second_log)
        self.assertEqual(
            runtime_state_sha256(first_state),
            runtime_state_sha256(second_state),
        )
        self.assertLessEqual(first_state.units["Tianerx Optimus"].current_hp, 2500)
        self.assertLessEqual(first_state.units["Inishiard"].current_hp, 2500)
        self.assertTrue(first_state.stage.did_attack)
        self.assertTrue(first_state.stage.turn_finished_condition_signaled)
        battle = first_state.stage.battle
        self.assertIsNotNone(battle)
        self.assertTrue(battle.primary_weapon_resources_consumed)
        self.assertTrue(battle.counter_weapon_resources_consumed)
        self.assertGreaterEqual(battle.counter_result.damage, 0)

        records = [json.loads(line) for line in first_log.splitlines()]
        self.assertEqual(records[0]["step_count"], 3)
        selection_result = dict(records[1]["result"]["$mapping"])
        scene_result = dict(records[2]["result"]["$mapping"])
        finish_result = dict(records[3]["result"]["$mapping"])
        self.assertGreaterEqual(selection_result["selected_counter_weapon"], 0)
        self.assertEqual(selection_result["counter_selection_moved"], False)
        self.assertEqual(selection_result["counter_selection_is_counter"], True)
        self.assertEqual(selection_result["selected_counter_weapon"], selection_result["battle_counter_weapon"])
        self.assertTrue(scene_result["primary_hit"])
        self.assertTrue(scene_result["counter_hit"])
        self.assertTrue(scene_result["primary_resources_consumed"])
        self.assertTrue(scene_result["counter_resources_consumed"])
        self.assertTrue(finish_result["opponent_countered"])
        self.assertTrue(finish_result["counter_result_applied"])
        self.assertLessEqual(finish_result["counter_hp_after"], 2500)
        self.assertLess(finish_result["primary_hp_after"], 2500)
        self.assertTrue(all(record["error"] is None for record in records[1:]))
        self.assertTrue(all(record["events"] for record in records[1:]))

    def test_npc_defensive_pp_choice_replays_byte_identically(self):
        first_log, first_state = run_npc_defensive_pp_replay()
        second_log, second_state = run_npc_defensive_pp_replay()

        self.assertEqual(first_log, second_log)
        self.assertEqual(
            runtime_state_sha256(first_state),
            runtime_state_sha256(second_state),
        )
        pilot = first_state.pilots["Tiana"]
        self.assertEqual(pilot.pp_flags[3], 1)
        self.assertEqual(pilot.temp_pp_flags[3], 1)
        self.assertEqual(pilot.pp_flags[1], 0)
        self.assertEqual(first_state.stage.opponent_weapon, -1)
        self.assertEqual(first_state.stage.opponent_unit, "Inishiard")

        records = [json.loads(line) for line in first_log.splitlines()]
        self.assertEqual(records[0]["step_count"], 2)
        result = dict(records[2]["result"]["$mapping"])
        self.assertEqual(result["action"], "attack_selected_opponent")
        self.assertEqual(result["selected_opponent"], "Inishiard")
        self.assertEqual(result["incoming_weapon_for_defense"], 0)
        self.assertEqual(result["defensive_branch"], "baseline_nonlethal")
        self.assertEqual(result["selected_pp_indices"], [3])
        self.assertEqual(result["battle_counter_weapon"], -1)
        self.assertTrue(result["maybe_do_battle"])
        self.assertTrue(all(record["error"] is None for record in records[1:]))
        self.assertTrue(all(record["events"] for record in records[1:]))

    def test_npc_single_target_battle_lifecycle_replays_byte_identically(self):
        first_log, first_state = run_npc_single_target_battle_replay()
        second_log, second_state = run_npc_single_target_battle_replay()

        self.assertEqual(first_log, second_log)
        self.assertEqual(
            runtime_state_sha256(first_state),
            runtime_state_sha256(second_state),
        )
        self.assertTrue(first_state.stage.turn_presentation_completed)
        self.assertTrue(first_state.stage.turn_finished_condition_signaled)
        self.assertLess(first_state.units["Inishiard"].current_hp, 100000)
        self.assertTrue(first_state.stage.turn_results_shown)

        records = [json.loads(line) for line in first_log.splitlines()]
        self.assertEqual(records[0]["step_count"], 8)
        self.assertEqual(
            [record["label"] for record in records[1:]],
            [
                "prepare-npc-turn",
                "run-non-player-turn-selected-target",
                "process-provoking",
                "finished-provoking-enter-battle",
                "battle-scene-finished",
                "finish-turn-before-user-touch",
                "signal-user-touch",
                "finish-turn-presentation",
            ],
        )
        ai_result = dict(records[2]["result"]["$mapping"])
        battle_result = dict(records[5]["result"]["$mapping"])
        self.assertEqual(ai_result["action"], "attack_selected_opponent")
        self.assertEqual(ai_result["selected_opponent"], "Inishiard")
        self.assertGreater(ai_result["evaluated_positions"], 0)
        self.assertIn("$float", ai_result["map_expectation_score"])
        self.assertIsInstance(float.fromhex(ai_result["map_expectation_score"]["$float"]), float)
        self.assertEqual(len(ai_result["selected_position"]), 2)
        self.assertTrue(all(isinstance(value, int) for value in ai_result["selected_position"]))
        self.assertGreaterEqual(ai_result["selected_weapon"], 0)
        self.assertEqual(ai_result["game_stage_counter_weapon"], -1)
        self.assertTrue(ai_result["provoking_background_requested"])
        self.assertTrue(battle_result["did_attack"])
        self.assertTrue(all(record["error"] is None for record in records[1:]))
        self.assertTrue(all(record["events"] for record in records[1:]))

    def test_npc_targetless_move_pattern_replays_byte_identically(self):
        first_log, first_state = run_npc_targetless_move_pattern_replay()
        second_log, second_state = run_npc_targetless_move_pattern_replay()

        self.assertEqual(first_log, second_log)
        self.assertEqual(
            runtime_state_sha256(first_state),
            runtime_state_sha256(second_state),
        )
        self.assertTrue(first_state.stage.turn_finished_condition_signaled)
        self.assertTrue(first_state.stage.turn_presentation_completed)
        self.assertIsNone(first_state.stage.opponent_unit)
        self.assertFalse(first_state.stage.did_attack)
        self.assertEqual(first_state.units["Legnus"].cell_position, Position(2, 2))

        records = [json.loads(line) for line in first_log.splitlines()]
        self.assertEqual(records[0]["step_count"], 5)
        self.assertEqual(
            [record["label"] for record in records[1:]],
            [
                "prepare-targetless-npc-turn",
                "native-map-expectation-to-targetless-movepattern",
                "finish-targetless-turn",
                "signal-targetless-user-touch",
                "finish-targetless-presentation",
            ],
        )
        result = dict(records[2]["result"]["$mapping"])
        self.assertGreater(result["evaluated_positions"], 0)
        self.assertFalse(result["map_opponent_selected"])
        self.assertIsNone(result["map_selected_position"])
        self.assertEqual(result["action"], "move_as_move_pattern")
        self.assertIsNone(result["opponent"])
        self.assertEqual(result["move_pattern"], 4)
        self.assertEqual(result["selection_kind"], "target_region")
        self.assertEqual(result["move_target"], [23, 23])
        self.assertEqual(result["approach_position"], [2, 2])
        self.assertFalse(result["move_unit_requested"])
        self.assertEqual(result["movement_waypoints"], [])
        self.assertTrue(result["maybe_do_battle"])
        self.assertTrue(result["turn_finished"])
        self.assertTrue(result["stale_opponent_cleared"])
        self.assertIsNone(result["stage_opponent"])
        reset = next(
            event for event in records[2]["events"]
            if dict(event["$mapping"]).get("type")
            == "native_non_player_turn_opponent_cleared"
        )
        reset_values = dict(reset["$mapping"])
        self.assertEqual(reset_values["previous_opponent"], "Inishiard")
        self.assertIsNone(reset_values["opponent_unit"])
        self.assertTrue(all(record["error"] is None for record in records[1:]))
        self.assertTrue(all(record["events"] for record in records[1:]))

    def test_failed_callback_is_recorded_and_re_raised_without_fabricated_events(self):
        state = RuntimeState()
        recorder = DeterministicReplayRecorder(state)
        before = runtime_state_sha256(state)

        def fail_closed():
            raise ValueError("required combat input is unresolved")

        with self.assertRaisesRegex(ValueError, "required combat input is unresolved"):
            recorder.record_step(
                "reject-unresolved-combat-input",
                {"opponent_weapon": None},
                fail_closed,
            )

        self.assertEqual(runtime_state_sha256(state), before)
        record = json.loads(recorder.to_jsonl().splitlines()[1])
        self.assertEqual(record["error"]["type"], "builtins.ValueError")
        self.assertEqual(
            record["error"]["message"],
            "required combat input is unresolved",
        )
        self.assertEqual(record["events"], [])


if __name__ == "__main__":
    unittest.main()
