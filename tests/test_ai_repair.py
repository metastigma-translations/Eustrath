from __future__ import annotations

import unittest

from tools.ai_repair import (
    apply_game_stage_repair,
    prepare_ai_repair_selection,
    select_ai_repair_action,
)
from tools.headless_runtime import HeadlessScenarioRuntime
from tools.pilot_info import resolve_pilot_info
from tools.unit_movement_stats import calculate_max_hp
from tools.mobility_map import MobilityMap
from tools.runtime_state import PilotState, Position, RuntimeState, UnitState


class AIRepairSelectionTests(unittest.TestCase):
    WIDTH = 7
    HEIGHT = 7

    def make_unit(
        self,
        name: str,
        model: str,
        position: Position,
        *,
        hp: int = 1000,
        pilot: str | None,
        faction: int = 1,
        move_pattern: int = 1,
    ) -> UnitState:
        return UnitState(
            name=name,
            unit_info_name=model,
            current_hp=hp,
            min_hp=0,
            current_energy=100,
            pilot_name=pilot,
            cell_position=position,
            move_pattern=move_pattern,
        )

    def make_state(
        self,
        *,
        active_position: Position = Position(5, 5),
        candidates: tuple[tuple[str, Position, int, int], ...] = (
            ("Legnus-1", Position(3, 3), 1400, 1),
        ),
    ) -> RuntimeState:
        state = RuntimeState()
        active = self.make_unit(
            "Scout-AI", "Scout", active_position, pilot="AI Pilot"
        )
        state.units[active.name] = active
        state.pilots["AI Pilot"] = PilotState(
            name="AI Pilot", level=0, faction=1
        )
        for index, (name, position, hp, faction) in enumerate(candidates):
            pilot_name = f"Pilot {index}"
            unit = self.make_unit(
                name, "Legnus", position, hp=hp, pilot=pilot_name
            )
            state.units[name] = unit
            state.pilots[pilot_name] = PilotState(
                name=pilot_name, level=0, faction=faction
            )
        state.stage.active_unit = active.name
        state.stage.map_units[:] = [active.name] + [
            item[0] for item in candidates
        ]
        return state

    def make_map(
        self,
        scores: dict[tuple[int, int], int],
        *,
        start: Position = Position(5, 5),
        negative: tuple[tuple[int, int], ...] = (),
    ) -> MobilityMap:
        values = [0] * (self.WIDTH * self.HEIGHT)
        for (x, y), score in scores.items():
            values[y * self.WIDTH + x] = score
        for x, y in negative:
            values[y * self.WIDTH + x] = -1
        return MobilityMap(
            width=self.WIDTH,
            height=self.HEIGHT,
            cell_mobility=tuple(values),
            backpointers=bytes(self.WIDTH * self.HEIGHT),
            start=start,
        )

    def occupancy(self, *positions: Position) -> bytes:
        placed = bytearray(self.WIDTH * self.HEIGHT)
        for position in positions:
            placed[position.y * self.WIDTH + position.x] = 1
        return bytes(placed)

    def test_selects_highest_mobility_adjacent_cell_in_native_order(self):
        target = Position(3, 3)
        origin = Position(4, 3)
        blocked = Position(3, 4)
        state = self.make_state(
            active_position=origin,
            candidates=(("Legnus-1", target, 1400, 1),),
        )
        mobility = self.make_map(
            {
                (2, 3): 4,  # left
                (4, 3): 7,  # right; this is the actor's current cell
                (3, 2): 7,  # up; tie must retain right
                (3, 4): 9,  # down; blocked by another unit
                (3, 3): 0,  # candidate's own occupied cell
            },
            start=origin,
        )

        selection = select_ai_repair_action(
            state,
            mobility,
            self.occupancy(origin, target, blocked),
        )

        self.assertIsNotNone(selection)
        assert selection is not None
        self.assertEqual(selection.repair_unit_name, "Legnus-1")
        self.assertEqual(selection.destination, origin)
        self.assertFalse(selection.move_required)
        self.assertEqual(selection.destination_mobility, 7)
        # The caller's placement array is not mutated when the origin is freed.
        self.assertEqual(
            self.occupancy(origin, target, blocked)[origin.y * self.WIDTH + origin.x],
            1,
        )

    def test_left_neighbor_wins_four_way_tie(self):
        origin = Position(5, 5)
        target = Position(3, 3)
        state = self.make_state(
            active_position=origin,
            candidates=(("Legnus-1", target, 1400, 1),),
        )
        mobility = self.make_map(
            {
                (2, 3): 7,
                (4, 3): 7,
                (3, 2): 7,
                (3, 4): 7,
            },
            start=origin,
        )

        result = select_ai_repair_action(
            state,
            mobility,
            self.occupancy(origin, target),
        )

        self.assertIsNotNone(result)
        assert result is not None
        self.assertEqual(result.destination, Position(2, 3))

    def test_exactly_half_health_is_not_repairable(self):
        target = Position(3, 3)
        origin = Position(5, 5)
        state = self.make_state(
            active_position=origin,
            candidates=(("Legnus-1", target, 1750, 1),),
        )
        mobility = self.make_map({(2, 3): 3}, start=origin)

        result = select_ai_repair_action(
            state, mobility, self.occupancy(origin, target)
        )

        self.assertIsNone(result)

    def test_most_damaged_reachable_ally_wins_and_equal_health_keeps_first(self):
        origin = Position(5, 5)
        first = Position(2, 2)
        second = Position(4, 2)
        state = self.make_state(
            active_position=origin,
            candidates=(
                ("Legnus-1", first, 1400, 1),
                ("Legnus-2", second, 1400, 1),
            ),
        )
        mobility = self.make_map(
            {
                (1, 2): 5,
                (5, 2): 6,
            },
            start=origin,
        )

        result = select_ai_repair_action(
            state,
            mobility,
            self.occupancy(origin, first, second),
        )

        self.assertIsNotNone(result)
        assert result is not None
        self.assertEqual(result.repair_unit_name, "Legnus-1")

    def test_more_damaged_ally_replaces_previous_choice(self):
        origin = Position(5, 5)
        first = Position(2, 2)
        second = Position(4, 2)
        state = self.make_state(
            active_position=origin,
            candidates=(
                ("Legnus-1", first, 1500, 1),
                ("Legnus-2", second, 900, 1),
            ),
        )
        mobility = self.make_map(
            {(1, 2): 4, (5, 2): 8},
            start=origin,
        )

        result = select_ai_repair_action(
            state,
            mobility,
            self.occupancy(origin, first, second),
        )

        self.assertIsNotNone(result)
        assert result is not None
        self.assertEqual(result.repair_unit_name, "Legnus-2")
        self.assertEqual(result.destination, Position(5, 2))

    def test_ally_without_any_free_reachable_neighbour_does_not_block_later_ally(self):
        origin = Position(5, 5)
        blocked_target = Position(2, 2)
        usable_target = Position(4, 2)
        state = self.make_state(
            active_position=origin,
            candidates=(
                ("Legnus-1", blocked_target, 500, 1),
                ("Legnus-2", usable_target, 1400, 1),
            ),
        )
        mobility = self.make_map(
            {
                (1, 2): 0,
                (3, 2): 0,
                (2, 1): 0,
                (2, 3): 0,
                (5, 2): 4,
            },
            start=origin,
        )

        result = select_ai_repair_action(
            state,
            mobility,
            self.occupancy(
                origin,
                blocked_target,
                usable_target,
                Position(1, 2),
                Position(3, 2),
                Position(2, 1),
                Position(2, 3),
            ),
        )

        self.assertIsNotNone(result)
        assert result is not None
        self.assertEqual(result.repair_unit_name, "Legnus-2")

    def test_enemy_and_candidate_without_pilot_are_not_allies(self):
        origin = Position(5, 5)
        enemy_position = Position(2, 2)
        nil_pilot_position = Position(4, 2)
        state = self.make_state(
            active_position=origin,
            candidates=(
                ("Legnus-Enemy", enemy_position, 100, 2),
                ("Legnus-NoPilot", nil_pilot_position, 100, 1),
            ),
        )
        state.units["Legnus-NoPilot"].pilot_name = None
        mobility = self.make_map(
            {(1, 2): 5, (5, 2): 5},
            start=origin,
        )

        result = select_ai_repair_action(
            state,
            mobility,
            self.occupancy(origin, enemy_position, nil_pilot_position),
        )

        self.assertIsNone(result)

    def test_candidate_with_negative_cell_mobility_is_skipped(self):
        origin = Position(5, 5)
        target = Position(3, 3)
        state = self.make_state(
            active_position=origin,
            candidates=(("Legnus-1", target, 100, 1),),
        )
        mobility = self.make_map(
            {(2, 3): 6},
            start=origin,
            negative=((3, 3),),
        )

        result = select_ai_repair_action(
            state, mobility, self.occupancy(origin, target)
        )

        self.assertIsNone(result)

    def test_prepare_builds_native_ai_mobility_map_and_clears_own_cell(self):
        origin = Position(1, 1)
        target = Position(2, 1)
        state = self.make_state(
            active_position=origin,
            candidates=(("Legnus-1", target, 1400, 1),),
        )

        result = prepare_ai_repair_selection(
            state,
            [0] * (self.WIDTH * self.HEIGHT),
            self.WIDTH,
            self.HEIGHT,
            terrain_costs={0: (1, 1, 1)},
        )

        self.assertIsNotNone(result)
        assert result is not None
        self.assertEqual(result.repair_unit_name, "Legnus-1")
        self.assertEqual(result.destination, origin)
        self.assertFalse(result.move_required)

    def test_move_pattern_five_uses_zero_ai_mobility(self):
        origin = Position(1, 1)
        target = Position(2, 1)
        state = self.make_state(
            active_position=origin,
            candidates=(("Legnus-1", target, 1400, 1),),
        )
        state.units["Scout-AI"].move_pattern = 5

        result = prepare_ai_repair_selection(
            state,
            [0] * (self.WIDTH * self.HEIGHT),
            self.WIDTH,
            self.HEIGHT,
            terrain_costs={0: (1, 1, 1)},
        )

        self.assertIsNotNone(result)
        assert result is not None
        self.assertEqual(result.destination, origin)
        self.assertEqual(result.destination_mobility, 1)

    def test_unpiloted_active_unit_cannot_repair_another_pilot(self):
        origin = Position(5, 5)
        target = Position(3, 3)
        state = self.make_state(
            active_position=origin,
            candidates=(("Legnus-1", target, 100, 1),),
        )
        state.units["Scout-AI"].pilot_name = None
        mobility = self.make_map({(2, 3): 5}, start=origin)

        result = select_ai_repair_action(
            state,
            mobility,
            self.occupancy(origin, target),
        )

        self.assertIsNone(result)

    def test_unknown_non_nil_pilot_faction_fails_closed(self):
        origin = Position(5, 5)
        target = Position(3, 3)
        state = self.make_state(
            active_position=origin,
            candidates=(("Legnus-1", target, 100, 1),),
        )
        state.pilots["Pilot 0"].faction = None
        mobility = self.make_map({(2, 3): 5}, start=origin)

        with self.assertRaisesRegex(ValueError, "faction is unresolved"):
            select_ai_repair_action(
                state,
                mobility,
                self.occupancy(origin, target),
            )




class AIRepairExecutionTests(unittest.TestCase):
    def make_repair_state(
        self,
        *,
        repairer_model: str = "Scout",
        active_level: int = 2,
        active_faction: int = 0,
        target_level: int = 1,
        target_hp: int = 500,
        active_position: Position = Position(1, 1),
        target_position: Position = Position(2, 1),
    ) -> RuntimeState:
        state = RuntimeState()
        active = UnitState(
            name="Repairer",
            unit_info_name=repairer_model,
            current_hp=1000,
            min_hp=0,
            current_energy=100,
            pilot_name="Evelin",
            cell_position=active_position,
            move_pattern=1,
            attack_type=1,
            repair_module=1,
        )
        target = UnitState(
            name="Wounded",
            unit_info_name="Legnus",
            current_hp=target_hp,
            min_hp=0,
            current_energy=100,
            pilot_name="Luke",
            cell_position=target_position,
        )
        active_pilot = PilotState(
            name="Evelin",
            level=active_level,
            experience=0,
            faction=active_faction,
            will_power_change=7,
        )
        resolve_pilot_info(active_pilot)
        active_pilot.faction = active_faction
        flags = list(active_pilot.pp_flags)
        flags[6] = 1
        flags[5] = 1
        active_pilot.pp_flags = tuple(flags)
        target_pilot = PilotState(
            name="Luke",
            level=target_level,
            experience=0,
            faction=active_faction,
        )
        resolve_pilot_info(target_pilot)
        target_pilot.faction = active_faction
        state.units[active.name] = active
        state.units[target.name] = target
        state.pilots[active_pilot.name] = active_pilot
        state.pilots[target_pilot.name] = target_pilot
        state.stage.active_unit = active.name
        state.stage.map_units[:] = [active.name, target.name]
        return state

    def test_game_stage_repair_uses_half_amount_and_awards_native_repairs(self):
        state = self.make_repair_state()
        target_max_hp = calculate_max_hp(state, "Wounded")
        base_amount = 2 * 40 + target_max_hp // 10
        expected_amount = (base_amount + 1) // 2

        report = apply_game_stage_repair(state, "Wounded")

        self.assertEqual(report.repair_amount, expected_amount)
        self.assertFalse(report.advanced_repair_unit)
        self.assertEqual(report.hp_restored, expected_amount)
        self.assertEqual(state.units["Wounded"].current_hp, 500 + expected_amount)
        self.assertTrue(state.stage.did_repair)
        self.assertEqual(report.experience_base, expected_amount // 5)
        self.assertEqual(
            report.experience_gain,
            max(10, (expected_amount // 5) // 2),
        )
        self.assertEqual(report.will_power_change_before, 7)
        self.assertEqual(report.will_power_change_after, 9)
        self.assertEqual(report.pp_used_indices, (6,))
        self.assertEqual(state.pilots["Evelin"].pp_flags[6], 0)
        self.assertEqual(state.pilots["Evelin"].pp_flags[5], 1)
        self.assertTrue(any(
            event["type"] == "repair_aiming_requested"
            for event in state.scene_events
        ))
        self.assertEqual(state.scene_events[-1]["type"], "unit_status_changed")
        event_types = [event["type"] for event in state.scene_events]
        self.assertLess(
            event_types.index("repair_player_pilot_save_requested"),
            event_types.index("repair_experience_display_requested"),
        )
        self.assertLess(
            event_types.index("repair_experience_display_requested"),
            event_types.index("repair_will_triggered"),
        )
        self.assertLess(
            event_types.index("repair_will_triggered"),
            event_types.index("repair_pp_used"),
        )
        self.assertLess(
            event_types.index("repair_pp_used"),
            event_types.index("unit_status_changed"),
        )

    def test_advanced_repair_unit_receives_full_native_amount(self):
        state = self.make_repair_state(repairer_model="Huben Draknir")
        target_max_hp = calculate_max_hp(state, "Wounded")
        expected_amount = 2 * 40 + target_max_hp // 10

        report = apply_game_stage_repair(state, "Wounded")

        self.assertTrue(report.advanced_repair_unit)
        self.assertEqual(report.repair_amount, expected_amount)
        self.assertEqual(report.hp_restored, expected_amount)

    def test_repair_without_ally_pilot_does_not_award_exp_will_or_repair_pp(self):
        state = self.make_repair_state(active_faction=1)
        flags_before = state.pilots["Evelin"].pp_flags

        report = apply_game_stage_repair(state, "Wounded")

        self.assertGreater(report.hp_restored, 0)
        self.assertIsNone(report.experience_gain)
        self.assertIsNone(report.will_power_change_before)
        self.assertEqual(report.pp_used_indices, ())
        self.assertEqual(state.pilots["Evelin"].will_power_change, 7)
        self.assertEqual(state.pilots["Evelin"].pp_flags, flags_before)
        self.assertTrue(state.stage.did_repair)

    def test_full_hp_target_still_sets_did_repair_but_does_not_consume_repair_pp(self):
        state = self.make_repair_state(target_hp=calculate_max_hp(
            self.make_repair_state(), "Wounded"
        ))
        flags_before = state.pilots["Evelin"].pp_flags

        report = apply_game_stage_repair(state, "Wounded")

        self.assertEqual(report.hp_restored, 0)
        self.assertTrue(state.stage.did_repair)
        self.assertIsNone(report.experience_gain)
        self.assertEqual(report.pp_used_indices, ())
        self.assertEqual(state.pilots["Evelin"].pp_flags, flags_before)

    def test_map_repair_by_ai_executes_native_backpointer_movement_when_needed(self):
        state = self.make_repair_state(
            active_level=0,
            active_faction=1,
            target_hp=100,
            active_position=Position(1, 1),
            target_position=Position(4, 1),
        )
        runtime = HeadlessScenarioRuntime(state)

        result = runtime.execute_map_repair_by_ai(
            [0] * 49,
            7,
            7,
            terrain_costs={0: (1, 1, 1)},
        )

        self.assertTrue(result.repaired)
        self.assertTrue(result.selection.move_required)
        self.assertGreater(len(result.movement_path), 0)
        self.assertEqual(
            state.units["Repairer"].cell_position,
            result.selection.destination,
        )
        self.assertEqual(state.stage.did_repair, True)
        event_types = [event["type"] for event in state.scene_events]
        self.assertIn("unit_position_updated", event_types)
        self.assertIn("map_focus_cell_requested", event_types)

    def test_map_repair_by_ai_composes_selection_movement_and_repair(self):
        state = self.make_repair_state(
            active_level=0,
            active_faction=1,
            target_hp=100,
        )
        # The target is adjacent, so native Map.repairByAI: keeps the actor at
        # its current cell and proceeds directly to GameStage.repairUnit:.
        runtime = HeadlessScenarioRuntime(state)
        result = runtime.execute_map_repair_by_ai(
            [0] * 49,
            7,
            7,
            terrain_costs={0: (1, 1, 1)},
        )

        self.assertTrue(result.repaired)
        self.assertEqual(result.selection.repair_unit_name, "Wounded")
        self.assertFalse(result.selection.move_required)
        self.assertEqual(result.movement_path, ())
        self.assertEqual(result.repair.repair_unit_name, "Wounded")
        self.assertTrue(state.stage.did_repair)
        self.assertEqual(
            state.scene_events[-1]["type"],
            "map_repair_by_ai_completed",
        )

    def test_run_non_player_turn_repair_branch_signals_and_returns_after_success(self):
        state = self.make_repair_state(active_faction=1, target_hp=100)
        runtime = HeadlessScenarioRuntime(state)

        result = runtime.execute_non_player_turn_repair_branch(
            [0] * 49,
            7,
            7,
            terrain_costs={0: (1, 1, 1)},
        )

        self.assertTrue(result.can_repair)
        self.assertIsNotNone(result.repair_execution)
        self.assertTrue(result.repair_execution.repaired)
        self.assertTrue(result.turn_finished_condition_signaled)
        self.assertTrue(result.callback_returned_early)
        self.assertFalse(result.ai_policy_continues)
        self.assertTrue(state.stage.did_repair)
        self.assertTrue(state.stage.turn_finished_condition_signaled)
        event_types = [event["type"] for event in state.scene_events]
        self.assertLess(
            event_types.index("non_player_turn_repair_gate_evaluated"),
            event_types.index("map_repair_by_ai_completed"),
        )
        self.assertLess(
            event_types.index("map_repair_by_ai_completed"),
            event_types.index("native_condition_signaled"),
        )
        signal = state.scene_events[-1]
        self.assertEqual(signal["method"], "signalTurnFinished")
        self.assertEqual(signal["source"], "GameStage.runNonPlayerTurn")

    def test_run_non_player_turn_repair_branch_skips_map_when_module_is_absent(self):
        state = self.make_repair_state(active_faction=1, target_hp=100)
        state.units["Repairer"].repair_module = 0
        hp_before = state.units["Wounded"].current_hp
        runtime = HeadlessScenarioRuntime(state)

        result = runtime.execute_non_player_turn_repair_branch(
            [0] * 49,
            7,
            7,
            terrain_costs={0: (1, 1, 1)},
        )

        self.assertFalse(result.can_repair)
        self.assertIsNone(result.repair_execution)
        self.assertFalse(result.turn_finished_condition_signaled)
        self.assertFalse(result.callback_returned_early)
        self.assertTrue(result.ai_policy_continues)
        self.assertFalse(state.stage.turn_finished_condition_signaled)
        self.assertEqual(state.units["Wounded"].current_hp, hp_before)
        event_types = [event["type"] for event in state.scene_events]
        self.assertIn("non_player_turn_repair_gate_evaluated", event_types)
        self.assertNotIn("map_repair_by_ai_no_target", event_types)
        self.assertNotIn("map_repair_by_ai_completed", event_types)
        self.assertNotIn("native_condition_signaled", event_types)

    def test_run_non_player_turn_repair_branch_continues_when_no_ally_needs_repair(self):
        state = self.make_repair_state(active_faction=1)
        state.units["Wounded"].current_hp = calculate_max_hp(state, "Wounded")
        runtime = HeadlessScenarioRuntime(state)

        result = runtime.execute_non_player_turn_repair_branch(
            [0] * 49,
            7,
            7,
            terrain_costs={0: (1, 1, 1)},
        )

        self.assertTrue(result.can_repair)
        self.assertIsNotNone(result.repair_execution)
        self.assertFalse(result.repair_execution.repaired)
        self.assertFalse(result.turn_finished_condition_signaled)
        self.assertFalse(result.callback_returned_early)
        self.assertTrue(result.ai_policy_continues)
        self.assertFalse(state.stage.turn_finished_condition_signaled)
        event_types = [event["type"] for event in state.scene_events]
        self.assertIn("map_repair_by_ai_no_target", event_types)
        self.assertNotIn("native_condition_signaled", event_types)


if __name__ == "__main__":
    unittest.main()
