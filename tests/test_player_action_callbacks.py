from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import patch

from tools.headless_runtime import HeadlessScenarioRuntime
from tools.pilot_info import resolve_pilot_info
from tools.player_action_callbacks import (
    UI_STATE_ARCH_THUNDER_AIM,
    UI_STATE_MASS_ATTACK_AIM,
    execute_focused_command_attack,
    execute_focused_command_finish_turn,
    execute_focused_command_heal,
    execute_focused_command_move,
    execute_focused_command_repair,
    execute_focused_command_use_ability,
    execute_map_ui_use_ability,
    begin_focused_area_attack_aim,
    prepare_focused_arch_thunder_aim_mode,
    update_focused_arch_thunder_aim,
    prepare_focused_mass_attack_aim_mode,
    update_focused_mass_attack_aim,
    execute_focused_command_area_attack,
    prepare_focused_player_battle_setup,
    select_focused_battle_weapon,
    execute_battle_setup_command_engage,
    execute_battle_setup_engage_battle,
    execute_player_maybe_do_battle,
)
from tools.runtime_state import (
    AttackAreaState,
    BattleState,
    PilotAbility,
    PilotState,
    Position,
    RuntimeState,
    UnitState,
)
from tools.unit_movement_stats import calculate_max_energy, calculate_max_hp, resolve_unit_info
from tools.validate_maps import FieldTypeGrid
from tools.weapon_info import OPTIMUS_TIANERX_WEAPONS
from tools.scenario_parser import parse_scenario


class FocusedPlayerActionCallbackTests(unittest.TestCase):
    def make_movement_runtime(self, *, position=Position(1, 1)):
        state = RuntimeState()
        state.units["Mover"] = UnitState(
            name="Mover",
            cell_position=position,
        )
        state.stage.active_unit = "Mover"
        state.stage.map_units[:] = ["Mover"]
        state.stage.did_move = False
        return HeadlessScenarioRuntime(state)

    def test_move_executes_reachable_route_and_only_then_sets_did_move(self):
        runtime = self.make_movement_runtime()

        report = execute_focused_command_move(
            runtime,
            [1] * 25,
            5,
            5,
            Position(2, 1),
            mobility=2,
            movement_type=0,
        )

        self.assertTrue(report.reachable)
        self.assertTrue(report.did_move)
        self.assertEqual(report.next_state, "FocusedMapUiStateUnitMoved")
        self.assertEqual(report.movement_path, (Position(2, 1),))
        self.assertEqual(runtime.state.units["Mover"].cell_position, Position(2, 1))
        self.assertTrue(runtime.state.stage.did_move)
        methods = [
            event.get("method")
            for event in runtime.state.scene_events
            if event.get("type") == "native_focused_player_command_step"
            and event.get("command") == "commandMove"
        ]
        self.assertLess(methods.index("-[Map canReachCell:]"), methods.index("-[FieldMapScreen disableUserInteraction]"))
        self.assertLess(methods.index("-[Map moveUnit:toCell:]"), methods.index("-[GameStage setDidMove:]"))
        self.assertLess(methods.index("-[GameStage setDidMove:]"), methods.index("-[FieldMapScreen enableUserInteraction]"))

    def test_move_rejects_unreachable_cell_without_changing_unit_or_did_move(self):
        runtime = self.make_movement_runtime()
        before = runtime.state.units["Mover"].cell_position

        report = execute_focused_command_move(
            runtime,
            [1] * 25,
            5,
            5,
            Position(3, 1),
            mobility=0,
            movement_type=0,
        )

        self.assertFalse(report.reachable)
        self.assertFalse(report.did_move)
        self.assertIsNone(report.next_state)
        self.assertEqual(runtime.state.units["Mover"].cell_position, before)
        self.assertFalse(runtime.state.stage.did_move)
        methods = [
            event.get("method")
            for event in runtime.state.scene_events
            if event.get("type") == "native_focused_player_command_step"
            and event.get("command") == "commandMove"
        ]
        self.assertNotIn("-[Map moveUnit:toCell:]", methods)
        self.assertNotIn("-[GameStage setDidMove:]", methods)

    def make_repair_state(self):
        state = RuntimeState()
        active = UnitState(
            name="Repairer",
            unit_info_name="Scout",
            current_hp=1000,
            min_hp=0,
            current_energy=100,
            pilot_name="Evelin",
            cell_position=Position(1, 1),
            move_pattern=1,
            attack_type=1,
            repair_module=1,
        )
        target = UnitState(
            name="Wounded",
            unit_info_name="Legnus",
            current_hp=500,
            min_hp=0,
            current_energy=100,
            pilot_name="Luke",
            cell_position=Position(2, 1),
        )
        active_pilot = PilotState(
            name="Evelin",
            level=2,
            experience=0,
            faction=0,
            will_power_change=7,
        )
        resolve_pilot_info(active_pilot)
        active_pilot.faction = 0
        flags = list(active_pilot.pp_flags)
        flags[6] = 1
        flags[5] = 1
        active_pilot.pp_flags = tuple(flags)
        target_pilot = PilotState(
            name="Luke",
            level=1,
            experience=0,
            faction=0,
        )
        resolve_pilot_info(target_pilot)
        target_pilot.faction = 0
        state.units[active.name] = active
        state.units[target.name] = target
        state.pilots[active_pilot.name] = active_pilot
        state.pilots[target_pilot.name] = target_pilot
        state.stage.active_unit = active.name
        state.stage.map_units[:] = [active.name, target.name]
        return state

    def test_repair_runs_repair_leaf_then_signals_turn_finished(self):
        state = self.make_repair_state()
        report = execute_focused_command_repair(state, "Wounded")

        self.assertGreater(report.repair_application.hp_restored, 0)
        self.assertGreater(state.units["Wounded"].current_hp, 500)
        self.assertTrue(state.stage.did_repair)
        self.assertTrue(report.turn_finished_condition_signaled)
        self.assertTrue(state.stage.turn_finished_condition_signaled)
        methods = [
            event.get("method")
            for event in state.scene_events
            if event.get("type") == "native_focused_player_command_step"
            and event.get("command") == "commandRepair"
        ]
        self.assertEqual(
            methods,
            [
                "-[FieldMapScreen endUserTurn]",
                "-[MapUiController focusedUnit]",
                "-[GameStage repairUnit:]",
                "-[GameStage signalTurnFinished]",
            ],
        )

    def test_finish_turn_ends_user_turn_then_signals_condition(self):
        state = RuntimeState()
        state.units["Active"] = UnitState(name="Active")
        state.stage.active_unit = "Active"
        state.stage.map_units[:] = ["Active"]
        state.stage.did_move = False
        state.stage.did_attack = False

        report = execute_focused_command_finish_turn(state)

        self.assertTrue(report.turn_finished_condition_signaled)
        self.assertTrue(state.stage.turn_finished_condition_signaled)
        self.assertFalse(state.stage.did_attack)
        self.assertEqual(
            report.requested_selectors,
            (
                "+[SoundManager soundManager]",
                "-[SoundManager playSound:]",
                "-[FieldMapScreen endUserTurn]",
                "-[GameStage signalTurnFinished]",
            ),
        )
        self.assertEqual(
            [
                event["method"]
                for event in state.scene_events
                if event.get("type") == "native_focused_player_command_step"
                and event.get("command") == "commandFinishTurn"
            ],
            [
                "+[SoundManager soundManager]",
                "-[SoundManager playSound:]",
                "-[FieldMapScreen endUserTurn]",
                "-[GameStage signalTurnFinished]",
            ],
        )
        completed = next(
            event for event in state.scene_events
            if event.get("type") == "native_player_finish_turn_command_completed"
        )
        self.assertFalse(completed["post_battle_result_presentation"])

    def test_finish_turn_button_runs_the_complete_turn_presentation_handoff(self):
        state = RuntimeState()
        unit = UnitState(
            name="Mover",
            cell_position=Position(4, 5),
            action_gauge=10000.0,
        )
        state.units[unit.name] = unit
        state.stage.active_unit = unit.name
        state.stage.live_units[:] = [unit.name]
        state.stage.map_units[:] = [unit.name]
        state.stage.did_move = True
        state.stage.did_attack = False
        state.stage.did_repair = False
        state.stage.active_weapon = None
        state.stage.turn_finished_condition_signaled = False
        runtime = HeadlessScenarioRuntime(state)
        document = parse_scenario(
            "<begin 1>\n<end 1>\n", "player-finish-turn-button"
        )

        command = execute_focused_command_finish_turn(state)
        self.assertTrue(command.turn_finished_condition_signaled)

        before_touch = runtime.finish_turn_before_user_touch(document)
        self.assertIsNotNone(before_touch)
        assert before_touch is not None
        self.assertTrue(before_touch.completed)
        self.assertTrue(before_touch.awaiting_user_touch)
        self.assertTrue(state.stage.turn_results_shown)
        self.assertFalse(state.stage.user_touch_condition_signaled)
        self.assertFalse(runtime.wait_for_user_touch())

        runtime.signal_user_touch()
        presentation = runtime.finish_turn_presentation(document)

        self.assertIsNotNone(presentation)
        assert presentation is not None
        self.assertTrue(presentation.event_flush.completed)
        self.assertTrue(state.stage.turn_presentation_completed)
        types = [event.get("type") for event in state.scene_events]
        self.assertLess(
            types.index("native_player_finish_turn_command_completed"),
            types.index("finish_turn_combat_branch_selected"),
        )
        self.assertLess(
            types.index("finish_turn_combat_branch_selected"),
            types.index("turn_results_screen_show_requested"),
        )
        self.assertLess(
            types.index("turn_results_screen_show_requested"),
            types.index("turn_result_screen_hide_requested"),
        )
        self.assertLess(
            types.index("turn_result_screen_hide_requested"),
            types.index("turn_presentation_completed"),
        )

    def test_finish_turn_rejects_duplicate_condition_signal(self):
        state = RuntimeState()
        state.units["Active"] = UnitState(name="Active")
        state.stage.active_unit = "Active"
        state.stage.map_units[:] = ["Active"]
        state.stage.turn_finished_condition_signaled = True
        before = len(state.scene_events)

        with self.assertRaisesRegex(ValueError, "already signaled"):
            execute_focused_command_finish_turn(state)

        self.assertEqual(len(state.scene_events), before)

    def test_heal_restores_target_by_pp11_and_pays_will_without_finishing_turn(self):
        state = self.make_repair_state()
        active = state.units["Repairer"]
        target = state.units["Wounded"]
        pilot = state.pilots["Evelin"]
        levels = list(pilot.pp_levels)
        levels[11] = 2
        pilot.pp_levels = tuple(levels)
        hp_before = target.current_hp
        resolve_unit_info(target)
        max_hp = calculate_max_hp(state, target.name)
        expected_hp = min(max_hp, hp_before + (max_hp * 3) // 10)
        will_before = pilot.will_power

        report = execute_focused_command_heal(state, "Wounded")

        self.assertEqual(report.ability_index, 11)
        self.assertEqual(report.ability_level, 2)
        self.assertEqual(report.hp_before, hp_before)
        self.assertEqual(report.hp_after, expected_hp)
        self.assertEqual(target.current_hp, expected_hp)
        self.assertEqual(report.hp_restored, expected_hp - hp_before)
        self.assertEqual(report.will_power_before, will_before)
        self.assertEqual(report.will_power_after, will_before - 5)
        self.assertEqual(pilot.will_power, will_before - 5)
        self.assertEqual(pilot.pp_flags[11], 0)
        self.assertEqual(report.wait_argument, 0x3FD33333)
        self.assertFalse(state.stage.turn_finished_condition_signaled)
        self.assertFalse(state.stage.did_repair)
        self.assertEqual(
            [
                event["method"]
                for event in state.scene_events
                if event.get("type") == "native_focused_player_command_step"
                and event.get("command") == "commandHeal"
            ],
            [
                "+[SoundManager soundManager]",
                "-[SoundManager playSound:]",
                "-[FieldMapScreen disableUserInteraction]",
                "_DLWaitTime",
                "-[GameStage healUnit:]",
                "-[FieldMapScreen showRepairAimingFromCell:toCell:]",
                "-[Unit restoreByAbility:]",
                "-[Unit maxHP]",
                "-[Unit repair:]",
                "-[Unit adjustHP:]",
                "-[Map includesUnit:]",
                "-[Map setEffect:]",
                "-[Map animateHPChangeForUnit:from:to:]",
                "-[GameStage activeUnit]",
                "-[Unit pilot]",
                "-[Pilot ppLevel:]",
                "-[Pilot activatePP:]",
                "-[FieldMapScreen unitStatusChanged:]",
                "-[FocusedMapUiController hideHealButton]",
                "-[MapUiController setFocusOnActiveUnit]",
                "-[FieldMapScreen enableUserInteraction]",
                "+[FocusedMapUiState stateUnitMenu]",
                "-[FocusedMapUiController changeToUiState:]",
            ],
        )
        complete = next(
            event for event in state.scene_events
            if event.get("type") == "native_player_heal_command_completed"
        )
        self.assertEqual(complete["heal_target"], "Wounded")
        self.assertEqual(complete["next_state"], "FocusedMapUiStateUnitMenu")

    def test_heal_preflights_pp11_will_before_changing_target_hp(self):
        state = self.make_repair_state()
        target = state.units["Wounded"]
        pilot = state.pilots["Evelin"]
        levels = list(pilot.pp_levels)
        levels[11] = 1
        pilot.pp_levels = tuple(levels)
        pilot.will_power = None
        before = (target.current_hp, tuple(state.scene_events))

        with self.assertRaisesRegex(ValueError, "Will power is unknown"):
            execute_focused_command_heal(state, "Wounded")

        self.assertEqual(target.current_hp, before[0])
        self.assertEqual(tuple(state.scene_events), before[1])

    def test_attack_selects_opponent_and_opens_panel_without_creating_battle(self):
        state = RuntimeState()
        state.units["Active"] = UnitState(name="Active", cell_position=Position(1, 1))
        state.units["Target"] = UnitState(name="Target", cell_position=Position(2, 1))
        state.stage.active_unit = "Active"
        state.stage.map_units[:] = ["Active", "Target"]
        state.stage.did_attack = False

        report = execute_focused_command_attack(state, "Target")

        self.assertEqual(state.stage.opponent_unit, "Target")
        self.assertIsNone(state.stage.battle)
        self.assertFalse(state.stage.did_attack)
        self.assertFalse(report.battle_created)
        self.assertEqual(report.attack_panel_argument, 0)
        self.assertEqual(
            report.requested_selectors[-3:],
            (
                "-[MapUiController focusedUnit]",
                "-[GameStage setOpponentUnit:]",
                "-[FieldMapScreen showAttackPanel:]",
            ),
        )

    def make_ability_state(self):
        state = RuntimeState()
        unit = UnitState(
            name="ActiveUnit",
            pilot_name="Tiana",
            map_name="Stage01",
            cell_position=Position(1, 1),
        )
        pilot = PilotState(name="Tiana")
        resolve_pilot_info(pilot)
        pilot.unit_name = unit.name
        pilot.pp_levels = (2,) * 15
        pilot.pp_flags = (0,) * 15
        pilot.will_power = 120
        state.units[unit.name] = unit
        state.pilots[pilot.name] = pilot
        state.stage.active_unit = unit.name
        state.stage.map_units[:] = [unit.name]
        return state

    def test_ability_panel_open_is_separate_from_selected_pp_activation(self):
        state = self.make_ability_state()

        panel = execute_focused_command_use_ability(state)
        self.assertTrue(panel.panel_requested)
        self.assertEqual(panel.sound_id, 0x1A)
        self.assertEqual(state.pilots["Tiana"].pp_flags, (0,) * 15)
        self.assertEqual(
            panel.requested_selectors[-2:],
            (
                "-[FieldMapScreen disableUserInteraction]",
                "-[FieldMapScreen showAbilityPanel:]",
            ),
        )

        result = execute_map_ui_use_ability(state, 0)
        self.assertEqual(result.ability_index, 0)
        self.assertEqual(state.pilots["Tiana"].pp_flags[0], 1)
        self.assertLess(result.activation.will_after, result.activation.will_before)
        self.assertTrue(result.interaction_resumed)
        self.assertEqual(
            result.requested_selectors,
            (
                "-[GameStage activeUnit]",
                "-[FieldMapScreen makeUnitVisible:]",
                "-[GameStage activePilot]",
                "-[Pilot activatePP:]",
                "-[GameStage activeUnit]",
                "-[FieldMapScreen unitStatusChanged:]",
                "_DLWaitTime",
                "-[FieldMapScreen resumeUserInteraction]",
            ),
        )

    def make_mass_attack_state(self):
        state = RuntimeState()
        active = UnitState(
            name="Legnus",
            unit_info_name="Legnus",
            cell_position=Position(10, 10),
            pilot_name="Player Pilot",
            current_energy=5000,
        )
        resolve_unit_info(active)
        active.ammo = tuple(-1 for _ in range(active.num_weapons or 0))
        state.units[active.name] = active
        state.pilots["Player Pilot"] = PilotState(
            name="Player Pilot",
            ability=PilotAbility(
                offense_power=50,
                defense_power=50,
                accuracy=50,
                dexterity=50,
                agility=50,
                wave_power=50,
                initial_will_power=100,
                min_critical=0,
            ),
            player_controlled=True,
            faction=0,
            level=10,
            will_power=100,
            pp_levels=(0,) * 15,
            pp_flags=(0,) * 15,
        )
        state.stage.active_unit = active.name
        state.stage.live_units[:] = [active.name]
        state.stage.did_move = False
        state.stage.did_attack = False
        state.stage.did_repair = False
        state.stage.turn_finished_condition_signaled = False
        return state

    def test_mass_attack_aim_mode_uses_map_controller_focus_and_recomputes(self):
        state = self.make_mass_attack_state()

        prepared = prepare_focused_mass_attack_aim_mode(state, Position(12, 12))
        self.assertEqual(prepared.area_weapon_id, 4)
        self.assertEqual(prepared.area_class_name if hasattr(prepared, "area_class_name") else prepared.attack_area.area_class_name, "BigBangAttackArea")
        self.assertEqual(prepared.attack_area.attack_position, Position(10, 10))
        self.assertEqual(prepared.focus_cell, Position(12, 12))
        self.assertEqual(state.map_controller_focus_cell, Position(12, 12))
        self.assertIs(state.map_effect_mass_attack_area, prepared.attack_area)
        self.assertEqual(state.field_screen_focus_cell, Position(12, 12))
        self.assertIsNone(state.stage.attack_area)

        moved = update_focused_mass_attack_aim(state, Position(13, 12))
        self.assertEqual(moved.focus_cell, Position(13, 12))
        self.assertEqual(state.map_controller_focus_cell, Position(13, 12))
        self.assertEqual(state.map_effect_mass_attack_area.aim_point, Position(13, 12))
        self.assertFalse(any(
            event.get("method") == "GameStage.setFocusCell:"
            for event in state.scene_events
        ))

    def test_mass_attack_confirmation_requires_live_selected_area_before_mutation(self):
        state = self.make_mass_attack_state()
        before = (
            state.stage.active_weapon,
            state.stage.did_attack,
            state.stage.turn_finished_condition_signaled,
            tuple(state.scene_events),
        )
        grid = FieldTypeGrid("<player-mass-attack>", 30, 30, (1,) * 900)
        with self.assertRaisesRegex(ValueError, "prepared effectView.massAttackArea"):
            execute_focused_command_area_attack(state, grid, {})
        self.assertEqual(
            (
                state.stage.active_weapon,
                state.stage.did_attack,
                state.stage.turn_finished_condition_signaled,
                tuple(state.scene_events),
            ),
            before,
        )

    def make_arch_thunder_state(self):
        state = RuntimeState()
        active = UnitState(
            name="Tianerx",
            unit_info_name="Tianerx Optimus",
            pilot_name="Tiana",
            cell_position=Position(10, 10),
            current_energy=1000,
            min_hp=0,
        )
        resolve_unit_info(active)
        state.units[active.name] = active
        active.current_energy = 1000
        active.ammo = tuple(-1 for _ in range(active.num_weapons or 0))
        pilot = PilotState(
            name="Tiana",
            ability=PilotAbility(
                offense_power=50,
                defense_power=50,
                accuracy=50,
                dexterity=50,
                agility=50,
                wave_power=50,
                initial_will_power=100,
                min_critical=0,
                pilot_exp=0,
            ),
            player_controlled=True,
            faction=0,
            level=10,
            experience=0,
            will_power=100,
            will_power_change=0,
            pp_levels=(0,) * 15,
            pp_flags=(0,) * 15,
            unit_name=active.name,
        )
        resolve_pilot_info(pilot)
        pilot.faction = 0
        pilot.kill_count = 0
        state.units[active.name] = active
        state.pilots[pilot.name] = pilot
        active.current_hp = calculate_max_hp(state, active.name)
        active.current_energy = calculate_max_energy(state, active.name)

        targets = []
        for name, position in (
            ("Legnus", Position(12, 10)),
            ("PyroKnight", Position(13, 10)),
            ("HydroKnight", Position(14, 10)),
            ("Inishiard", Position(16, 10)),
        ):
            unit = UnitState(
                name=name,
                unit_info_name=name,
                cell_position=position,
                current_hp=1000,
                min_hp=0,
                current_energy=500,
            )
            resolve_unit_info(unit)
            state.units[name] = unit
            unit.current_hp = calculate_max_hp(state, name)
            unit.current_energy = calculate_max_energy(state, name)
            unit.min_hp = 0
            targets.append(unit)

        state.stage.active_unit = active.name
        state.stage.live_units[:] = [active.name, *(unit.name for unit in targets)]
        state.stage.map_units[:] = [active.name, *(unit.name for unit in targets)]
        state.stage.active_weapon = None
        state.stage.did_move = False
        state.stage.did_attack = False
        state.stage.did_repair = False
        state.stage.turn_finished_condition_signaled = False
        state.stage.is_game_over = False
        return state, active, targets

    def test_arch_thunder_aim_reads_and_updates_field_screen_focus(self):
        state, active, _targets = self.make_arch_thunder_state()
        grid = FieldTypeGrid(
            path="<player-arch-thunder-aim>",
            width=21,
            height=21,
            field_types=(1,) * (21 * 21),
        )

        prepared = prepare_focused_arch_thunder_aim_mode(
            state, Position(12, 10), grid
        )

        self.assertEqual(prepared.weapon_index, 5)
        self.assertEqual(prepared.aim_range, 5)
        self.assertEqual(prepared.attack_range, 2)
        self.assertTrue(prepared.aim_cell_valid)
        self.assertTrue(prepared.area_attack_button_enabled)
        self.assertEqual(state.field_screen_focus_cell, Position(12, 10))
        self.assertEqual(state.map_controller_focus_cell, Position(12, 10))
        self.assertEqual(state.map_effect_arch_thunder_aim.focus_cell, Position(12, 10))
        self.assertIsNone(state.map_effect_mass_attack_area)
        self.assertIsNone(state.stage.attack_area)

        moved = update_focused_arch_thunder_aim(state, Position(13, 10), grid)

        self.assertEqual(moved.focus_cell, Position(13, 10))
        self.assertTrue(moved.aim_cell_valid)
        self.assertEqual(state.field_screen_focus_cell, Position(13, 10))
        self.assertEqual(state.map_controller_focus_cell, Position(13, 10))
        self.assertEqual(state.map_effect_arch_thunder_aim.focus_cell, Position(13, 10))
        focus_events = [
            event["method"]
            for event in state.scene_events
            if event.get("type") == "native_focused_player_command_step"
            and event.get("command") == "moveArchThunderFocus"
        ]
        self.assertEqual(
            focus_events,
            [
                "-[FocusedMapUiStateArchThunderAim moveFocusToCell:withController:]",
                "-[FocusedMapUiController moveFocusToCell:]",
                "-[FieldMapScreen setFocusOnCell:]",
                "-[MapEffectView setFocusCell:]",
                "-[FieldMapScreen updateFocusedCellInfo]",
            ],
        )

        beyond_overlay_range = update_focused_arch_thunder_aim(
            state, Position(16, 10), grid
        )
        self.assertGreater(
            abs(beyond_overlay_range.focus_cell.x - active.cell_position.x)
            + abs(beyond_overlay_range.focus_cell.y - active.cell_position.y),
            beyond_overlay_range.aim_range,
        )
        self.assertTrue(beyond_overlay_range.aim_cell_valid)
        self.assertTrue(beyond_overlay_range.area_attack_button_enabled)

        outside = update_focused_arch_thunder_aim(
            state, Position(21, 10), grid
        )
        self.assertFalse(outside.aim_cell_valid)
        self.assertFalse(outside.area_attack_button_enabled)

    def test_player_arch_thunder_confirmation_runs_native_area_and_finish_path(self):
        state, attacker, targets = self.make_arch_thunder_state()
        grid = FieldTypeGrid(
            path="<player-arch-thunder>",
            width=21,
            height=21,
            field_types=(1,) * (21 * 21),
        )
        aim = prepare_focused_arch_thunder_aim_mode(state, Position(12, 10), grid)
        self.assertTrue(aim.area_attack_button_enabled)
        aim = update_focused_arch_thunder_aim(state, Position(13, 10), grid)
        self.assertTrue(aim.area_attack_button_enabled)

        selected_targets = targets[:3]
        rolls = {unit.name: (0, 99) for unit in selected_targets}
        energy_before = attacker.current_energy

        report = execute_focused_command_area_attack(state, grid, rolls)

        self.assertEqual(report.area_weapon_id, 0)
        self.assertEqual(report.weapon_index, 5)
        self.assertEqual(report.focus_cell, Position(13, 10))
        self.assertEqual(report.area_turn.producer.aim_point, Position(13, 10))
        self.assertEqual(report.area_turn.producer.attack_range, 2)
        self.assertEqual(
            tuple(item.unit_name for item in report.area_turn.producer.targets),
            tuple(unit.name for unit in selected_targets),
        )
        self.assertEqual(state.arch_thunder_aim_point, Position(13, 10))
        self.assertEqual(state.field_screen_focus_cell, Position(13, 10))
        self.assertEqual(state.map_controller_focus_cell, Position(13, 10))
        self.assertEqual(state.stage.area_attack_resource_weapon, 5)
        self.assertEqual(state.stage.area_attack_resource_unit, attacker.name)
        self.assertEqual(report.area_turn.resources.energy_before, energy_before)
        self.assertEqual(report.area_turn.resources.energy_after, attacker.current_energy)
        self.assertEqual(attacker.current_energy, energy_before - 150)
        self.assertEqual(len(state.stage.area_attack_results), 3)
        self.assertTrue(state.stage.did_attack)
        self.assertIsNone(state.stage.attack_area)
        self.assertTrue(state.stage.area_attack_resources_consumed)
        self.assertTrue(state.stage.turn_finished_condition_signaled)

        started = next(
            event for event in state.scene_events
            if event.get("type") == "arch_thunder_attack_started"
        )
        self.assertEqual(started["aim_source"], "GameStage.fieldScreen.focusCell")
        completed = next(
            event for event in state.scene_events
            if event.get("type") == "native_player_arch_thunder_command_completed"
        )
        self.assertEqual(
            completed["target_order"],
            [unit.name for unit in selected_targets],
        )

        document = parse_scenario("<begin 1>\n<end 1>\n", "player-arch-thunder")
        finish_runtime = HeadlessScenarioRuntime(state)
        before_touch = finish_runtime.finish_turn_before_user_touch(document)
        self.assertIsNotNone(before_touch)
        assert before_touch is not None
        self.assertTrue(before_touch.completed)
        self.assertTrue(before_touch.awaiting_user_touch)
        self.assertTrue(state.stage.turn_results_shown)
        self.assertFalse(state.stage.area_attack_resources_consumed)
        self.assertEqual(state.stage.area_attack_results, [])
        self.assertFalse(finish_runtime.wait_for_user_touch())

        finish_runtime.signal_user_touch()
        presentation = finish_runtime.finish_turn_presentation(document)
        self.assertIsNotNone(presentation)
        assert presentation is not None
        self.assertTrue(presentation.event_flush.completed)
        self.assertTrue(state.stage.turn_presentation_completed)


    def test_selected_player_mass_attack_runs_native_generic_result_and_finish_path(self):
        runtime = HeadlessScenarioRuntime()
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
        attacker.current_hp = calculate_max_hp(runtime.state, attacker.name)
        attacker.current_energy = calculate_max_energy(runtime.state, attacker.name)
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
            unit.current_hp = calculate_max_hp(runtime.state, unit.name)
            unit.current_energy = calculate_max_energy(runtime.state, unit.name)
            unit.min_hp = 0
            unit.stored_item = None
            unit.stored_item_id = None
            targets.append(unit)

        state = runtime.state
        state.stage.active_unit = attacker.name
        state.stage.live_units[:] = [attacker.name, *(unit.name for unit in targets)]
        state.stage.active_weapon = None
        state.stage.did_move = False
        state.stage.did_attack = False
        state.stage.did_repair = False
        state.stage.turn_finished_condition_signaled = False
        state.stage.is_game_over = False

        prepare_focused_mass_attack_aim_mode(state, Position(12, 12))
        grid = FieldTypeGrid(
            path="<player-selected-mass-area>",
            width=21,
            height=21,
            field_types=(1,) * (21 * 21),
        )
        rolls = {unit.name: (0, 99) for unit in targets}
        energy_before = attacker.current_energy
        ammo_before = attacker.ammo

        report = execute_focused_command_area_attack(state, grid, rolls)

        self.assertEqual(report.area_weapon_id, 4)
        self.assertEqual(report.area_turn.producer.area_class_name, "BigBangAttackArea")
        self.assertIsNone(report.area_turn.producer.gain)
        self.assertEqual(
            tuple(item.unit_name for item in report.area_turn.producer.targets),
            tuple(unit.name for unit in targets),
        )
        self.assertEqual(len(state.stage.area_attack_results), 3)
        self.assertEqual(state.stage.area_attack_resource_weapon, 5)
        self.assertEqual(state.stage.area_attack_resource_unit, attacker.name)
        self.assertEqual(report.area_turn.resources.energy_before, energy_before)
        self.assertEqual(report.area_turn.resources.energy_after, attacker.current_energy)
        self.assertEqual(attacker.ammo[-1], ammo_before[-1] - 1)
        self.assertTrue(state.stage.did_attack)
        self.assertIsNone(state.stage.attack_area)
        self.assertTrue(state.stage.turn_finished_condition_signaled)
        produced = next(
            event for event in state.scene_events
            if event.get("type") == "player_mass_attack_results_produced"
        )
        self.assertEqual(
            produced["target_order"],
            [unit.name for unit in targets],
        )
        self.assertEqual(
            produced["aim_source"],
            "MapEffectView.massAttackArea.attackArea",
        )

        document = parse_scenario("<begin 1>\n<end 1>\n", "player-mass-attack")
        finish_runtime = HeadlessScenarioRuntime(state)
        before_touch = finish_runtime.finish_turn_before_user_touch(document)
        self.assertIsNotNone(before_touch)
        assert before_touch is not None
        self.assertTrue(before_touch.completed)
        self.assertTrue(before_touch.awaiting_user_touch)
        self.assertTrue(state.stage.turn_results_shown)
        self.assertFalse(state.stage.user_touch_condition_signaled)
        self.assertFalse(state.stage.area_attack_resources_consumed)
        self.assertEqual(state.stage.area_attack_results, [])
        self.assertFalse(finish_runtime.wait_for_user_touch())

        finish_runtime.signal_user_touch()
        presentation = finish_runtime.finish_turn_presentation(document)
        self.assertIsNotNone(presentation)
        assert presentation is not None
        self.assertTrue(presentation.event_flush.completed)
        self.assertTrue(state.stage.turn_presentation_completed)
        types = [event.get("type") for event in state.scene_events]
        self.assertLess(
            types.index("player_mass_attack_results_produced"),
            types.index("finish_turn_combat_branch_selected"),
        )
        self.assertLess(
            types.index("finish_turn_combat_branch_selected"),
            types.index("turn_results_screen_show_requested"),
        )
        self.assertLess(
            types.index("turn_results_screen_show_requested"),
            types.index("turn_result_screen_hide_requested"),
        )
        self.assertLess(
            types.index("turn_result_screen_hide_requested"),
            types.index("turn_presentation_completed"),
        )

    def test_mass_attack_confirmation_executes_selected_empty_area_and_signals_turn(self):
        state = self.make_mass_attack_state()
        prepare_focused_mass_attack_aim_mode(state, Position(25, 25))
        grid = FieldTypeGrid("<player-mass-attack>", 30, 30, (1,) * 900)

        report = execute_focused_command_area_attack(state, grid, {})

        self.assertEqual(report.area_weapon_id, 4)
        self.assertEqual(report.focus_cell, Position(25, 25))
        self.assertEqual(report.area_turn.producer.targets, ())
        self.assertTrue(report.area_turn.resources)
        self.assertTrue(state.stage.did_attack)
        self.assertIsNone(state.stage.attack_area)
        self.assertTrue(state.stage.area_attack_resources_consumed)
        self.assertTrue(state.stage.turn_finished_condition_signaled)
        event = next(
            event for event in state.scene_events
            if event.get("type") == "player_mass_attack_results_produced"
        )
        self.assertEqual(event["aim_source"], "MapEffectView.massAttackArea.attackArea")
        self.assertEqual(event["target_order"], [])
        selectors = [
            event["method"]
            for event in state.scene_events
            if event.get("type") == "native_focused_player_command_step"
            and event.get("command") == "commandAreaAttack:"
        ]
        self.assertEqual(
            selectors[-9:],
            [
                "-[UIButton isSelected]",
                "-[GameStage activeUnit]",
                "-[Unit areaWeaponId]",
                "-[MapUiController effectView]",
                "-[MapEffectView massAttackArea]",
                "-[MassAttackArea attackArea]",
                "-[GameStage setAttackArea:]",
                "-[GameStage endUserTurn]",
                "-[GameStage areaAttack]",
            ],
        )

    def test_area_attack_first_press_only_enters_the_native_aim_state(self):
        state = RuntimeState()
        state.units["Active"] = UnitState(name="Active")
        state.stage.active_unit = "Active"

        arch = begin_focused_area_attack_aim(state, 0)
        self.assertEqual(arch.next_state, UI_STATE_ARCH_THUNDER_AIM)
        self.assertFalse(any(
            event.get("method") == "GameStage.areaAttack"
            for event in state.scene_events
        ))

        mass = begin_focused_area_attack_aim(state, 4)
        self.assertEqual(mass.next_state, UI_STATE_MASS_ATTACK_AIM)
        self.assertFalse(state.stage.turn_finished_condition_signaled)


class PlayerBattleSetupCallbackTests(unittest.TestCase):
    @staticmethod
    def make_state():
        state = RuntimeState()
        active = UnitState(
            name="Tianerx",
            unit_info_name="Tianerx Optimus",
            pilot_name="Tiana",
            current_hp=1200,
            min_hp=0,
            current_energy=1000,
            cell_position=Position(0, 0),
            attack_type=3,
            attack_adjust=17,
        )
        opponent = UnitState(
            name="Defender",
            unit_info_name="Tianerx Optimus",
            pilot_name="Luke",
            current_hp=1000,
            min_hp=0,
            current_energy=1000,
            cell_position=Position(1, 0),
            attack_type=1,
            attack_adjust=11,
        )
        for unit in (active, opponent):
            resolve_unit_info(unit)
            unit.weapon_info_set = "tianerx_optimus"
            unit.num_weapons = len(OPTIMUS_TIANERX_WEAPONS)
            unit.ammo = (5,) * unit.num_weapons
        tiana = PilotState(
            name="Tiana",
            level=20,
            experience=0,
            will_power=160,
            faction=0,
            unit_name=active.name,
            pp_levels=(0,) * 15,
            pp_flags=(0,) * 15,
            temp_pp_flags=(0,) * 15,
        )
        luke = PilotState(
            name="Luke",
            level=20,
            experience=0,
            will_power=120,
            faction=1,
            unit_name=opponent.name,
            pp_levels=(0,) * 15,
            pp_flags=(0,) * 15,
            temp_pp_flags=(0,) * 15,
        )
        resolve_pilot_info(tiana)
        resolve_pilot_info(luke)
        tiana.faction = 0
        luke.faction = 1
        tiana.pp_levels = (0,) * 15
        luke.pp_levels = (0,) * 15
        tiana.pp_flags = (0,) * 15
        luke.pp_flags = (0,) * 15
        tiana.temp_pp_flags = (0,) * 15
        luke.temp_pp_flags = (0,) * 15
        state.units[active.name] = active
        state.units[opponent.name] = opponent
        state.pilots[tiana.name] = tiana
        state.pilots[luke.name] = luke
        state.stage.active_unit = active.name
        state.stage.opponent_unit = opponent.name
        state.stage.did_move = False
        state.stage.did_attack = True
        state.stage.did_repair = False
        state.stage.turn_finished_condition_signaled = False
        state.stage.map_units[:] = [active.name, opponent.name]
        return state, tiana, luke

    @staticmethod
    def field_grid():
        return FieldTypeGrid("<battle-setup>", 3, 1, (1, 1, 1))

    @staticmethod
    def weapon_choice(index, distance=1):
        return SimpleNamespace(
            weapon_index=index,
            distance=distance,
            normal_damage=120,
            hit_chance=85,
            energy_consumption=40,
        )

    def prepare(self, state):
        with (
            patch(
                "tools.player_action_callbacks.native_weapon_for_attack",
                side_effect=(self.weapon_choice(0), self.weapon_choice(-1)),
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
            return prepare_focused_player_battle_setup(state, self.field_grid())

    def test_setup_selects_native_default_weapons_and_assigns_ally_enemy_sides(self):
        state, _tiana, _luke = self.make_state()

        report = self.prepare(state)

        self.assertEqual(report.attacker_type, 0)
        self.assertEqual(report.ally_unit, "Tianerx")
        self.assertEqual(report.enemy_unit, "Defender")
        self.assertEqual(report.active_weapon_index, 0)
        self.assertEqual(report.opponent_weapon_index, -1)
        self.assertEqual(state.stage.active_weapon, 0)
        self.assertEqual(state.stage.opponent_weapon, -1)
        self.assertEqual(len(report.weapon_usable), len(OPTIMUS_TIANERX_WEAPONS))
        self.assertFalse(any(
            event.get("type") == "battle_initialized"
            for event in state.scene_events
        ))

    def test_select_weapon_updates_active_weapon_retained_for_engage(self):
        state, _tiana, _luke = self.make_state()
        report = self.prepare(state)
        self.assertTrue(report.weapon_usable[1])

        with (
            patch(
                "tools.player_action_callbacks.unit_is_weapon_available",
                return_value=True,
            ),
            patch(
                "tools.player_action_callbacks.unit_is_area_weapon",
                return_value=SimpleNamespace(is_area_weapon=False),
            ),
        ):
            selected = select_focused_battle_weapon(state, 1)

        self.assertTrue(selected.weapon_usable)
        self.assertEqual(state.stage.active_weapon, 1)
        setup_event = next(
            event for event in reversed(state.scene_events)
            if event.get("type") == "native_player_battle_setup_completed"
        )
        self.assertEqual(setup_event["ally_weapon_index"], 1)
        self.assertEqual(setup_event["active_weapon_index"], 1)

    def test_engage_runs_counter_psychic_chain_then_delays_battle_setup_finish(self):
        state, tiana, _luke = self.make_state()
        self.prepare(state)
        self.assertEqual(tiana.pp_flags, (0,) * 15)

        report = execute_battle_setup_command_engage(state, self.field_grid())

        self.assertFalse(report.battle_pp_active)
        self.assertEqual(report.active_battle_pp_indices, ())
        self.assertEqual(report.psychic_delay_seconds, 0.0)
        self.assertEqual(len(report.psychic_reports), 4)
        self.assertEqual(tiana.will_power, 160)
        self.assertFalse(any(
            event.get("type") == "pilot_pp_activated"
            for event in state.scene_events
        ))
        scheduled = next(
            event for event in reversed(state.scene_events)
            if event.get("type") == "native_player_battle_engage_scheduled"
        )
        self.assertEqual(scheduled["psychic_delay_seconds"], 0.0)
        self.assertFalse(any(
            event.get("type") == "battle_initialized"
            for event in state.scene_events
        ))

    def test_temporary_battle_pp_adds_native_one_second_engage_delay(self):
        state, tiana, _luke = self.make_state()
        self.prepare(state)

        def select_pp4(*_args):
            tiana.pp_levels = (0, 0, 0, 0, 1) + (0,) * 10
            tiana.pp_flags = (0, 0, 0, 0, 1) + (0,) * 10
            tiana.temp_pp_flags = (0, 0, 0, 0, 1) + (0,) * 10
            return SimpleNamespace(native_return_value=True)

        with patch(
            "tools.player_action_callbacks.evaluate_native_ai_use_veto_against_unit",
            side_effect=select_pp4,
        ):
            report = execute_battle_setup_command_engage(state, self.field_grid())

        self.assertTrue(report.battle_pp_active)
        self.assertEqual(report.active_battle_pp_indices, (4,))
        self.assertEqual(report.psychic_delay_seconds, 1.0)
        self.assertTrue(any(
            event.get("type") == "native_battle_ability_notification"
            and event.get("sound_id") == 0x27
            and event.get("wait_argument") == 0
            for event in state.scene_events
        ))
        enable = next(
            event for event in state.scene_events
            if event.get("type") == "native_delayed_selector_requested"
            and event.get("selector") == "enableUserInteraction"
        )
        self.assertEqual(enable["delay_seconds"], 1.0)

    def test_engage_battle_then_maybe_do_battle_schedules_provoking_worker(self):
        state, _tiana, _luke = self.make_state()
        self.prepare(state)
        execute_battle_setup_command_engage(state, self.field_grid())

        continuation = execute_battle_setup_engage_battle(state)
        self.assertEqual(continuation.maybe_do_battle_delay_seconds, 0.2)
        self.assertIsNone(state.stage.battle)

        state.flags.add("sys_battledisagreed")
        maybe = execute_player_maybe_do_battle(state)

        self.assertFalse(state.stage.did_attack)
        self.assertFalse(state.stage.turn_finished_condition_signaled)
        self.assertNotIn("sys_battledisagreed", state.flags)
        self.assertTrue(maybe.process_provoking_scheduled)
        self.assertTrue(any(
            event.get("type") == "native_background_selector_requested"
            and event.get("selector") == "processProvoking"
            for event in state.scene_events
        ))
        with self.assertRaisesRegex(ValueError, "already executed"):
            execute_player_maybe_do_battle(state)


    def test_player_attack_continues_through_provoking_and_real_battle_scene(self):
        state, tiana, luke = self.make_state()
        tiana.player_controlled = True
        luke.player_controlled = False
        state.stage.live_units[:] = ["Tianerx", "Defender"]
        runtime = HeadlessScenarioRuntime(state)

        execute_focused_command_attack(state, "Defender")
        self.prepare(state)
        engage = execute_battle_setup_command_engage(state, self.field_grid())
        self.assertEqual(engage.psychic_delay_seconds, 0.0)
        execute_battle_setup_engage_battle(state)
        maybe = execute_player_maybe_do_battle(state)
        self.assertTrue(maybe.process_provoking_scheduled)

        document = parse_scenario("", "<player-battle-handoff>")
        worker = runtime.process_provoking(document)
        self.assertTrue(worker.completed)
        handoff = runtime.continue_after_finished_provoking(
            worker,
            self.field_grid(),
            primary_hit_die_roll=0,
            primary_critical_die_roll=99,
        )

        self.assertEqual(
            handoff.finished_provoking.dispatch_selector,
            "enterBattle",
        )
        self.assertIsNotNone(handoff.battle_scene)
        self.assertTrue(handoff.awaiting_battle_scene_finish)
        battle = state.stage.battle
        self.assertIsNotNone(battle)
        self.assertFalse(battle.is_event)
        self.assertEqual(battle.attack_unit, "Tianerx")
        self.assertEqual(battle.opponent_unit, "Defender")

        finished = runtime.finish_battle_scene()
        self.assertTrue(finished.turn_finished_condition_signaled)
        self.assertTrue(state.stage.did_attack)
        self.assertTrue(state.stage.turn_finished_condition_signaled)


    def test_player_attack_callbacks_replace_previous_finished_battle(self):
        state, tiana, luke = self.make_state()
        tiana.player_controlled = True
        luke.player_controlled = False
        state.stage.live_units[:] = ["Tianerx", "Defender"]
        previous_battle = BattleState(
            attack_unit="PreviousAttacker",
            attack_weapon=0,
            opponent_unit="PreviousOpponent",
            counter_weapon=-1,
        )
        state.stage.battle = previous_battle
        runtime = HeadlessScenarioRuntime(state)

        execute_focused_command_attack(state, "Defender")
        setup = self.prepare(state)
        self.assertEqual(setup.active_weapon_index, 0)
        self.assertEqual(setup.opponent_weapon_index, -1)
        self.assertIs(state.stage.battle, previous_battle)

        execute_battle_setup_command_engage(state, self.field_grid())
        execute_battle_setup_engage_battle(state)
        maybe = execute_player_maybe_do_battle(state)
        self.assertTrue(maybe.process_provoking_scheduled)
        self.assertIs(state.stage.battle, previous_battle)

        document = parse_scenario("", "<player-reuse-previous-battle>")
        worker = runtime.process_provoking(document)
        self.assertTrue(worker.completed)
        self.assertIs(state.stage.battle, previous_battle)

        handoff = runtime.continue_after_finished_provoking(
            worker,
            self.field_grid(),
            primary_hit_die_roll=0,
            primary_critical_die_roll=99,
        )
        self.assertEqual(handoff.finished_provoking.dispatch_selector, "enterBattle")
        self.assertTrue(handoff.awaiting_battle_scene_finish)
        self.assertIsNot(state.stage.battle, previous_battle)
        self.assertEqual(state.stage.battle.attack_unit, "Tianerx")
        self.assertEqual(state.stage.battle.opponent_unit, "Defender")
        self.assertEqual(state.stage.battle.attack_weapon, 0)
        self.assertEqual(state.stage.battle.counter_weapon, -1)

        finished = runtime.finish_battle_scene()
        self.assertTrue(finished.turn_finished_condition_signaled)
        self.assertTrue(state.stage.did_attack)


if __name__ == "__main__":
    unittest.main()
