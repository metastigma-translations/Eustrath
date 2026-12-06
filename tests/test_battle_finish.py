from __future__ import annotations

import unittest

from tools.battle_finish import (
    PILOT_WILL_DELTAS,
    apply_area_attack_will_adjustment,
    apply_battle_finish_will_adjustments,
    pilot_will_delta,
)
from tools.runtime_state import AttackResult, PilotState, RuntimeState, UnitState
from tools.pilot_info import resolve_pilot_info


class BattleFinishWillTests(unittest.TestCase):
    def make_pilot(self, name: str, faction: int) -> PilotState:
        pilot = PilotState(name=name)
        resolve_pilot_info(pilot)
        pilot.faction = faction
        pilot.will_power_change = 0
        return pilot

    def add_unit(
        self, state: RuntimeState, name: str, pilot: PilotState | None
    ) -> UnitState:
        unit = UnitState(name=name, pilot_name=pilot.name if pilot else None)
        state.units[name] = unit
        if pilot is not None:
            state.pilots[pilot.name] = pilot
        return unit

    @staticmethod
    def result(
        *, damage: int, hit: bool = True, critical: bool = False, destroyed: bool = False
    ) -> AttackResult:
        return AttackResult(
            damage=damage,
            hit=hit,
            critical=critical,
            destroyed=destroyed,
        )

    def basic_state(self):
        state = RuntimeState()
        attacker = self.make_pilot("Tiana", 0)
        opponent = self.make_pilot("Luke", 1)
        self.add_unit(state, "Attacker", attacker)
        self.add_unit(state, "Opponent", opponent)
        state.stage.live_units = ["Attacker", "Opponent"]
        return state, attacker, opponent

    def test_extracts_exact_34_by_11_native_will_delta_table(self):
        self.assertEqual(len(PILOT_WILL_DELTAS), 34)
        self.assertTrue(all(len(row) == 11 for row in PILOT_WILL_DELTAS))
        self.assertEqual(PILOT_WILL_DELTAS[0], (-2, 1, 3, 1, 1, 0, -5, 3, 1, -1, 1))
        self.assertEqual(PILOT_WILL_DELTAS[1], (-1, 2, 2, 1, 1, 1, -1, 2, 1, 3, 1))

    def test_native_will_delta_lookup_validates_pilot_and_trigger_index(self):
        tiana = self.make_pilot("Tiana", 0)
        self.assertEqual(pilot_will_delta(tiana, 7), 3)
        self.assertEqual(pilot_will_delta(tiana, 6), -5)
        with self.assertRaisesRegex(ValueError, "0..10"):
            pilot_will_delta(tiana, 11)
        tiana.pilot_id = None
        with self.assertRaisesRegex(ValueError, "pilotId"):
            pilot_will_delta(tiana, 7)

    def test_nonzero_noncritical_damage_uses_attacker_target_triggers_1_and_5(self):
        state, attacker, opponent = self.basic_state()

        report = apply_battle_finish_will_adjustments(
            state, "Attacker", "Opponent",
            self.result(damage=120, critical=False),
            self.result(damage=-1),
        )

        self.assertFalse(report.opponent_countered)
        self.assertEqual(
            [(x.unit_name, x.trigger_index, x.delta) for x in report.primary.applications],
            [("Attacker", 1, 1), ("Opponent", 5, 1)],
        )
        self.assertEqual(attacker.will_power_change, 1)
        self.assertEqual(opponent.will_power_change, 1)
        self.assertIsNone(report.counter)

    def test_nonzero_critical_damage_uses_triggers_2_and_6(self):
        state, attacker, opponent = self.basic_state()

        report = apply_battle_finish_will_adjustments(
            state, "Attacker", "Opponent",
            self.result(damage=120, critical=True),
            self.result(damage=-1),
        )

        self.assertEqual(
            [(x.unit_name, x.trigger_index, x.delta) for x in report.primary.applications],
            [("Attacker", 2, 3), ("Opponent", 6, -1)],
        )
        self.assertEqual(attacker.will_power_change, 3)
        self.assertEqual(opponent.will_power_change, -1)

    def test_zero_damage_uses_hit_or_miss_target_trigger(self):
        state, attacker, opponent = self.basic_state()

        hit = apply_battle_finish_will_adjustments(
            state, "Attacker", "Opponent",
            self.result(damage=0, hit=True),
            self.result(damage=-1),
        )
        self.assertEqual(
            [(x.trigger_index, x.delta) for x in hit.primary.applications],
            [(0, -2), (4, 1)],
        )
        self.assertEqual(attacker.will_power_change, -2)
        self.assertEqual(opponent.will_power_change, 1)

        attacker.will_power_change = 0
        opponent.will_power_change = 0
        miss = apply_battle_finish_will_adjustments(
            state, "Attacker", "Opponent",
            self.result(damage=0, hit=False),
            self.result(damage=-1),
        )
        self.assertEqual(
            [(x.trigger_index, x.delta) for x in miss.primary.applications],
            [(0, -2), (3, 1)],
        )

    def test_destroyed_target_triggers_attacker_and_other_live_same_faction_units(self):
        state = RuntimeState()
        attacker = self.make_pilot("Tiana", 0)
        ally = self.make_pilot("Luke", 0)
        enemy = self.make_pilot("Harvein", 1)
        self.add_unit(state, "Attacker", attacker)
        self.add_unit(state, "Ally", ally)
        self.add_unit(state, "Enemy", enemy)
        self.add_unit(state, "NoPilot", None)
        self.add_unit(state, "Target", self.make_pilot("Sarah", 1))
        # This is the post-processKill live-unit set: target is already gone.
        state.stage.live_units = ["Attacker", "Ally", "Enemy", "NoPilot"]

        report = apply_battle_finish_will_adjustments(
            state, "Attacker", "Target",
            self.result(damage=300, destroyed=True),
            self.result(damage=-1),
        )

        self.assertEqual(
            [(x.unit_name, x.pilot_name, x.trigger_index, x.delta)
             for x in report.primary.applications],
            [("Attacker", "Tiana", 7, 3), ("Ally", "Luke", 8, 1)],
        )
        self.assertEqual(attacker.will_power_change, 3)
        self.assertEqual(ally.will_power_change, 1)
        self.assertEqual(enemy.will_power_change, 0)

    def test_counter_result_applies_reverse_will_adjustment_after_primary(self):
        state, attacker, opponent = self.basic_state()

        report = apply_battle_finish_will_adjustments(
            state, "Attacker", "Opponent",
            self.result(damage=50, critical=False),
            self.result(damage=0, hit=False),
        )

        self.assertTrue(report.opponent_countered)
        self.assertEqual(
            [(x.unit_name, x.trigger_index, x.delta) for x in report.primary.applications],
            [("Attacker", 1, 1), ("Opponent", 5, 1)],
        )
        self.assertEqual(
            [(x.unit_name, x.trigger_index, x.delta) for x in report.counter.applications],
            [("Opponent", 0, -1), ("Attacker", 3, 1)],
        )
        # Primary deltas are applied first, followed by reverse-counter deltas.
        self.assertEqual(attacker.will_power_change, 2)
        self.assertEqual(opponent.will_power_change, 0)

    def test_nil_pilot_messages_are_noops_but_target_pilot_still_receives_trigger(self):
        state = RuntimeState()
        opponent = self.make_pilot("Luke", 1)
        self.add_unit(state, "Attacker", None)
        self.add_unit(state, "Opponent", opponent)
        state.stage.live_units = ["Attacker", "Opponent"]

        report = apply_battle_finish_will_adjustments(
            state, "Attacker", "Opponent",
            self.result(damage=20, critical=False),
            self.result(damage=-1),
        )

        self.assertIsNone(report.primary.applications[0].pilot_name)
        self.assertEqual(opponent.will_power_change, 1)

    def test_unknown_allied_faction_fails_before_any_will_mutation(self):
        state = RuntimeState()
        attacker = self.make_pilot("Tiana", 0)
        unknown = self.make_pilot("Luke", 0)
        self.add_unit(state, "Attacker", attacker)
        self.add_unit(state, "Ally", unknown)
        self.add_unit(state, "Target", self.make_pilot("Sarah", 1))
        state.stage.live_units = ["Attacker", "Ally"]
        unknown.faction = None
        before = (attacker.will_power_change, unknown.will_power_change)

        with self.assertRaisesRegex(ValueError, "unknown faction"):
            apply_battle_finish_will_adjustments(
                state, "Attacker", "Target",
                self.result(damage=200, destroyed=True),
                self.result(damage=-1),
            )

        self.assertEqual(
            (attacker.will_power_change, unknown.will_power_change), before
        )

    def test_unknown_pilot_id_fails_before_any_will_mutation(self):
        state, attacker, opponent = self.basic_state()
        opponent.pilot_id = None
        with self.assertRaisesRegex(ValueError, "pilotId"):
            apply_battle_finish_will_adjustments(
                state, "Attacker", "Opponent",
                self.result(damage=40, critical=False),
                self.result(damage=-1),
            )
        self.assertEqual(attacker.will_power_change, 0)
        self.assertEqual(opponent.will_power_change, 0)

    def test_signed_32_bit_will_change_wraps_like_native_addition(self):
        state, attacker, opponent = self.basic_state()
        attacker.will_power_change = 0x7FFFFFFF
        report = apply_battle_finish_will_adjustments(
            state, "Attacker", "Opponent",
            self.result(damage=10, critical=False),
            self.result(damage=-1),
        )
        self.assertEqual(report.primary.applications[0].will_power_change_after, -0x80000000)
        self.assertEqual(attacker.will_power_change, -0x80000000)



class AreaAttackWillAdjustmentTests(unittest.TestCase):
    def make_state(self):
        state = RuntimeState()
        attacker = UnitState(name="Attacker", pilot_name="Pilot A")
        target = UnitState(name="Target", pilot_name="Pilot B")
        state.units[attacker.name] = attacker
        state.units[target.name] = target
        state.stage.live_units[:] = ["Attacker", "Target"]
        state.pilots["Pilot A"] = PilotState(
            name="Pilot A", pilot_id=0, faction=0, will_power_change=0
        )
        state.pilots["Pilot B"] = PilotState(
            name="Pilot B", pilot_id=1, faction=1, will_power_change=0
        )
        return state

    def test_area_hit_applies_single_direction_attack_and_target_will(self):
        state = self.make_state()
        result = AttackResult(damage=100, hit=True, critical=False, destroyed=False)
        report = apply_area_attack_will_adjustment(
            state, "Attacker", "Target", result
        )
        self.assertEqual(report.side, "area")
        self.assertFalse(report.destroyed)
        self.assertEqual(
            [x.trigger_index for x in report.applications],
            [1, 5],
        )
        self.assertEqual(
            state.pilots["Pilot A"].will_power_change,
            report.applications[0].delta,
        )
        self.assertEqual(
            state.pilots["Pilot B"].will_power_change,
            report.applications[1].delta,
        )

    def test_area_miss_uses_zero_damage_miss_triggers(self):
        state = self.make_state()
        result = AttackResult(damage=0, hit=False, critical=False, destroyed=False)
        report = apply_area_attack_will_adjustment(
            state, "Attacker", "Target", result
        )
        self.assertEqual([x.trigger_index for x in report.applications], [0, 3])

    def test_area_kill_triggers_attacker_and_only_remaining_live_allies(self):
        state = self.make_state()
        ally = UnitState(name="Ally", pilot_name="Pilot Ally")
        state.units[ally.name] = ally
        state.stage.live_units.append("Ally")
        state.pilots["Pilot Ally"] = PilotState(
            name="Pilot Ally", pilot_id=2, faction=0, will_power_change=0
        )
        # processAreaAttackResult calls processKillWithSubject:object: first;
        # its liveUnits mutation has already removed the destroyed target.
        state.stage.live_units.remove("Target")
        result = AttackResult(damage=500, hit=True, critical=True, destroyed=True)
        report = apply_area_attack_will_adjustment(
            state, "Attacker", "Target", result
        )
        self.assertEqual(
            [(x.unit_name, x.trigger_index) for x in report.applications],
            [("Attacker", 7), ("Ally", 8)],
        )
        self.assertEqual(state.pilots["Pilot A"].will_power_change, report.applications[0].delta)
        self.assertEqual(state.pilots["Pilot Ally"].will_power_change, report.applications[1].delta)
        self.assertEqual(state.pilots["Pilot B"].will_power_change, 0)

    def test_area_will_rejects_unknown_required_flag_or_pilot_before_mutation(self):
        state = self.make_state()
        result = AttackResult(damage=0, hit=None, critical=False, destroyed=False)
        with self.assertRaisesRegex(ValueError, "hit"):
            apply_area_attack_will_adjustment(state, "Attacker", "Target", result)
        self.assertEqual(state.pilots["Pilot A"].will_power_change, 0)
        self.assertEqual(state.pilots["Pilot B"].will_power_change, 0)


if __name__ == "__main__":
    unittest.main()
