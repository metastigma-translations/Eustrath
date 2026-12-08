from __future__ import annotations

import unittest

from tools.event_dispatch import (
    EVENT_CONDITION_IDS,
    UnsupportedEventMatch,
    collect_pair_events,
    collect_destroyed_events,
    collect_moved_events,
    collect_timeelapsed_events,
    noun_matches_unit,
)
from tools.runtime_state import PilotState, Position, RuntimeState, UnitState


class EventDispatchTests(unittest.TestCase):
    def setUp(self) -> None:
        self.state = RuntimeState()
        self.state.units["Hero"] = UnitState(name="Hero", pilot_name="AllyPilot")
        self.state.units["Enemy"] = UnitState(name="Enemy", pilot_name="EnemyPilot")
        self.state.units["Unpiloted"] = UnitState(name="Unpiloted")
        self.state.pilots["AllyPilot"] = PilotState(name="AllyPilot", faction=0)
        self.state.pilots["EnemyPilot"] = PilotState(name="EnemyPilot", faction=1)

    @staticmethod
    def event(predicate: str, subject: dict[str, str], obj: dict[str, str] | None, line: int = 1):
        return {
            "source_line": line,
            "predicate": predicate,
            "condition_id": EVENT_CONDITION_IDS[predicate],
            "subject": subject,
            "object": obj,
        }

    def test_exact_unit_pair_uses_native_callback_argument_order(self) -> None:
        event = self.event(
            "attacked", {"kind": "unit", "value": "Enemy"},
            {"kind": "unit", "value": "Hero"},
        )
        self.state.stage.event_set.append(event)
        # In native collectAttackedWithSubject:object:, the GameEvent.subject
        # noun is compared against callback object, and GameEvent.object
        # against callback subject.
        matched = collect_pair_events(self.state, "attacked", "Hero", "Enemy")
        self.assertEqual(matched, [event])
        self.assertEqual(self.state.stage.scene_event_queue, [event])

    def test_missed_and_killed_use_their_native_pair_collectors(self) -> None:
        for predicate in ("missed", "killed"):
            event = self.event(
                predicate,
                {"kind": "unit", "value": "Enemy"},
                {"kind": "unit", "value": "Hero"},
            )
            self.state.stage.event_set.append(event)
            self.assertEqual(
                collect_pair_events(self.state, predicate, "Hero", "Enemy"),
                [event],
            )
            self.state.stage.scene_event_queue.clear()
            self.state.stage.event_set.clear()

    def test_pilot_noun_matches_the_unit_that_carries_that_pilot(self) -> None:
        event = self.event(
            "foughtwith", {"kind": "pilot", "value": "EnemyPilot"},
            {"kind": "unit", "value": "Hero"},
        )
        self.state.stage.event_set.append(event)
        matched = collect_pair_events(self.state, "foughtwith", "Hero", "Enemy")
        self.assertEqual(matched, [event])

    def test_any_enemy_any_ally_and_unpiloted_rules(self) -> None:
        self.assertTrue(noun_matches_unit(
            self.state, {"kind": "unit", "value": "any-enemy"}, self.state.units["Enemy"]
        ))
        self.assertFalse(noun_matches_unit(
            self.state, {"kind": "unit", "value": "any-ally"}, self.state.units["Enemy"]
        ))
        self.assertTrue(noun_matches_unit(
            self.state, {"kind": "unit", "value": "any-ally"}, self.state.units["Hero"]
        ))
        # The native Unit.isEnemyUnit returns true when Unit.pilot is nil.
        self.assertTrue(noun_matches_unit(
            self.state, {"kind": "unit", "value": "any-enemies"}, self.state.units["Unpiloted"]
        ))

    def test_plural_any_allies_alias_matches_only_ally_units(self) -> None:
        self.assertTrue(noun_matches_unit(
            self.state,
            {"kind": "unit", "value": "any-allies"},
            self.state.units["Hero"],
        ))
        self.assertFalse(noun_matches_unit(
            self.state,
            {"kind": "unit", "value": "any-allies"},
            self.state.units["Enemy"],
        ))

    def test_any_model_uses_native_case_sensitive_model_comparison(self) -> None:
        self.state.units["Enemy"].model_name = "Centurion"
        self.assertTrue(noun_matches_unit(
            self.state, {"kind": "unit", "value": "any-Centurion"}, self.state.units["Enemy"]
        ))
        self.assertFalse(noun_matches_unit(
            self.state, {"kind": "unit", "value": "any-centurion"}, self.state.units["Enemy"]
        ))

    def test_all_nouns_are_not_single_unit_matches(self) -> None:
        self.assertFalse(noun_matches_unit(
            self.state, {"kind": "unit", "value": "all-enemies"}, self.state.units["Enemy"]
        ))
        self.assertFalse(noun_matches_unit(
            self.state, {"kind": "unit", "value": "all-allies"}, self.state.units["Hero"]
        ))

    def test_unknown_faction_and_missing_model_fail_closed(self) -> None:
        self.state.units["UnknownFaction"] = UnitState(name="UnknownFaction", pilot_name="UnknownPilot")
        self.state.pilots["UnknownPilot"] = PilotState(name="UnknownPilot")
        with self.assertRaises(UnsupportedEventMatch):
            noun_matches_unit(
                self.state, {"kind": "unit", "value": "any-enemy"}, self.state.units["UnknownFaction"]
            )
        with self.assertRaises(UnsupportedEventMatch):
            noun_matches_unit(
                self.state, {"kind": "unit", "value": "any-centurion"}, self.state.units["Enemy"]
            )

    def test_ambiguous_template_pilot_fails_closed(self) -> None:
        self.state.pilots["Pilot#2"] = PilotState(name="Pilot#2", template_name="Pilot", faction=1)
        self.state.pilots["Pilot#3"] = PilotState(name="Pilot#3", template_name="Pilot", faction=1)
        self.state.units["PilotCarrier"] = UnitState(name="PilotCarrier", pilot_name="Pilot#2")
        with self.assertRaises(UnsupportedEventMatch):
            noun_matches_unit(
                self.state, {"kind": "pilot", "value": "Pilot"}, self.state.units["PilotCarrier"]
            )

    def test_destroyed_events_match_exact_any_enemy_and_model(self) -> None:
        self.state.units["Enemy"].model_name = "Sniper"
        self.state.stage.live_units = ["Hero"]
        self.state.stage.destroyed_units = ["Enemy"]
        exact = self.event("isdestroyed", {"kind": "unit", "value": "Enemy"}, None)
        any_enemy = self.event("isdestroyed", {"kind": "unit", "value": "any-enemy"}, None, 2)
        any_ally = self.event("isdestroyed", {"kind": "unit", "value": "any-ally"}, None, 3)
        any_sniper = self.event("isdestroyed", {"kind": "unit", "value": "any-Sniper"}, None, 4)
        self.state.stage.event_set.extend([exact, any_enemy, any_ally, any_sniper])
        matched = collect_destroyed_events(self.state)
        self.assertEqual(matched, [exact, any_enemy, any_sniper])
        self.assertEqual(self.state.stage.scene_event_queue, [exact, any_enemy, any_sniper])
        self.assertEqual(collect_destroyed_events(self.state), [])

    def test_all_destroyed_events_check_remaining_live_faction(self) -> None:
        self.state.stage.live_units = ["Hero", "Enemy"]
        self.state.stage.destroyed_units = ["Enemy"]
        all_enemies = self.event("isdestroyed", {"kind": "unit", "value": "all-enemies"}, None)
        all_allies = self.event("isdestroyed", {"kind": "unit", "value": "all-allies"}, None, 2)
        self.state.stage.event_set.extend([all_enemies, all_allies])
        self.assertEqual(collect_destroyed_events(self.state), [])
        self.state.stage.live_units = ["Hero"]
        self.state.stage.destroyed_units = ["Enemy"]
        self.assertEqual(collect_destroyed_events(self.state), [all_enemies])
        self.state.stage.live_units = []
        self.state.stage.destroyed_units = ["Enemy", "Hero"]
        self.assertEqual(collect_destroyed_events(self.state), [all_allies])

    def test_destroyed_event_unknown_faction_fails_closed(self) -> None:
        self.state.units["UnknownFaction"] = UnitState(name="UnknownFaction", pilot_name="UnknownPilot")
        self.state.pilots["UnknownPilot"] = PilotState(name="UnknownPilot")
        self.state.stage.live_units = ["UnknownFaction"]
        event = self.event("isdestroyed", {"kind": "unit", "value": "all-enemies"}, None)
        self.state.stage.event_set.append(event)
        with self.assertRaises(UnsupportedEventMatch):
            collect_destroyed_events(self.state)

    def test_moved_region_uses_native_half_open_rect(self) -> None:
        event = self.event("moved", {"kind": "unit", "value": "any-enemy"}, {"kind": "region", "value": "6 25 2 2"})
        self.state.stage.event_set.append(event)
        self.assertEqual(collect_moved_events(self.state, "Enemy", (7, 26)), [event])
        self.assertEqual(collect_moved_events(self.state, "Enemy", Position(8, 26)), [])
        self.assertEqual(self.state.stage.scene_event_queue, [event])
        bottom_edge = self.event("moved", {"kind": "unit", "value": "any-enemy"}, {"kind": "region", "value": "6 25 2 2"}, 2)
        self.state.stage.event_set.append(bottom_edge)
        self.assertEqual(collect_moved_events(self.state, "Enemy", (6, 27)), [])
        self.assertEqual(self.state.stage.scene_event_queue, [event])

    def test_moved_exact_unit_and_point_target(self) -> None:
        event = self.event("moved", {"kind": "unit", "value": "Hero"}, {"kind": "pos", "value": "29 3"})
        self.state.stage.event_set.append(event)
        self.assertEqual(collect_moved_events(self.state, "Hero", (29, 3)), [event])
        self.assertEqual(collect_moved_events(self.state, "Hero", (30, 3)), [])

    def test_moved_model_and_pilot_nouns(self) -> None:
        self.state.units["Enemy"].model_name = "Sniper"
        model_event = self.event("moved", {"kind": "unit", "value": "any-Sniper"}, {"kind": "region", "value": "0 0 2 2"})
        pilot_event = self.event("moved", {"kind": "pilot", "value": "EnemyPilot"}, {"kind": "pos", "value": "1 1"}, 2)
        self.state.stage.event_set.extend([model_event, pilot_event])
        self.assertEqual(collect_moved_events(self.state, "Enemy", (1, 1)), [model_event, pilot_event])

    def test_moved_rejects_unknown_units_and_malformed_targets(self) -> None:
        with self.assertRaises(UnsupportedEventMatch):
            collect_moved_events(self.state, "Missing", (1, 1))
        event = self.event("moved", {"kind": "unit", "value": "Hero"}, {"kind": "region", "value": "not a rectangle"})
        self.state.stage.event_set.append(event)
        with self.assertRaises(UnsupportedEventMatch):
            collect_moved_events(self.state, "Hero", (1, 1))

    def test_moved_all_group_subject_fails_closed(self) -> None:
        event = self.event("moved", {"kind": "unit", "value": "all-enemies"}, {"kind": "region", "value": "0 0 2 2"})
        self.state.stage.event_set.append(event)
        with self.assertRaises(UnsupportedEventMatch):
            collect_moved_events(self.state, "Enemy", (1, 1))
    def test_non_pair_predicate_is_not_dispatched_through_generic_collector(self) -> None:
        with self.assertRaises(UnsupportedEventMatch):
            collect_pair_events(self.state, "isdestroyed", "Hero", "Enemy")
        with self.assertRaises(UnsupportedEventMatch):
            collect_pair_events(self.state, "foughtwithdb", "Hero", "Enemy")

    def test_event_set_is_not_mutated_and_queue_deduplicates(self) -> None:
        event = self.event(
            "provokedwith", {"kind": "unit", "value": "Enemy"},
            {"kind": "unit", "value": "Hero"},
        )
        self.state.stage.event_set.append(event)
        self.assertEqual(collect_pair_events(self.state, "provokedwith", "Hero", "Enemy"), [event])
        self.assertEqual(collect_pair_events(self.state, "provokedwith", "Hero", "Enemy"), [])
        self.assertEqual(self.state.stage.event_set, [event])
        self.assertEqual(self.state.stage.scene_event_queue, [event])


if __name__ == "__main__":
    unittest.main()