from __future__ import annotations

import unittest

from tools.ai_repair import (
    prepare_ai_repair_selection,
    select_ai_repair_action,
)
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


if __name__ == "__main__":
    unittest.main()
