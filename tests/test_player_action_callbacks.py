from __future__ import annotations

import unittest

from tools.headless_runtime import HeadlessScenarioRuntime
from tools.pilot_info import resolve_pilot_info
from tools.player_action_callbacks import (
    UI_STATE_ARCH_THUNDER_AIM,
    UI_STATE_MASS_ATTACK_AIM,
    execute_focused_command_attack,
    execute_focused_command_move,
    execute_focused_command_repair,
    execute_focused_command_use_ability,
    execute_map_ui_use_ability,
    begin_focused_area_attack_aim,
)
from tools.runtime_state import (
    PilotState,
    Position,
    RuntimeState,
    UnitState,
)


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


if __name__ == "__main__":
    unittest.main()
