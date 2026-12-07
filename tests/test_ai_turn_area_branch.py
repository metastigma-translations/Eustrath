from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import patch

from tools.ai_expectation import (
    NativeBattleExpectation,
    NativeBattleExpectationOfUnitReport,
    NativeMapBattleExpectationReport,
    NativeDefensivePPActionsReport,
)
from tools.mobility_map import MobilityMap
from tools.headless_runtime import NonPlayerTurnAreaAndDefensivePPReport
from tools.headless_runtime import HeadlessScenarioRuntime
from tools.runtime_state import Position, Region
from tools.unit_movement_stats import calculate_max_hp, resolve_unit_info
from tools.pilot_info import resolve_pilot_info
from tools.validate_maps import FieldTypeGrid
from tools.scenario_parser import parse_scenario


class NonPlayerTurnAreaAttackBranchTests(unittest.TestCase):
    def make_runtime(self, *, attack_preference: int = 2, move_pattern: int = 1):
        runtime = HeadlessScenarioRuntime()
        attacker = runtime._unit("Legnus")
        attacker.cell_position = Position(10, 10)
        attacker.pilot_name = "Tiana"
        attacker.attack_type = 2
        attacker.attack_preference = attack_preference
        attacker.move_pattern = move_pattern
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
            path="<ai-area-branch-test>",
            width=21,
            height=21,
            field_types=(1,) * (21 * 21),
        )
        rolls = {unit.name: (0, 99) for unit in targets}
        return runtime, attacker, targets, grid, rolls

    def execute(self, runtime, grid, rolls):
        return runtime.execute_non_player_turn_area_attack_branch(
            [0] * (21 * 21),
            21,
            21,
            field_grid=grid,
            rolls_by_target=rolls,
            terrain_costs={0: (1, 1, 1)},
        )

    def test_native_ai_area_branch_runs_big_bang_and_returns_after_signal(self):
        runtime, attacker, targets, grid, rolls = self.make_runtime()

        report = self.execute(runtime, grid, rolls)

        self.assertFalse(report.repair_branch.can_repair)
        self.assertTrue(report.pathfinding_preparation_requested)
        self.assertEqual(report.move_pattern, 1)
        self.assertEqual(report.attack_preference, 2)
        self.assertEqual(report.area_weapon_index, 5)
        self.assertEqual(report.area_weapon_id, 4)
        self.assertTrue(report.weapon_available)
        self.assertIsNotNone(report.aim_selection)
        self.assertTrue(report.aim_selection.selected)
        self.assertEqual(report.aim_selection.gain, 3)
        self.assertIsNotNone(report.area_attack)
        self.assertEqual(report.area_attack.area_weapon_id, 4)
        self.assertTrue(report.callback_returned_early)
        self.assertFalse(report.ai_policy_continues)
        self.assertTrue(runtime.state.stage.did_attack)
        self.assertTrue(runtime.state.stage.turn_finished_condition_signaled)
        self.assertEqual(
            runtime.state.stage.attack_area,
            Region(0, 0, 20, 20),
            "areaAttackByAI does not clear GameStage.attackArea",
        )
        self.assertTrue(runtime.state.stage.area_attack_resources_consumed)
        self.assertEqual(
            [record.unit_name for record in runtime.state.stage.area_attack_results],
            [unit.name for unit in targets],
        )
        methods = [
            event.get("method")
            for event in runtime.state.scene_events
            if event.get("method")
        ]
        self.assertNotIn(
            "FieldMapScreen.savePlayerPilot:",
            methods,
            "the AI area wrapper does not run the manual areaAttack save step",
        )
        self.assertIn("FieldMapScreen.showAreaAttackSceneByUnit:", methods)
        self.assertEqual(methods.count("Unit.areaWeaponIndex"), 2)
        self.assertLess(
            methods.index("Unit.canRepair"),
            methods.index("Map.getShortestPathFromUnit:"),
        )
        self.assertLess(
            methods.index("Unit.isWeaponAvailable:distance:moved:isCounter:"),
            methods.index("aimAreaAttackByAI:target:nil"),
        )
        self.assertLess(
            methods.index("aimAreaAttackByAI:target:nil"),
            methods.index("GameStage.activeWeapon"),
        )
        self.assertLess(
            methods.index("GameStage.activeWeapon"),
            methods.index("FieldMapScreen.showAreaAttackSceneByUnit:"),
        )
        self.assertLess(
            methods.index("FieldMapScreen.showAreaAttackSceneByUnit:"),
            methods.index("Unit.areaWeaponIndex", methods.index("FieldMapScreen.showAreaAttackSceneByUnit:")),
        )
        self.assertLess(
            methods.index("Unit.areaWeaponIndex", methods.index("FieldMapScreen.showAreaAttackSceneByUnit:")),
            methods.index("-[GameStage genericAreaAttackByUnit:weapon:isEvent:damage:]"),
        )
        self.assertLess(
            methods.index("-[GameStage genericAreaAttackByUnit:weapon:isEvent:damage:]"),
            methods.index("Unit.usedWeapon:"),
        )
        self.assertLess(
            methods.index("Unit.usedWeapon:"),
            methods.index("GameStage.didAttack"),
        )
        self.assertLess(
            methods.index("GameStage.didAttack"),
            methods.index("signalTurnFinished"),
        )

    def test_unavailable_area_ammo_leaves_callback_at_ai_policy_continuation(self):
        runtime, attacker, _targets, grid, rolls = self.make_runtime()
        ammo = list(attacker.ammo)
        ammo[-1] = 0
        attacker.ammo = tuple(ammo)

        report = self.execute(runtime, grid, rolls)

        self.assertFalse(report.weapon_available)
        self.assertIsNone(report.aim_selection)
        self.assertIsNone(report.area_attack)
        self.assertFalse(report.callback_returned_early)
        self.assertTrue(report.ai_policy_continues)
        self.assertFalse(runtime.state.stage.did_attack)
        self.assertFalse(runtime.state.stage.turn_finished_condition_signaled)
        methods = [
            event.get("method")
            for event in runtime.state.scene_events
            if event.get("method")
        ]
        self.assertNotIn("aimAreaAttackByAI:target:nil", methods)
        self.assertNotIn("areaAttackByAI:isEvent:damage:", methods)

    def test_native_aim_search_no_selection_continues_to_later_ai_policy(self):
        runtime, _attacker, targets, grid, rolls = self.make_runtime()
        runtime.state.stage.live_units[:] = [
            runtime.state.stage.active_unit,
            targets[0].name,
            targets[1].name,
        ]

        report = self.execute(runtime, grid, {
            targets[0].name: (0, 99),
            targets[1].name: (0, 99),
        })

        self.assertTrue(report.weapon_available)
        self.assertIsNotNone(report.aim_selection)
        self.assertFalse(report.aim_selection.selected)
        self.assertEqual(report.aim_selection.gain, 0)
        self.assertIsNone(report.area_attack)
        self.assertFalse(report.callback_returned_early)
        self.assertTrue(report.ai_policy_continues)
        self.assertFalse(runtime.state.stage.did_attack)
        self.assertFalse(runtime.state.stage.turn_finished_condition_signaled)

    def test_non_area_attack_preference_skips_area_weapon_gate(self):
        runtime, _attacker, _targets, grid, rolls = self.make_runtime(
            attack_preference=1
        )

        report = self.execute(runtime, grid, rolls)

        self.assertEqual(report.attack_preference, 1)
        self.assertEqual(report.area_weapon_index, -1)
        self.assertFalse(report.weapon_available)
        self.assertIsNone(report.aim_selection)
        self.assertTrue(report.ai_policy_continues)
        methods = [
            event.get("method")
            for event in runtime.state.scene_events
            if event.get("method")
        ]
        self.assertNotIn("Unit.areaWeaponIndex", methods)

    def test_zero_move_pattern_skips_attack_preference_and_area_weapon_checks(self):
        runtime, _attacker, _targets, grid, rolls = self.make_runtime(
            move_pattern=0
        )

        report = self.execute(runtime, grid, rolls)

        self.assertEqual(report.move_pattern, 0)
        self.assertIsNone(report.attack_preference)
        self.assertEqual(report.area_weapon_index, -1)
        self.assertFalse(report.callback_returned_early)
        self.assertTrue(report.ai_policy_continues)
        methods = [
            event.get("method")
            for event in runtime.state.scene_events
            if event.get("method")
        ]
        self.assertNotIn("Unit.attackPreference", methods)
        self.assertNotIn("Unit.areaWeaponIndex", methods)


    def test_area_fallback_runs_native_map_expectation_for_initial_and_temporary_pp_scores(self):
        runtime, _attacker, _targets, grid, _rolls = self.make_runtime(
            attack_preference=1
        )
        pilot = runtime.state.pilots["Tiana"]
        levels = [0] * 15
        for index in (9, 10, 12):
            levels[index] = 1
        pilot.pp_levels = tuple(levels)

        observed = []

        def score(state, unit_name, field_grid):
            self.assertEqual(unit_name, "Legnus")
            self.assertIs(field_grid, grid)
            p = state.pilots["Tiana"]
            temporary = tuple(i for i, flag in enumerate(p.temp_pp_flags) if flag)
            permanent = tuple(i for i, flag in enumerate(p.pp_flags) if flag)
            observed.append((temporary, permanent))
            value = (
                4.0 if not temporary
                else 3.0 if temporary == (9,)
                else 6.0 if temporary == (10,)
                else 5.5 if temporary == (12,)
                else -100.0
            )
            return type("MapExpectationStub", (), {
                "expectation": NativeBattleExpectation(value),
                "selected_position": Position(10, 10),
                "selected_unit_report": None,
                "evaluated_positions": (Position(10, 10),),
            })()

        with patch(
            "tools.headless_runtime.evaluate_native_map_battle_expectation",
            side_effect=score,
        ) as scorer:
            composed = runtime.execute_non_player_turn_area_then_defensive_pp_fallback(
                [0] * (grid.width * grid.height),
                grid.width,
                grid.height,
                field_grid=grid,
                terrain_costs={1: (1, 1, 1)},
            )

        self.assertTrue(composed.area_branch.ai_policy_continues)
        self.assertFalse(composed.area_branch.callback_returned_early)
        self.assertIsNotNone(composed.defensive_pp)
        report = composed.defensive_pp
        self.assertEqual(
            tuple(attempt.ability_index for attempt in report.attempts),
            (9, 10, 12),
        )
        self.assertEqual(report.activated_indices, (10,))
        self.assertEqual(report.initial_expectation.score, 4.0)
        self.assertEqual(report.final_expectation.score, 6.0)
        self.assertEqual(
            observed,
            [
                ((), ()),           # initial native Map expectation
                ((9,), (9,)),       # tempActPP sets both PP9 flag arrays
                ((10,), (10,)),     # tempActPP sets both PP10 flag arrays
                ((12,), (10, 12)),  # PP12 sees PP10 plus temporary PP12
            ],
        )
        self.assertEqual(scorer.call_count, 4)
        self.assertEqual(pilot.pp_flags[10], 1)
        self.assertEqual(pilot.pp_flags[9], 0)
        self.assertEqual(pilot.pp_flags[12], 0)
        self.assertEqual(pilot.temp_pp_flags, (0,) * 15)
        self.assertFalse(runtime.state.stage.turn_finished_condition_signaled)
        self.assertEqual(
            len([
                event for event in runtime.state.scene_events
                if event.get("type") == "non_player_turn_map_battle_expectation_evaluated"
            ]),
            4,
        )
        self.assertFalse(
            runtime.state.scene_events[-1]["map_expectation_evaluator_injected"]
        )

    def test_area_fallback_rejects_successful_early_return(self):
        runtime, _attacker, _targets, grid, rolls = self.make_runtime()
        area_report = self.execute(runtime, grid, rolls)
        self.assertTrue(area_report.callback_returned_early)
        with self.assertRaisesRegex(ValueError, "only reachable when the area branch continues"):
            runtime.execute_non_player_turn_defensive_pp_fallback(
                area_report,
                initial_expectation=NativeBattleExpectation(1.0),
                evaluate_candidate=lambda *_: NativeBattleExpectation(2.0),
            )

    def test_defensive_pp_sequence_can_load_map_from_runtime_map_directory(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        runtime, _attacker, _targets, grid, _rolls = self.make_runtime(
            attack_preference=1
        )
        area_report = self.execute(runtime, grid, {})
        pilot = runtime.state.pilots["Tiana"]
        levels = [0] * 15
        levels[9] = 1
        pilot.pp_levels = tuple(levels)

        with TemporaryDirectory() as directory:
            map_path = Path(directory) / "Stage01.fd"
            rows = [" ".join(["pl"] * grid.width) for _ in range(grid.height)]
            map_path.write_text("\n".join(rows), encoding="utf-8")
            runtime.map_directory = Path(directory)
            runtime.state.stage.map_data_filename = "Stage01"

            with patch(
                "tools.headless_runtime.evaluate_native_map_battle_expectation",
                side_effect=lambda state, unit, loaded_grid: type("MapExpectationStub", (), {
                    "expectation": NativeBattleExpectation(4.0 if not state.pilots["Tiana"].temp_pp_flags[9] else 5.0),
                    "selected_position": None,
                    "selected_unit_report": None,
                    "evaluated_positions": (),
                })(),
            ) as scorer:
                report = runtime.execute_non_player_turn_defensive_pp_fallback(
                    area_report
                )

        self.assertEqual(report.activated_indices, (9,))
        self.assertEqual(scorer.call_count, 2)
        self.assertEqual(scorer.call_args_list[0].args[2].width, grid.width)


    def test_composed_area_then_defensive_sequence_skips_pp_after_area_early_return(self):
        runtime, _attacker, _targets, grid, rolls = self.make_runtime()
        pilot = runtime.state.pilots["Tiana"]
        levels = [0] * 15
        levels[9] = 1
        pilot.pp_levels = tuple(levels)

        with patch("tools.headless_runtime.evaluate_native_map_battle_expectation") as scorer:
            report = runtime.execute_non_player_turn_area_then_defensive_pp_fallback(
                [0] * (grid.width * grid.height),
                grid.width,
                grid.height,
                field_grid=grid,
                rolls_by_target=rolls,
                terrain_costs={1: (1, 1, 1)},
            )

        self.assertTrue(report.area_branch.callback_returned_early)
        self.assertIsNone(report.defensive_pp)
        scorer.assert_not_called()
        self.assertTrue(runtime.state.stage.turn_finished_condition_signaled)


    def test_post_pp_selected_opponent_moves_then_requests_psychics_panel_and_battle(self):
        runtime, _attacker, _targets, grid, _rolls = self.make_runtime(
            attack_preference=1
        )
        area_report = self.execute(runtime, grid, {})
        active = runtime.state.units["Legnus"]
        active.cell_position = Position(0, 0)
        runtime.state.stage.map_units[:] = ["Legnus", "Enemy"]
        enemy = runtime.state.units.get("Enemy")
        if enemy is None:
            enemy = runtime._unit("Enemy")
        enemy.current_hp = 1000
        enemy.cell_position = Position(1, 1)

        mobility_map = MobilityMap(
            width=2,
            height=2,
            cell_mobility=(3, 2, 2, 1),
            backpointers=bytes((1, 2, 3, 2)),
            start=Position(0, 0),
        )
        selected_unit = NativeBattleExpectationOfUnitReport(
            unit_name="Legnus",
            queried_position=Position(1, 0),
            moved=True,
            expectation=NativeBattleExpectation(25.0),
            selected_weapon_index=2,
            opponent_unit_name="Enemy",
            opponent_weapon_index=1,
            own_attack_score=30.0,
            counter_attack_score=5.0,
        )
        map_report = NativeMapBattleExpectationReport(
            unit_name="Legnus",
            origin=Position(0, 0),
            mobility=2,
            movement_type=0,
            mobility_map=mobility_map,
            mobility_occupancy=bytes((1, 0, 0, 1)),
            unit_placed=bytes((0, 0, 0, 1)),
            queue_positions=(Position(0, 0), Position(1, 0)),
            evaluated_positions=(Position(0, 0), Position(1, 0)),
            selected_position=Position(1, 0),
            selected_unit_report=selected_unit,
            expectation=NativeBattleExpectation(25.0),
        )
        pp_report = NativeDefensivePPActionsReport(
            unit_name="Legnus",
            initial_expectation=NativeBattleExpectation(10.0),
            final_expectation=NativeBattleExpectation(25.0),
            attempts=(),
            map_expectation_report=map_report,
        )
        composed = NonPlayerTurnAreaAndDefensivePPReport(
            area_branch=area_report,
            defensive_pp=pp_report,
        )

        runtime.state.flags.add("sys_battledisagreed")
        runtime.state.stage.did_attack = True
        aim_stub = SimpleNamespace(
            native_return_value=True,
            pp0_level=1,
            is_first=True,
            baseline_hit_chance=30,
            candidate_hit_chance=70,
            native_score=25000,
            score_threshold=20000,
            selection_passed=True,
            skip_reason=None,
        )
        strengthen_stub = SimpleNamespace(
            native_return_value=False,
            pp2_level=0,
            lethal_candidate=None,
            hit_threshold=None,
            will_margin=None,
            will_threshold=None,
            selection_passed=False,
            skip_reason="base ppLevel[2] is not positive",
        )
        with (
            patch(
                "tools.headless_runtime.evaluate_native_ai_use_aim_against_unit",
                return_value=aim_stub,
            ) as aim_call,
            patch(
                "tools.headless_runtime.evaluate_native_ai_use_strengthen_against_unit",
                return_value=strengthen_stub,
            ) as strengthen_call,
            patch(
                "tools.headless_runtime.attack_expectation_with_weapon",
                return_value=SimpleNamespace(
                    calculation=SimpleNamespace(normal_damage=100, hit_chance=50),
                    defender_hp=1000,
                    lethal=False,
                    is_counter=False,
                    expectation_damage_value=100,
                    expectation_hit_chance=50,
                    accuracy_multiplier=1.2,
                    score=6000.0,
                ),
            ) as own_expectation_call,
            patch(
                "tools.headless_runtime.evaluate_native_ai_use_elude_and_fortify_against_unit",
                return_value=SimpleNamespace(
                    branch="baseline_nonlethal",
                    selected_pp_indices=(3,),
                    final_activation_results=((3, True),),
                ),
            ) as elude_call,
        ):
            report = runtime.execute_non_player_turn_post_pp_action(
                composed,
                field_grid=grid,
            )
        aim_call.assert_called_once_with(
            runtime.state, "Legnus", "Enemy", 2, grid, is_first=True
        )
        strengthen_call.assert_called_once_with(
            runtime.state, "Legnus", "Enemy", 2, grid
        )
        own_expectation_call.assert_called_once_with(
            runtime.state, "Legnus", "Enemy", 2, grid, is_counter=False
        )
        self.assertIsNotNone(report.ai_use_elude_fortify_expectation)
        self.assertEqual(report.ai_use_elude_fortify_expectation.score, 6000.0)
        elude_call.assert_called_once_with(
            runtime.state, "Legnus", "Enemy", 1, grid
        )
        self.assertIsNotNone(report.ai_use_elude_fortify_report)
        self.assertEqual(report.ai_use_elude_fortify_report.selected_pp_indices, (3,))
        self.assertIs(report.ai_use_aim_report, aim_stub)
        self.assertIs(report.ai_use_strengthen_report, strengthen_stub)

        self.assertEqual(report.action, "attack_selected_opponent")
        self.assertEqual(active.cell_position, Position(1, 0))
        self.assertTrue(report.logical_movement_applied)
        self.assertEqual(report.movement_waypoints, (Position(1, 0),))
        self.assertTrue(report.ai_use_full_force_requested)
        self.assertTrue(report.ai_use_psychics_requested)
        self.assertIsNotNone(report.ai_use_veto_report)
        assert report.ai_use_veto_report is not None
        self.assertFalse(report.ai_use_veto_report.native_return_value)
        self.assertEqual(report.ai_use_veto_report.skip_reason, "base ppLevel[4] is not positive")
        self.assertFalse(report.attack_panel_requested)
        self.assertTrue(report.provoking_background_requested)
        self.assertFalse(report.move_as_move_pattern_requested)
        self.assertEqual(report.wait_argument_u32, 0x33333333)
        self.assertEqual(runtime.state.stage.active_weapon, 2)
        self.assertEqual(runtime.state.stage.opponent_unit, "Enemy")
        self.assertEqual(runtime.state.stage.opponent_weapon, -1)
        self.assertTrue(runtime.state.stage.did_move)
        self.assertFalse(runtime.state.stage.turn_finished_condition_signaled)

        events = runtime.state.scene_events
        kinds = [event["type"] for event in events]
        first_new_event = kinds.index("unit_ai_use_full_force_requested")
        kinds = kinds[first_new_event:]
        expected = [
            "unit_ai_use_full_force_requested",
            "native_wait_requested",
            "map_focus_hidden_requested",
            "map_move_unit_to_cell_requested",
            "unit_position_updated",
            "game_stage_focus_active_unit_requested",
            "unit_ai_use_veto_completed",
            "unit_ai_use_aim_completed",
            "unit_ai_use_strengthen_completed",
            "unit_ai_elude_fortify_gate_evaluated",
            "unit_ai_use_elude_fortify_completed",
            "unit_ai_use_psychics_requested",
            "map_ui_end_user_turn_requested",
            "game_stage_maybe_do_battle_requested",
            "native_flag_removed",
            "native_background_selector_requested",
        ]
        positions = [kinds.index(kind) for kind in expected]
        self.assertEqual(positions, sorted(positions))
        psychic = next(e for e in events if e["type"] == "unit_ai_use_psychics_requested")
        # The call site passes struct +0x18 in r3 as opponentWeapon,
        # and copies struct +0x08 to the stack as withWeapon.
        self.assertEqual(psychic["opponentWeapon_argument"], 1)
        self.assertEqual(psychic["withWeapon_argument"], 2)
        self.assertEqual(
            psychic["opponentWeapon_argument"],
            report.selected_opponent_weapon_index,
        )
        self.assertEqual(
            psychic["withWeapon_argument"],
            report.selected_own_weapon_index,
        )
        self.assertTrue(psychic["aim_leaf_simulated"])
        self.assertTrue(psychic["strengthen_leaf_simulated"])
        self.assertTrue(psychic["elude_fortify_leaf_simulated"])
        self.assertEqual(psychic["elude_fortify_gate"], "own_attack_nonlethal")
        gate_event = next(
            event for event in events
            if event["type"] == "unit_ai_elude_fortify_gate_evaluated"
        )
        self.assertEqual(
            gate_event["method"],
            "Unit.attackExpectationWithWeapon:againstUnit:isCounter:",
        )
        self.assertFalse(gate_event["is_counter"])
        self.assertEqual(gate_event["expectation_score"], 6000.0)
        self.assertFalse(runtime.state.stage.did_attack)
        self.assertNotIn("sys_battledisagreed", runtime.state.flags)
        self.assertFalse(runtime.state.stage.turn_finished_condition_signaled)

    def test_post_pp_without_opponent_requests_move_pattern_and_maybe_battle(self):
        runtime, _attacker, _targets, grid, _rolls = self.make_runtime(
            attack_preference=1
        )
        area_report = self.execute(runtime, grid, {})
        active = runtime.state.units["Legnus"]
        origin = active.cell_position
        mobility_map = MobilityMap(
            width=2, height=2, cell_mobility=(2, 1, 1, 0),
            backpointers=bytes((1, 2, 3, 0)), start=origin,
        )
        map_report = NativeMapBattleExpectationReport(
            unit_name="Legnus",
            origin=origin,
            mobility=1,
            movement_type=0,
            mobility_map=mobility_map,
            mobility_occupancy=bytes((1, 0, 0, 0)),
            unit_placed=bytes((0, 0, 0, 0)),
            queue_positions=(origin,),
            evaluated_positions=(origin,),
            selected_position=None,
            selected_unit_report=None,
            expectation=NativeBattleExpectation(0.0),
        )
        pp_report = NativeDefensivePPActionsReport(
            unit_name="Legnus",
            initial_expectation=NativeBattleExpectation(0.0),
            final_expectation=NativeBattleExpectation(0.0),
            attempts=(),
            map_expectation_report=map_report,
        )
        composed = NonPlayerTurnAreaAndDefensivePPReport(area_report, pp_report)

        report = runtime.execute_non_player_turn_post_pp_action(
            composed,
            field_grid=grid,
        )

        self.assertEqual(report.action, "move_as_move_pattern")
        self.assertTrue(report.move_as_move_pattern_requested)
        self.assertIsNotNone(report.movement_pattern_selection)
        assert report.movement_pattern_selection is not None
        self.assertEqual(
            report.movement_pattern_selection.selection_kind,
            "highest_enemy_mobility",
        )
        self.assertEqual(
            report.movement_pattern_selection.selected_unit_name,
            "Inishiard",
            "first Map.unitList enemy keeps equal-mobility ties",
        )
        self.assertIsNotNone(report.movement_pattern_route)
        assert report.movement_pattern_route is not None
        self.assertEqual(
            report.movement_pattern_route.queue_positions,
            (Position(10, 10), Position(11, 10), Position(10, 11), Position(10, 9)),
        )
        self.assertEqual(
            report.movement_pattern_route.selected_approach_position,
            Position(10, 9),
        )
        self.assertEqual(
            report.movement_pattern_route.resolved_destination,
            Position(10, 8),
        )
        self.assertTrue(report.logical_movement_applied)
        self.assertEqual(report.movement_waypoints, (Position(10, 8),))
        self.assertTrue(
            any(
                event.get("type") == "unit_position_updated"
                for event in runtime.state.scene_events
            ),
            "the selected approach route must apply logical Unit positions",
        )
        self.assertFalse(report.ai_use_full_force_requested)
        self.assertFalse(report.ai_use_psychics_requested)
        self.assertFalse(report.attack_panel_requested)
        self.assertEqual(report.move_pattern_attack_panel_argument, 2)
        self.assertTrue(report.maybe_do_battle_requested)
        self.assertFalse(report.provoking_background_requested)
        self.assertEqual(active.cell_position, Position(10, 8))
        self.assertTrue(runtime.state.stage.did_move)
        self.assertEqual(report.wait_argument_u32, 0x33333333)
        self.assertTrue(report.turn_finished_condition_signaled)
        self.assertTrue(runtime.state.stage.turn_finished_condition_signaled)
        self.assertEqual(
            [event["method"] for event in runtime.state.scene_events
             if event.get("type") == "native_condition_signaled"],
            ["signalTurnFinished"],
        )
        event_types = [event["type"] for event in runtime.state.scene_events]
        self.assertIn("map_move_as_move_pattern_requested", event_types)
        self.assertIn("map_move_pattern_approach_selected", event_types)
        self.assertIn("map_move_unit_to_cell_requested", event_types)
        self.assertIn("map_move_unit_to_cell_completed", event_types)
        self.assertIn("field_map_focus_hidden_requested", event_types)
        self.assertIn("field_map_attack_panel_requested", event_types)
        panel_event = next(
            event for event in runtime.state.scene_events
            if event.get("type") == "field_map_attack_panel_requested"
        )
        self.assertEqual(panel_event["method"], "FieldMapScreen.showAttackPanel:")
        self.assertEqual(panel_event["argument"], 2)
        self.assertLess(
            event_types.index("map_move_unit_to_cell_completed"),
            event_types.index("field_map_attack_panel_requested"),
        )
        self.assertLess(
            event_types.index("field_map_attack_panel_requested"),
            event_types.index("map_ui_end_user_turn_requested"),
        )

    def test_post_pp_current_position_skips_wait_and_map_move(self):
        runtime, _attacker, _targets, grid, _rolls = self.make_runtime(
            attack_preference=1
        )
        area_report = self.execute(runtime, grid, {})
        active = runtime.state.units["Legnus"]
        origin = active.cell_position
        enemy = runtime._unit("Enemy")
        enemy.cell_position = Position(1, 1)
        runtime.state.stage.map_units[:] = ["Legnus", "Enemy"]
        mobility_map = MobilityMap(
            width=2, height=2, cell_mobility=(2, 1, 1, 0),
            backpointers=bytes((1, 2, 3, 0)), start=origin,
        )
        selected_unit = NativeBattleExpectationOfUnitReport(
            unit_name="Legnus",
            queried_position=origin,
            moved=False,
            expectation=NativeBattleExpectation(12.0),
            selected_weapon_index=0,
            opponent_unit_name="Enemy",
            opponent_weapon_index=2,
            own_attack_score=12.0,
            counter_attack_score=0.0,
        )
        map_report = NativeMapBattleExpectationReport(
            unit_name="Legnus", origin=origin, mobility=1, movement_type=0,
            mobility_map=mobility_map, mobility_occupancy=bytes((1, 0, 0, 1)),
            unit_placed=bytes((0, 0, 0, 1)), queue_positions=(origin,),
            evaluated_positions=(origin,), selected_position=origin,
            selected_unit_report=selected_unit,
            expectation=NativeBattleExpectation(12.0),
        )
        pp_report = NativeDefensivePPActionsReport(
            unit_name="Legnus", initial_expectation=NativeBattleExpectation(12.0),
            final_expectation=NativeBattleExpectation(12.0), attempts=(),
            map_expectation_report=map_report,
        )
        composed=NonPlayerTurnAreaAndDefensivePPReport(area_report,pp_report)

        report=runtime.execute_non_player_turn_post_pp_action(composed)

        self.assertEqual(report.action, "attack_selected_opponent")
        self.assertIsNone(report.wait_argument_u32)
        event_types=[e["type"] for e in runtime.state.scene_events]
        self.assertNotIn("native_wait_requested",event_types)
        self.assertNotIn("map_move_unit_to_cell_requested",event_types)
        self.assertNotIn("game_stage_focus_active_unit_requested",event_types)
        self.assertIn("unit_ai_use_psychics_requested",event_types)
        self.assertIn("game_stage_maybe_do_battle_requested",event_types)



    def test_post_pp_branch_runs_native_ai_use_full_force_when_random_word_is_injected(self):
        runtime, _attacker, _targets, grid, _rolls = self.make_runtime(
            attack_preference=1
        )
        area_report = self.execute(runtime, grid, {})
        active = runtime.state.units["Legnus"]
        pilot = runtime.state.pilots[active.pilot_name]
        levels = list(pilot.pp_levels)
        levels[5] = 2
        pilot.pp_levels = tuple(levels)
        flags = list(pilot.pp_flags)
        flags[5] = 0
        pilot.pp_flags = tuple(flags)
        active.attack_type = 1
        pilot.will_power = 100
        enemy = runtime._unit("Enemy")
        enemy.cell_position = Position(1, 1)
        active.cell_position = Position(0, 0)
        runtime.state.stage.map_units[:] = ["Legnus", "Enemy"]

        mobility_map = MobilityMap(
            width=2,
            height=2,
            cell_mobility=(3, 2, 2, 1),
            backpointers=bytes((1, 2, 3, 2)),
            start=Position(0, 0),
        )
        selected_unit = NativeBattleExpectationOfUnitReport(
            unit_name="Legnus",
            queried_position=Position(1, 0),
            moved=True,
            expectation=NativeBattleExpectation(25.0),
            selected_weapon_index=2,
            opponent_unit_name="Enemy",
            opponent_weapon_index=1,
            own_attack_score=30.0,
            counter_attack_score=5.0,
        )
        map_report = NativeMapBattleExpectationReport(
            unit_name="Legnus",
            origin=Position(0, 0),
            mobility=2,
            movement_type=0,
            mobility_map=mobility_map,
            mobility_occupancy=bytes((1, 0, 0, 1)),
            unit_placed=bytes((0, 0, 0, 1)),
            queue_positions=(Position(0, 0), Position(1, 0)),
            evaluated_positions=(Position(0, 0), Position(1, 0)),
            selected_position=Position(1, 0),
            selected_unit_report=selected_unit,
            expectation=NativeBattleExpectation(25.0),
        )
        pp_report = NativeDefensivePPActionsReport(
            unit_name="Legnus",
            initial_expectation=NativeBattleExpectation(10.0),
            final_expectation=NativeBattleExpectation(25.0),
            attempts=(),
            map_expectation_report=map_report,
        )
        composed = NonPlayerTurnAreaAndDefensivePPReport(area_report, pp_report)

        report = runtime.execute_non_player_turn_post_pp_action(
            composed,
            full_force_random_value=0,
        )

        self.assertIsNotNone(report.ai_use_full_force_report)
        self.assertTrue(report.ai_use_full_force_report.can_use_pp)
        self.assertEqual(report.ai_use_full_force_report.threshold, 3)
        self.assertEqual(report.ai_use_full_force_report.random_modulo, 0)
        self.assertTrue(report.ai_use_full_force_report.activated)
        self.assertEqual(pilot.pp_flags[5], 1)
        self.assertTrue(report.ai_use_full_force_requested)


    def test_one_call_composes_run_non_player_turn_through_maybe_do_battle(self):
        runtime, attacker, targets, grid, _rolls = self.make_runtime(
            attack_preference=1
        )
        attacker.current_hp = calculate_max_hp(runtime.state, attacker.name)
        enemy = targets[0]
        # Keep the selected attack in the native nonlethal caller-gate branch
        # so the conditional Elude/Fortify leaf is actually invoked.
        enemy.current_hp = 100000

        mobility_map = MobilityMap(
            width=21,
            height=21,
            cell_mobility=(0,) * (21 * 21),
            backpointers=bytes(21 * 21),
            start=attacker.cell_position,
        )
        selected_unit = NativeBattleExpectationOfUnitReport(
            unit_name=attacker.name,
            queried_position=attacker.cell_position,
            moved=False,
            expectation=NativeBattleExpectation(25.0),
            selected_weapon_index=0,
            opponent_unit_name=enemy.name,
            opponent_weapon_index=0,
            own_attack_score=30.0,
            counter_attack_score=5.0,
        )
        map_report = NativeMapBattleExpectationReport(
            unit_name=attacker.name,
            origin=attacker.cell_position,
            mobility=0,
            movement_type=0,
            mobility_map=mobility_map,
            mobility_occupancy=bytes(21 * 21),
            unit_placed=bytes(21 * 21),
            queue_positions=(attacker.cell_position,),
            evaluated_positions=(attacker.cell_position,),
            selected_position=attacker.cell_position,
            selected_unit_report=selected_unit,
            expectation=NativeBattleExpectation(25.0),
        )

        # Match the real playATurn prefix before invoking runNonPlayerTurn:
        # active-unit recovery, Pilot turn-PP cleanup, and action-flag reset.
        runtime.state.stage.is_resuming = False
        turn_start = runtime.prepare_active_unit_turn()
        self.assertEqual(turn_start.dispatch_selector, "runNonPlayerTurn")

        with patch(
            "tools.headless_runtime.evaluate_native_map_battle_expectation",
            return_value=map_report,
        ) as map_scorer:
            report = runtime.execute_non_player_turn_area_then_defensive_pp_fallback(
                [0] * (21 * 21),
                21,
                21,
                field_grid=grid,
                terrain_costs={1: (1, 1, 1)},
            )

        map_scorer.assert_called_once_with(runtime.state, attacker.name, grid)
        self.assertIsNotNone(report.area_branch)
        self.assertFalse(report.area_branch.callback_returned_early)
        self.assertTrue(report.area_branch.ai_policy_continues)
        self.assertFalse(report.area_branch.repair_branch.can_repair)
        self.assertEqual(report.area_branch.attack_preference, 1)
        self.assertIsNotNone(report.defensive_pp)
        self.assertEqual(report.defensive_pp.activated_indices, ())
        self.assertIs(report.defensive_pp.map_expectation_report, map_report)

        post = report.post_pp_action
        self.assertIsNotNone(post)
        self.assertEqual(post.action, "attack_selected_opponent")
        self.assertEqual(post.opponent_unit_name, enemy.name)
        self.assertEqual(post.selected_position, attacker.cell_position)
        self.assertFalse(post.logical_movement_applied)
        self.assertTrue(post.ai_use_full_force_requested)
        self.assertFalse(post.ai_use_full_force_report.activated)
        self.assertTrue(post.ai_use_psychics_requested)
        self.assertFalse(post.ai_use_veto_report.native_return_value)
        self.assertEqual(
            post.ai_use_aim_report.skip_reason,
            "base ppLevel[0] is not positive",
        )
        self.assertEqual(
            post.ai_use_strengthen_report.skip_reason,
            "base ppLevel[2] is not positive",
        )
        self.assertEqual(
            post.ai_use_elude_fortify_report.skip_reason,
            "base ppLevel[1] and ppLevel[3] are both nonpositive",
        )
        self.assertIsNotNone(post.ai_use_elude_fortify_expectation)
        self.assertFalse(post.ai_use_elude_fortify_expectation.is_counter)
        self.assertTrue(post.maybe_do_battle_requested)
        self.assertTrue(post.provoking_background_requested)
        self.assertFalse(post.turn_finished_condition_signaled)
        self.assertEqual(runtime.state.stage.active_weapon, 0)
        self.assertEqual(runtime.state.stage.opponent_unit, enemy.name)
        self.assertEqual(runtime.state.stage.opponent_weapon, -1)
        self.assertFalse(runtime.state.stage.did_attack)
        self.assertFalse(runtime.state.stage.turn_finished_condition_signaled)

        events = runtime.state.scene_events
        event_types = [event["type"] for event in events]
        expected_order = [
            "native_turn_dispatch_requested",
            "non_player_turn_pp_prefix_completed",
            "non_player_turn_repair_gate_evaluated",
            "non_player_turn_shortest_path_requested",
            "non_player_turn_attack_preference_read",
            "non_player_turn_defensive_pp_fallback_entered",
            "non_player_turn_map_battle_expectation_evaluated",
            "non_player_turn_defensive_pp_sequence_reported",
            "unit_ai_use_full_force_requested",
            "unit_ai_use_veto_completed",
            "unit_ai_use_aim_completed",
            "unit_ai_use_strengthen_completed",
            "unit_ai_elude_fortify_gate_evaluated",
            "unit_ai_use_elude_fortify_completed",
            "unit_ai_use_psychics_requested",
            "map_ui_end_user_turn_requested",
            "game_stage_maybe_do_battle_requested",
            "native_flag_removed",
            "native_background_selector_requested",
        ]
        positions = [event_types.index(kind) for kind in expected_order]
        self.assertEqual(positions, sorted(positions))
        background = next(
            event for event in events
            if event["type"] == "native_background_selector_requested"
        )
        self.assertEqual(background["selector"], "processProvoking")
        self.assertFalse(background["provoking_thread_simulated"])

        # Continue from maybeDoBattle through the already reconstructed worker
        # and main-thread callback handoff, then the ordinary battle/turn tail.
        active_pilot = runtime.state.pilots[attacker.pilot_name]
        active_pilot.faction = 0
        active_pilot.player_controlled = False
        active_pilot.will_power = 130
        active_pilot.will_power_change = 0
        attacker.action_gauge = 10000.0
        attacker.current_energy = 5000
        ammo = list(attacker.ammo)
        ammo[0] = 8
        attacker.ammo = tuple(ammo)

        opponent_pilot = runtime._pilot("Luke")
        resolve_pilot_info(opponent_pilot)
        opponent_pilot.unit_name = enemy.name
        opponent_pilot.faction = 1
        opponent_pilot.level = 8
        opponent_pilot.experience = 700
        opponent_pilot.will_power = 91
        opponent_pilot.will_power_change = 0
        enemy.pilot_name = opponent_pilot.name

        document = parse_scenario(
            "<begin 1>\n<end 1>\n",
            "non-player-turn-to-battle-lifecycle",
        )
        worker = runtime.process_provoking(document)
        self.assertTrue(worker.completed)
        self.assertTrue(worker.main_thread_callback_requested)
        self.assertEqual(worker.matched_event_lines, ())

        battle_handoff = runtime.continue_after_finished_provoking(
            worker,
            grid,
            primary_hit_die_roll=0,
            primary_critical_die_roll=99,
        )
        self.assertEqual(
            battle_handoff.finished_provoking.dispatch_selector,
            "enterBattle",
        )
        self.assertIsNotNone(battle_handoff.battle_scene)
        self.assertTrue(battle_handoff.awaiting_battle_scene_finish)
        battle = runtime.state.stage.battle
        self.assertIsNotNone(battle)
        self.assertEqual(battle.attack_unit, attacker.name)
        self.assertEqual(battle.opponent_unit, enemy.name)
        self.assertEqual(battle.attack_weapon, 0)
        self.assertEqual(battle.counter_weapon, -1)
        self.assertTrue(battle.primary_weapon_resources_consumed)
        self.assertFalse(battle.counter_weapon_resources_consumed)

        battle_callback = runtime.finish_battle_scene()
        self.assertTrue(battle_callback.turn_finished_condition_signaled)
        self.assertTrue(runtime.state.stage.did_attack)
        self.assertTrue(runtime.state.stage.turn_finished_condition_signaled)
        self.assertLess(enemy.current_hp, 100000)

        finish = runtime.finish_turn_before_user_touch(document)
        self.assertIsNotNone(finish)
        self.assertTrue(finish.completed)
        self.assertTrue(finish.awaiting_user_touch)
        self.assertEqual(finish.combat.branch.dispatch_selector, "finishBattle")
        self.assertTrue(runtime.state.stage.turn_results_shown)

        runtime.signal_user_touch()
        presentation = runtime.finish_turn_presentation(document)
        self.assertIsNotNone(presentation)
        self.assertTrue(presentation.battle_screen_cleared)
        self.assertTrue(presentation.battle_music_stop_requested)
        self.assertTrue(presentation.event_flush.completed)
        self.assertTrue(runtime.state.stage.turn_presentation_completed)

        lifecycle_types = [event["type"] for event in runtime.state.scene_events]
        ordered_lifecycle = [
            "native_background_selector_requested",
            "provoked_events_collected",
            "provoking_scene_events_flushed",
            "native_main_thread_selector_requested",
            "battle_initialized",
            "battle_show_battle_scene_started",
            "battle_primary_attack_result_built",
            "battle_primary_weapon_resources_consumed",
            "battle_animation_requested",
            "native_condition_signaled",
            "finish_battle_completed_from_finish_turn",
            "finish_turn_unit_accounting_applied",
            "turn_results_screen_show_requested",
            "finish_turn_waiting_for_user_touch",
            "turn_result_screen_hide_requested",
            "battle_music_stop_requested",
            "turn_presentation_completed",
        ]
        ordered_positions = [
            lifecycle_types.index(kind) for kind in ordered_lifecycle
        ]
        self.assertEqual(ordered_positions, sorted(ordered_positions))


if __name__ == "__main__":
    unittest.main()
