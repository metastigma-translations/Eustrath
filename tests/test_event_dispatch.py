from __future__ import annotations

import unittest

from tools.event_dispatch import (
    EVENT_CONDITION_IDS,
    UnsupportedEventMatch,
    collect_pair_events,
    noun_matches_unit,
)
from tools.runtime_state import PilotState, RuntimeState, UnitState


class EventDispatchTests(unittest.TestCase):
    def setUp(self) -> None:
        self.state = RuntimeState()
        self.state.units["Hero"] = UnitState(name="Hero", pilot_name="AllyPilot")
        self.state.units["Enemy"] = UnitState(name="Enemy", pilot_name="EnemyPilot")
        self.state.units["Unpiloted"] = UnitState(name="Unpiloted")
        self.state.pilots["AllyPilot"] = PilotState(name="AllyPilot", faction=0)
        self.state.pilots["EnemyPilot"] = PilotState(name="EnemyPilot", faction=1)

    @staticmethod
    def event(predicate: str, subject: dict[str, str], obj: dict[str, str], line: int = 1):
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

    def test_any_model_uses_case_insensitive_model_comparison(self) -> None:
        self.state.units["Enemy"].model_name = "Centurion"
        self.assertTrue(noun_matches_unit(
            self.state, {"kind": "unit", "value": "any-centurion"}, self.state.units["Enemy"]
        ))
        self.assertFalse(noun_matches_unit(
            self.state, {"kind": "unit", "value": "any-olgar"}, self.state.units["Enemy"]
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