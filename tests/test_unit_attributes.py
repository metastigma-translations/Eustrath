from __future__ import annotations

import unittest

from tools.headless_runtime import HeadlessScenarioRuntime
from tools.if_conditions import evaluate_condition
from tools.runtime_state import Position, Region, RuntimeState, UnitTarget
from tools.unit_attributes import apply_unit_attribute
from tools.unit_info import find_unit_info_for_instance_name
from tools.unit_movement_stats import calculate_mobility, calculate_movement_type
from tools.pilot_info import resolve_pilot_info
from tools.scenario_parser import parse_scenario


class UnitAttributeTests(unittest.TestCase):
    def make_unit(self, name="Huben Draknir"):
        state = RuntimeState()
        unit = state.unit(name)
        self.assertIsNotNone(find_unit_info_for_instance_name(name))
        return state, unit

    def test_maxhp_increases_upgrade_not_unitinfo_base_and_refills_hp(self):
        state, unit = self.make_unit()
        unit.current_hp = 100
        self.assertTrue(apply_unit_attribute(state, unit, "maxhp", "250"))
        self.assertEqual(unit.base_stats.max_hp, 2300)
        self.assertEqual(unit.upgrades.max_hp, 250)
        self.assertEqual(unit.current_hp, 2550)

    def test_hp_attribute_assigns_absolute_current_hp_without_delta_or_clamp(self):
        state, unit = self.make_unit()
        unit.current_hp = 100
        self.assertTrue(apply_unit_attribute(state, unit, "hp", "150"))
        self.assertEqual(unit.current_hp, 150)
        self.assertTrue(apply_unit_attribute(state, unit, "hp", "-500"))
        self.assertEqual(unit.current_hp, -500)
        self.assertTrue(apply_unit_attribute(state, unit, "hp", "9999"))
        self.assertEqual(unit.current_hp, 9999)

    def test_maxen_adjusts_upgrade_and_refills_energy(self):
        state, unit = self.make_unit()
        unit.current_energy = 50
        self.assertTrue(apply_unit_attribute(state, unit, "maxen", "20"))
        self.assertEqual(unit.upgrades.max_energy, 20)
        self.assertEqual(unit.current_energy, 160)
        self.assertTrue(apply_unit_attribute(state, unit, "maxen", "-50"))
        self.assertEqual(unit.upgrades.max_energy, 0)
        self.assertEqual(unit.current_energy, 140)

    def test_maxhp_refill_uses_pilot_level_and_equipped_item_getter(self):
        state, unit = self.make_unit()
        pilot = state.pilot("Luke")
        resolve_pilot_info(pilot)
        pilot.level = 8
        unit.pilot_name = pilot.name
        unit.equipped_item = "Fire Jewel"

        self.assertTrue(apply_unit_attribute(state, unit, "maxhp", "100"))
        self.assertEqual(unit.base_stats.max_hp, 2300)
        self.assertEqual(unit.upgrades.max_hp, 100)
        self.assertEqual(unit.current_hp, 2980)

    def test_upgrade_attributes_add_and_clamp_at_zero(self):
        state, unit = self.make_unit()
        for name in ("mobility", "armor", "barrier", "power"):
            self.assertTrue(apply_unit_attribute(state, unit, name, "5"))
            self.assertEqual(getattr(unit.upgrades, name), 5)
            self.assertTrue(apply_unit_attribute(state, unit, name, "-99"))
            self.assertEqual(getattr(unit.upgrades, name), 0)

    def test_weapon_power_action_gauge_and_unit_limits(self):
        state, unit = self.make_unit()
        self.assertTrue(apply_unit_attribute(state, unit, "wpower", "7"))
        self.assertEqual(unit.attack_adjust, 7)
        self.assertTrue(apply_unit_attribute(state, unit, "wpower", "-20"))
        self.assertEqual(unit.attack_adjust, 0)
        self.assertTrue(apply_unit_attribute(state, unit, "actcount", "18"))
        self.assertEqual(unit.action_gauge, 18.0)
        self.assertTrue(apply_unit_attribute(state, unit, "minhp", "120"))
        self.assertEqual(unit.min_hp, 120)
        self.assertTrue(apply_unit_attribute(state, unit, "repairmodule", "3"))
        self.assertEqual(unit.repair_module, 3)

    def test_will_clamps_using_native_pilot_initial_will_and_outburst_limits(self):
        state, unit = self.make_unit()
        pilot = state.pilot("Luke")
        resolve_pilot_info(pilot)
        unit.pilot_name = pilot.name
        self.assertTrue(apply_unit_attribute(state, unit, "will", "100"))
        self.assertEqual(pilot.will_power, 180)
        self.assertTrue(apply_unit_attribute(state, unit, "will", "-500"))
        self.assertEqual(pilot.will_power, 20)
        pilot.outburst = True
        self.assertTrue(apply_unit_attribute(state, unit, "will", "-1"))
        self.assertEqual(pilot.will_power, 150)

    def test_doom_pilot_and_mad_elemental_ignore_will_adjustment(self):
        state, unit = self.make_unit()
        for name in ("Ascard", "Mad Elemental"):
            pilot = state.pilot(name)
            resolve_pilot_info(pilot)
            unit.pilot_name = pilot.name
            before = pilot.will_power
            self.assertTrue(apply_unit_attribute(state, unit, "will", "50"))
            self.assertEqual(pilot.will_power, before)

    def test_abwill_is_direct_and_ablevel_recalculates_pp_levels(self):
        state, unit = self.make_unit()
        pilot = state.pilot("Luke")
        resolve_pilot_info(pilot)
        unit.pilot_name = pilot.name
        pilot.experience = 987
        self.assertTrue(apply_unit_attribute(state, unit, "abwill", "-20"))
        self.assertEqual(pilot.will_power, -20)
        self.assertTrue(apply_unit_attribute(state, unit, "ablevel", "20"))
        self.assertEqual(pilot.level, 20)
        self.assertEqual(pilot.experience, 0)
        self.assertEqual(pilot.pp_levels[10], 1)

    def test_attack_preferences_types_and_control_mapping(self):
        state, unit = self.make_unit()
        pilot = state.pilot("Luke")
        resolve_pilot_info(pilot)
        unit.pilot_name = pilot.name
        cases = [
            ("attackpreference", "passive", "attack_preference", 0),
            ("attackpreference", "restricted", "attack_preference", 1),
            ("attackpreference", "allout", "attack_preference", 2),
            ("attacktype", "meek", "attack_type", 0),
            ("attacktype", "coward", "attack_type", 1),
            ("attacktype", "reasonable", "attack_type", 2),
            ("attacktype", "fearless", "attack_type", 3),
        ]
        for attribute, value, field, expected in cases:
            self.assertTrue(apply_unit_attribute(state, unit, attribute, value))
            self.assertEqual(getattr(unit, field), expected)
        self.assertTrue(apply_unit_attribute(state, unit, "control", "user"))
        self.assertTrue(pilot.player_controlled)
        self.assertTrue(apply_unit_attribute(state, unit, "control", "ai"))
        self.assertFalse(pilot.player_controlled)

    def test_side_attribute_updates_mounted_pilot_faction(self):
        state, unit = self.make_unit()
        pilot = state.pilot("Luke")
        unit.pilot_name = pilot.name

        self.assertTrue(apply_unit_attribute(state, unit, "side", "ALLY"))
        self.assertEqual(pilot.faction, 0)
        self.assertIsNone(unit.faction)

        self.assertTrue(apply_unit_attribute(state, unit, "side", "ENEMY"))
        self.assertEqual(pilot.faction, 1)
        # Native code ignores unrecognized side values rather than changing
        # the mounted pilot's faction.
        with self.assertRaisesRegex(ValueError, "invalid side"):
            apply_unit_attribute(state, unit, "side", "neutral")
        self.assertEqual(pilot.faction, 1)

        unpiloted_state = RuntimeState()
        unpiloted = unpiloted_state.unit("Huben Draknir")
        self.assertTrue(apply_unit_attribute(unpiloted_state, unpiloted, "side", "enemy"))
        self.assertIsNone(unpiloted.faction)

    def test_move_patterns_encode_native_enum_and_targets(self):
        state, unit = self.make_unit()
        target = state.unit("Scout-1")
        self.assertTrue(apply_unit_attribute(state, unit, "movepattern", "nearenemy"))
        self.assertEqual(unit.move_pattern, 0)
        self.assertTrue(apply_unit_attribute(state, unit, "movepattern", "mincostenemy"))
        self.assertEqual(unit.move_pattern, 1)
        self.assertTrue(apply_unit_attribute(state, unit, "movepattern", "specificunit Scout-1"))
        self.assertEqual(unit.move_pattern, 2)
        self.assertEqual(unit.target, UnitTarget(kind="unit", unit_name="Scout-1"))
        state.unit("Huben Draknir")
        self.assertTrue(apply_unit_attribute(state, unit, "movepattern", "specificunit Huben Draknir"))
        self.assertEqual(unit.move_pattern, 2)
        self.assertEqual(unit.target, UnitTarget(kind="unit", unit_name="Huben Draknir"))
        self.assertTrue(apply_unit_attribute(state, unit, "movepattern", "specificpos 7 11"))
        self.assertEqual(unit.move_pattern, 3)
        self.assertEqual(unit.target.position, Position(7, 11))
        self.assertTrue(apply_unit_attribute(state, unit, "movepattern", "specificregion 6 25 2 2"))
        self.assertEqual(unit.move_pattern, 4)
        self.assertEqual(unit.target.region, Region(6, 25, 2, 2))
        self.assertTrue(apply_unit_attribute(state, unit, "movepattern", "nomovement"))
        self.assertEqual(unit.move_pattern, 5)
        self.assertTrue(apply_unit_attribute(state, unit, "movepattern", "stayuntil 42"))
        self.assertEqual(unit.move_pattern, 5)
        self.assertEqual(unit.stay_until_time, 42.0)

    def test_bossunit_sets_delegation_and_faster_movement_mode(self):
        state, unit = self.make_unit("Huben Draknir")
        boss = state.unit("Tianerx")
        self.assertTrue(apply_unit_attribute(state, unit, "bossunit", "Tianerx"))
        self.assertEqual(unit.boss_unit_name, "Tianerx")
        self.assertEqual(unit.movement_type_as_boss, 1)
        self.assertEqual(calculate_movement_type(state, unit.name), 1)
        self.assertEqual(calculate_mobility(state, unit.name), calculate_mobility(state, boss.name))

    def test_unknown_attribute_is_not_interpreted(self):
        state, unit = self.make_unit()
        self.assertFalse(apply_unit_attribute(state, unit, "hpisbelow", "30"))

    def test_runtime_applies_stage01_style_setup_and_retains_unknown_attributes(self):
        runtime = HeadlessScenarioRuntime()
        doc = parse_scenario(
            "<begin 1>\n"
            "#join $pilot(Luke)\n"
            "#mount $unit(Huben Draknir) $pilot(Luke)\n"
            "#set $unit(Huben Draknir) $pos(11 22) "
            "$attr(ablevel=8) $attr(attackpreference=passive) "
            "$attr(movepattern=specificregion 6 25 2 2) "
            "$attr(hpisbelow=30)\n"
            "<end 1>\n"
        )
        report = runtime.execute_section(doc, "1")
        self.assertIsNone(report.stopped_at)
        unit = runtime.state.units["Huben Draknir"]
        pilot = runtime.state.pilots["Luke"]
        self.assertEqual(unit.cell_position, Position(11, 22))
        self.assertEqual(unit.attack_preference, 0)
        self.assertEqual(unit.move_pattern, 4)
        self.assertEqual(unit.target.region, Region(6, 25, 2, 2))
        self.assertEqual(pilot.level, 8)
        self.assertEqual(unit.script_attributes["hpisbelow"], "30")
        set_records = [event for event in runtime.state.scene_events if event.get("type") == "set"]
        self.assertEqual(set_records[-1]["unsupported_attributes"], ["hpisbelow"])
        self.assertTrue(any(record.status == "partial" for record in report.executed))

    def test_stage38_equipable_is_kept_raw_without_inventing_a_unit_setter(self):
        runtime = HeadlessScenarioRuntime()
        document = parse_scenario(
            "<begin 1>\\n"
            "#set $unit(Zeeyown) $attr(equipable=false)\\n"
            "<end 1>\\n",
            "Stage38-equipable-audit.txt",
        )

        report = runtime.execute_section(document, "1")

        self.assertIsNone(report.stopped_at)
        self.assertEqual(report.diagnostics, [])
        self.assertEqual(len(report.executed), 1)
        self.assertEqual(report.executed[0].status, "partial")
        unit = runtime.state.units["Zeeyown"]
        self.assertEqual(unit.script_attributes["equipable"], "false")
        self.assertFalse(hasattr(unit, "equipable"))
        set_event = next(
            event for event in runtime.state.scene_events
            if event.get("type") == "set"
        )
        self.assertEqual(set_event["raw_attributes"], {"equipable": "false"})
        self.assertEqual(set_event["applied_attributes"], [])
        self.assertEqual(set_event["unsupported_attributes"], ["equipable"])

    def test_unknown_item_and_unit_targets_fail_closed(self):
        state, unit = self.make_unit()
        with self.assertRaisesRegex(ValueError, "references unloaded unit"):
            apply_unit_attribute(state, unit, "movepattern", "specificunit Missing")
        with self.assertRaisesRegex(ValueError, "bossunit references unloaded"):
            apply_unit_attribute(state, unit, "bossunit", "Missing")


if __name__ == "__main__":
    unittest.main()
