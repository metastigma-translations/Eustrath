import unittest

from tools.area_attack import (
    decode_area_attack_result_record,
    make_area_attack_result_record,
)
from tools.headless_runtime import HeadlessScenarioRuntime
from tools.runtime_state import Position, Region
from tools.validate_maps import FieldTypeGrid
from tools.unit_movement_stats import resolve_unit_info
from tools.pilot_info import resolve_pilot_info
from tools.runtime_state import AttackResult
from tools.scenario_parser import parse_scenario
from tools.unit_movement_stats import calculate_max_energy, calculate_max_hp


class AreaAttackRuntimeTests(unittest.TestCase):
    def make_runtime(self):
        runtime = HeadlessScenarioRuntime()
        attacker = runtime._unit("Huben Draknir")
        target = runtime._unit("PyroKnight")
        attacker_pilot = runtime._pilot("Tiana")
        target_pilot = runtime._pilot("Luke")
        attacker.pilot_name = attacker_pilot.name
        attacker_pilot.unit_name = attacker.name
        target.pilot_name = target_pilot.name
        target_pilot.unit_name = target.name
        resolve_pilot_info(attacker_pilot)
        resolve_pilot_info(target_pilot)
        attacker_pilot.faction = 0
        attacker_pilot.player_controlled = True
        attacker_pilot.kill_count = 0
        attacker_pilot.will_power_change = 0
        target_pilot.faction = 1
        target_pilot.player_controlled = False
        target_pilot.will_power_change = 0
        attacker.current_hp = calculate_max_hp(runtime.state, attacker.name)
        attacker.current_energy = calculate_max_energy(runtime.state, attacker.name)
        attacker.min_hp = 0
        target.current_hp = 100
        target.current_energy = calculate_max_energy(runtime.state, target.name)
        target.min_hp = 0
        target.stored_item = None
        target.stored_item_id = None
        runtime.state.stage.active_unit = attacker.name
        runtime.state.stage.live_units[:] = [attacker.name, target.name]
        return runtime, attacker, target, attacker_pilot, target_pilot

    @staticmethod
    def result(*, damage=0, hit=True, critical=False, destroyed=False, experience=0):
        return AttackResult(
            damage=damage,
            hp=0 if destroyed else 100 - damage,
            experience=experience,
            level=0,
            hit=hit,
            critical=critical,
            destroyed=destroyed,
            native_word_0x14=11,
            native_word_0x18=12,
            native_word_0x1c=13,
            native_word_0x20=14,
            native_word_0x24=15,
            native_word_0x28=16,
            native_word_0x2c=17,
        )

    def test_native_check_game_over_requires_destroyed_ally_luke_and_is_monotonic(self):
        runtime = HeadlessScenarioRuntime()
        runtime.state.stage.is_game_over = False

        enemy_luke = runtime.state.unit("Enemy Luke")
        enemy_luke.pilot_name = "Enemy Pilot"
        runtime.state.pilot("Enemy Pilot").pilot_id = 1
        runtime.state.pilot("Enemy Pilot").faction = 1

        ally_non_luke = runtime.state.unit("Ally Non-Luke")
        ally_non_luke.pilot_name = "Ally Pilot"
        runtime.state.pilot("Ally Pilot").pilot_id = 2
        runtime.state.pilot("Ally Pilot").faction = 0

        unpiloted = runtime.state.unit("Unpiloted")
        unpiloted.pilot_name = None

        ally_luke = runtime.state.unit("Ally Luke")
        ally_luke.pilot_name = "Luke Pilot"
        runtime.state.pilot("Luke Pilot").pilot_id = 1
        runtime.state.pilot("Luke Pilot").faction = 0

        # A living ally Luke is deliberately present, but native
        # checkGameOver enumerates destroyedUnits, not liveUnits.
        runtime.state.stage.live_units[:] = [
            enemy_luke.name, ally_non_luke.name, unpiloted.name, ally_luke.name
        ]
        runtime.state.stage.destroyed_units[:] = [
            enemy_luke.name, ally_non_luke.name, unpiloted.name
        ]
        self.assertFalse(runtime.check_game_over())
        self.assertFalse(runtime.state.stage.is_game_over)

        runtime.state.stage.live_units.remove(ally_luke.name)
        runtime.state.stage.destroyed_units.append(ally_luke.name)
        self.assertTrue(runtime.check_game_over())
        self.assertTrue(runtime.state.stage.is_game_over)

        runtime.state.stage.destroyed_units[:] = [enemy_luke.name]
        self.assertTrue(runtime.check_game_over())
        self.assertTrue(runtime.state.stage.is_game_over)

    def test_check_game_over_runs_at_collect_destroyed_even_without_event_matches(self):
        runtime = HeadlessScenarioRuntime()
        unit = runtime.state.unit("Luke")
        pilot = runtime.state.pilot("Luke Pilot")
        unit.pilot_name = pilot.name
        pilot.pilot_id = 1
        pilot.faction = 0
        runtime.state.stage.destroyed_units[:] = [unit.name]
        runtime.state.stage.live_units[:] = []

        self.assertEqual(runtime.collect_destroyed_events(), [])
        self.assertTrue(runtime.state.stage.is_game_over)
        self.assertEqual(runtime.state.scene_events[-1]["method"], "checkGameOver")
        self.assertEqual(runtime.state.scene_events[-1]["matched_unit"], unit.name)

    def test_process_kill_flush_checks_previously_destroyed_ally_luke_before_crash(self):
        runtime, attacker, target, _attacker_pilot, target_pilot = self.make_runtime()
        target_pilot.faction = 1
        target_pilot.pilot_id = 1
        already_destroyed_luke = runtime.state.unit("Previously Destroyed Luke")
        already_destroyed_luke.pilot_name = "Previously Destroyed Luke Pilot"
        runtime.state.pilot(already_destroyed_luke.pilot_name).pilot_id = 1
        runtime.state.pilot(already_destroyed_luke.pilot_name).faction = 0
        runtime.state.stage.destroyed_units[:] = [already_destroyed_luke.name]
        document = parse_scenario("<begin 1>\\n<end 1>\\n", "game-over-kill.txt")
        self.assertFalse(runtime.state.stage.is_game_over)

        report = runtime.process_kill_with_subject_object(
            document, attacker.name, target.name
        )

        self.assertTrue(report.pre_kill_flush.completed)
        self.assertTrue(runtime.state.stage.is_game_over)
        self.assertIn(target.name, runtime.state.stage.destroyed_units)
        self.assertNotIn(target.name, runtime.state.stage.live_units)
        check_index = next(
            i for i, event in enumerate(runtime.state.scene_events)
            if event.get("type") == "game_over_checked"
            and event.get("matched_unit") == already_destroyed_luke.name
        )
        crash_index = next(
            i for i, event in enumerate(runtime.state.scene_events)
            if event.get("type") == "unit_crash_animation_requested"
            and event.get("unit") == target.name
        )
        self.assertLess(check_index, crash_index)

    def test_currently_killed_ally_luke_is_seen_on_the_next_destroyed_collection(self):
        runtime, attacker, target, _attacker_pilot, target_pilot = self.make_runtime()
        target_pilot.faction = 0
        target_pilot.pilot_id = 1
        document = parse_scenario("<begin 1>\\n<end 1>\\n", "game-over-delayed-kill.txt")

        report = runtime.process_kill_with_subject_object(
            document, attacker.name, target.name
        )

        self.assertTrue(report.pre_kill_flush.completed)
        self.assertFalse(runtime.state.stage.is_game_over)
        self.assertIn(target.name, runtime.state.stage.destroyed_units)
        self.assertNotIn(target.name, runtime.state.stage.live_units)
        self.assertIsNone(next(
            event for event in reversed(runtime.state.scene_events)
            if event.get("type") == "game_over_checked"
        )["matched_unit"])

        runtime.collect_destroyed_events()
        self.assertTrue(runtime.state.stage.is_game_over)
        self.assertEqual(runtime.state.scene_events[-1]["matched_unit"], target.name)

    def test_finish_area_attack_uses_native_game_over_check_from_pre_kill_flush(self):
        runtime, attacker, target, attacker_pilot, target_pilot = self.make_runtime()
        runtime.state.stage.is_game_over = False
        target.current_hp = 50
        target_pilot.faction = 1

        # The native predicate is based on destroyedUnits. A prior ally
        # Luke destruction is already present before this target's kill flush.
        luke = runtime.state.unit("Previously Destroyed Mission Luke")
        luke.pilot_name = "Mission Luke Pilot"
        runtime.state.pilot(luke.pilot_name).pilot_id = 1
        runtime.state.pilot(luke.pilot_name).faction = 0
        runtime.state.stage.destroyed_units.append(luke.name)

        first = make_area_attack_result_record(
            target.name,
            self.result(damage=100, hit=True, critical=True, destroyed=True, experience=70),
        )
        second = make_area_attack_result_record(
            target.name,
            self.result(damage=1, hit=True, critical=False, destroyed=False, experience=90),
        )
        runtime.state.stage.area_attack_results.extend((first, second))
        document = parse_scenario("<begin 1>\n<end 1>\n", "area-native-game-over.txt")

        report = runtime.finish_area_attack(document)

        self.assertTrue(runtime.state.stage.is_game_over)
        self.assertTrue(report.stopped_for_game_over)
        self.assertEqual(len(report.processed_targets), 1)
        self.assertEqual(report.total_experience_before_pilot, 70)
        self.assertEqual(runtime.state.stage.area_attack_results, [])

    def test_queue_area_result_keeps_exact_immutable_snapshot(self):
        runtime, _attacker, target, _pilot, _target_pilot = self.make_runtime()
        result = self.result(damage=25, experience=44)
        record = runtime.queue_area_attack_result(target.name, result)
        result.damage = 999
        decoded = decode_area_attack_result_record(record)
        self.assertEqual(len(record.attack_result_data), 0x30)
        self.assertEqual(decoded.damage, 25)
        self.assertEqual(decoded.experience, 44)
        self.assertEqual(
            runtime.state.stage.area_attack_results,
            [record],
        )
        self.assertEqual(
            runtime.state.scene_events[-1]["method"],
            "areaAttackResult:withUnit:",
        )

    def test_hit_nonlethal_applies_hp_event_and_area_will(self):
        runtime, _attacker, target, attacker_pilot, target_pilot = self.make_runtime()
        document = parse_scenario(
            "<begin 1>\n"
            "#when $unit(PyroKnight) attacked $unit(Huben Draknir), save $flag(area_hit)\n"
            "<end 1>\n",
            "area-hit.txt",
        )
        registration = runtime.execute_section(document, "1")
        self.assertIsNone(registration.stopped_at, registration.diagnostics)
        record = make_area_attack_result_record(
            target.name,
            self.result(damage=25, hit=True, critical=False, experience=31),
        )

        report = runtime.process_area_attack_result(document, record)

        self.assertTrue(report.hit)
        self.assertFalse(report.destroyed)
        self.assertEqual(report.experience, 31)
        self.assertEqual(target.current_hp, 75)
        self.assertEqual(report.defender_hp_before, 100)
        self.assertEqual(report.defender_hp_after, 75)
        self.assertEqual(
            [x["predicate"] for x in report.event_matches],
            ["attacked"],
        )
        self.assertEqual(
            [x.trigger_index for x in report.will_adjustment.applications],
            [1, 5],
        )
        self.assertEqual(runtime.state.stage.live_units, [
            "Huben Draknir", "PyroKnight"
        ])
        self.assertNotEqual(attacker_pilot.will_power_change, 0)
        self.assertNotEqual(target_pilot.will_power_change, 0)

    def test_miss_leaves_hp_unchanged_and_uses_missed_event_branch(self):
        runtime, _attacker, target, _pilot, _target_pilot = self.make_runtime()
        document = parse_scenario(
            "<begin 1>\n"
            "#when $unit(PyroKnight) missed $unit(Huben Draknir), save $flag(area_miss)\n"
            "<end 1>\n",
            "area-miss.txt",
        )
        registration = runtime.execute_section(document, "1")
        self.assertIsNone(registration.stopped_at, registration.diagnostics)
        record = make_area_attack_result_record(
            target.name,
            self.result(damage=0, hit=False, critical=False, experience=7),
        )

        report = runtime.process_area_attack_result(document, record)

        self.assertFalse(report.hit)
        self.assertEqual(report.experience, 7)
        self.assertIsNone(report.defender_hp_before)
        self.assertIsNone(report.defender_hp_after)
        self.assertEqual(target.current_hp, 100)
        self.assertEqual(
            [x["predicate"] for x in report.event_matches],
            ["missed"],
        )
        self.assertEqual(
            [x.trigger_index for x in report.will_adjustment.applications],
            [0, 3],
        )

    def test_destroyed_target_processes_kill_adds_reward_and_excludes_target_from_ally_will_scan(self):
        runtime, attacker, target, attacker_pilot, target_pilot = self.make_runtime()
        target.current_hp = 50
        target.stored_item = "Fire Ore"
        target.stored_item_id = 0
        document = parse_scenario("<begin 1>\n<end 1>\n", "area-kill.txt")
        record = make_area_attack_result_record(
            target.name,
            self.result(damage=100, hit=True, critical=True, destroyed=True, experience=70),
        )

        report = runtime.process_area_attack_result(document, record)

        self.assertTrue(report.destroyed)
        self.assertEqual(target.current_hp, 0)
        self.assertIsNotNone(report.kill_event)
        self.assertTrue(report.kill_event.completed)
        self.assertIn(target.name, runtime.state.stage.destroyed_units)
        self.assertNotIn(target.name, runtime.state.stage.live_units)
        self.assertEqual(attacker_pilot.kill_count, 1)
        self.assertEqual(report.temporary_item_name, "Fire Ore")
        self.assertTrue(report.temporary_item_added)
        self.assertEqual(runtime.state.stage.temp_item_bag, ["Fire Ore"])
        self.assertEqual(
            [(x.unit_name, x.trigger_index) for x in report.will_adjustment.applications],
            [("Huben Draknir", 7)],
        )
        self.assertEqual(target_pilot.will_power_change, 0)
        self.assertIn(attacker.name, runtime.state.stage.live_units)


    def test_finish_area_attack_aggregates_exp_then_clears_active_will_and_battle_pp(self):
        runtime, attacker, target, attacker_pilot, _target_pilot = self.make_runtime()
        attacker_pilot.level = 1
        attacker_pilot.experience = 950
        attacker_pilot.will_power_change = 23
        levels = list(attacker_pilot.pp_levels)
        flags = list(attacker_pilot.pp_flags)
        levels[6] = 2
        for index in (0, 5, 6, 9, 14):
            flags[index] = 1
        attacker_pilot.pp_levels = tuple(levels)
        attacker_pilot.pp_flags = tuple(flags)
        hp_max_before = calculate_max_hp(runtime.state, attacker.name)
        energy_max_before = calculate_max_energy(runtime.state, attacker.name)
        attacker.current_hp = hp_max_before
        attacker.current_energy = energy_max_before
        runtime.state.stage.is_game_over = False
        record = make_area_attack_result_record(
            target.name,
            self.result(damage=10, hit=True, critical=False, experience=30),
        )
        runtime.state.stage.area_attack_results.append(record)
        document = parse_scenario("<begin 1>\n<end 1>\n", "area-finish.txt")

        report = runtime.finish_area_attack(document)

        self.assertTrue(report.completed)
        self.assertTrue(report.queue_cleared)
        self.assertEqual(len(report.processed_targets), 1)
        self.assertEqual(report.total_experience_before_pilot, 30)
        self.assertEqual(report.experience_gain_after_pp6, 60)
        self.assertEqual(attacker_pilot.experience, 10)
        self.assertEqual(attacker_pilot.level, 2)
        expected_pending_will = (
            23 + report.processed_targets[0].will_adjustment.applications[0].delta
        )
        self.assertEqual(report.will_power_change_before_clear, expected_pending_will)
        self.assertEqual(report.will_power_change_after_clear, 0)
        self.assertEqual(attacker_pilot.will_power_change, 0)
        self.assertEqual(report.pp_used_indices, (0, 1, 2, 3, 4, 6, 9, 12, 14))
        self.assertEqual(attacker_pilot.pp_flags[5], 1)
        for index in report.pp_used_indices:
            self.assertEqual(attacker_pilot.pp_flags[index], 0)
        self.assertEqual(
            attacker.current_hp,
            calculate_max_hp(runtime.state, attacker.name),
        )
        self.assertEqual(
            attacker.current_energy,
            calculate_max_energy(runtime.state, attacker.name),
        )
        self.assertEqual(runtime.state.stage.area_attack_results, [])
        self.assertTrue(any(
            event.get("method") == "FieldMapScreen.setExperience:"
            and event.get("experience") == 60
            for event in runtime.state.scene_events
        ))
        self.assertEqual(
            runtime.state.scene_events[-1]["method"],
            "removeAllObjects",
        )

    def test_finish_area_attack_stops_after_first_record_when_game_over(self):
        runtime, _attacker, target, attacker_pilot, _target_pilot = self.make_runtime()
        attacker_pilot.experience = 100
        runtime.state.stage.is_game_over = True
        first = make_area_attack_result_record(
            target.name,
            self.result(damage=10, hit=True, critical=False, experience=15),
        )
        second = make_area_attack_result_record(
            target.name,
            self.result(damage=10, hit=True, critical=False, experience=25),
        )
        runtime.state.stage.area_attack_results.extend((first, second))
        document = parse_scenario("<begin 1>\n<end 1>\n", "area-game-over.txt")

        report = runtime.finish_area_attack(document)

        self.assertTrue(report.completed)
        self.assertTrue(report.stopped_for_game_over)
        self.assertEqual(len(report.processed_targets), 1)
        self.assertEqual(report.total_experience_before_pilot, 15)
        self.assertEqual(attacker_pilot.experience, 115)
        self.assertEqual(runtime.state.stage.area_attack_results, [])
        self.assertEqual(target.current_hp, 90)

    def test_finish_area_attack_fails_closed_when_game_over_state_is_unknown(self):
        runtime, _attacker, target, attacker_pilot, _target_pilot = self.make_runtime()
        runtime.state.stage.is_game_over = None
        before_will = attacker_pilot.will_power_change
        record = make_area_attack_result_record(
            target.name,
            self.result(damage=10, hit=True, critical=False, experience=15),
        )
        runtime.state.stage.area_attack_results.append(record)
        document = parse_scenario("<begin 1>\n<end 1>\n", "area-unknown-game-over.txt")

        report = runtime.finish_area_attack(document)

        self.assertFalse(report.completed)
        self.assertFalse(report.queue_cleared)
        self.assertIn("isGameOver is unresolved", report.unsupported_reason)
        self.assertEqual(runtime.state.stage.area_attack_results, [record])
        self.assertEqual(target.current_hp, 100)
        self.assertEqual(attacker_pilot.will_power_change, before_will)



    def test_arch_thunder_producer_builds_and_queues_target_results_in_live_order(self):
        runtime = HeadlessScenarioRuntime()
        attacker = runtime._unit("Tianerx Optimus")
        attacker.weapon_info_set = "tianerx_optimus"
        attacker.num_weapons = 6
        attacker.ammo = None
        attacker.attack_adjust = 0
        attacker.cell_position = Position(0, 0)
        attacker.pilot_name = "Tiana"
        resolve_unit_info(attacker)
        attacker_pilot = runtime._pilot("Tiana")
        attacker_pilot.unit_name = attacker.name
        attacker_pilot.level = 11
        attacker_pilot.experience = 0
        attacker_pilot.will_power = 113
        attacker_pilot.will_power_change = 0

        first = runtime._unit("PyroKnight")
        first.cell_position = Position(1, 1)
        first.current_hp = calculate_max_hp(runtime.state, first.name)
        first.min_hp = 0
        first.pilot_name = "Luke"
        first_pilot = runtime._pilot("Luke")
        first_pilot.unit_name = first.name
        first_pilot.level = 8
        first_pilot.experience = 0
        first_pilot.will_power = 100

        second = runtime._unit("Inishiard")
        second.cell_position = Position(2, 1)
        second.current_hp = calculate_max_hp(runtime.state, second.name)
        second.min_hp = 0
        second.pilot_name = None

        runtime.state.stage.active_unit = attacker.name
        runtime.state.stage.active_weapon = 5
        runtime.state.field_screen_focus_cell = Position(1, 1)
        runtime.state.map_controller_focus_cell = Position(1, 1)
        runtime.state.stage.live_units[:] = [
            attacker.name, first.name, second.name
        ]
        grid = FieldTypeGrid(
            path="<arch-thunder-test>",
            width=3,
            height=2,
            field_types=(1, 1, 1, 1, 1, 1),
        )
        hp_before = (first.current_hp, second.current_hp)

        report = runtime.produce_arch_thunder_attack_results(
            grid,
            {
                first.name: (0, 99),
                second.name: (99, None),
            },
        )

        self.assertEqual(report.attacker_unit_name, attacker.name)
        self.assertEqual(report.aim_point, Position(1, 1))
        self.assertEqual(report.attack_range, 3)
        self.assertEqual(
            [(target.unit_name, target.distance) for target in report.targets],
            [(first.name, 0), (second.name, 1)],
        )
        self.assertTrue(report.targets[0].result.hit)
        self.assertFalse(report.targets[1].result.hit)
        self.assertEqual(
            [record.unit_name for record in runtime.state.stage.area_attack_results],
            [first.name, second.name],
        )
        self.assertEqual(
            [len(record.attack_result_data)
             for record in runtime.state.stage.area_attack_results],
            [0x30, 0x30],
        )
        self.assertEqual(
            (first.current_hp, second.current_hp),
            hp_before,
            "areaAttackResultWithWeapon:againstUnit: builds results but does not commit HP",
        )
        self.assertEqual(
            runtime.state.scene_events[-1]["type"],
            "arch_thunder_attack_results_produced",
        )

    def test_arch_thunder_producer_requires_resolved_stage_focus_and_active_weapon(self):
        runtime = HeadlessScenarioRuntime()
        attacker = runtime._unit("Tianerx Optimus")
        attacker.weapon_info_set = "tianerx_optimus"
        attacker.num_weapons = 6
        attacker.cell_position = Position(0, 0)
        resolve_unit_info(attacker)
        pilot = runtime._pilot("Tiana")
        attacker.pilot_name = pilot.name
        pilot.unit_name = attacker.name
        pilot.level = 11
        pilot.will_power = 113
        target = runtime._unit("PyroKnight")
        target.cell_position = Position(1, 1)
        runtime.state.stage.active_unit = attacker.name
        runtime.state.stage.active_weapon = 5
        runtime.state.stage.live_units[:] = [attacker.name, target.name]
        grid = FieldTypeGrid(
            path="<arch-thunder-test>",
            width=2,
            height=2,
            field_types=(1, 1, 1, 1),
        )
        with self.assertRaisesRegex(ValueError, "focusCell"):
            runtime.produce_arch_thunder_attack_results(
                grid, {target.name: (99, None)}
            )
        self.assertEqual(runtime.state.stage.area_attack_results, [])
        runtime.state.field_screen_focus_cell = Position(1, 1)
        runtime.state.map_controller_focus_cell = Position(1, 1)
        runtime.state.stage.active_weapon = 4
        with self.assertRaisesRegex(ValueError, "activeWeapon"):
            runtime.produce_arch_thunder_attack_results(
                grid, {target.name: (99, None)}
            )
        self.assertEqual(runtime.state.stage.area_attack_results, [])

    def test_arch_thunder_producer_preflights_all_rolls_before_queue_mutation(self):
        runtime = HeadlessScenarioRuntime()
        attacker = runtime._unit("Tianerx Optimus")
        attacker.weapon_info_set = "tianerx_optimus"
        attacker.num_weapons = 6
        attacker.ammo = None
        attacker.cell_position = Position(0, 0)
        resolve_unit_info(attacker)
        pilot = runtime._pilot("Tiana")
        attacker.pilot_name = pilot.name
        pilot.unit_name = attacker.name
        pilot.level = 11
        pilot.will_power = 113
        target = runtime._unit("PyroKnight")
        target.cell_position = Position(1, 1)
        target.current_hp = calculate_max_hp(runtime.state, target.name)
        target.min_hp = 0
        target.pilot_name = "Luke"
        target_pilot = runtime._pilot("Luke")
        target_pilot.level = 8
        target_pilot.unit_name = target.name
        runtime.state.stage.active_unit = attacker.name
        runtime.state.stage.active_weapon = 5
        runtime.state.field_screen_focus_cell = Position(1, 1)
        runtime.state.map_controller_focus_cell = Position(1, 1)
        runtime.state.stage.live_units[:] = [attacker.name, target.name]
        grid = FieldTypeGrid(
            path="<arch-thunder-test>",
            width=2,
            height=2,
            field_types=(1, 1, 1, 1),
        )
        with self.assertRaisesRegex(ValueError, "roll pair"):
            runtime.produce_arch_thunder_attack_results(grid, {})

        self.assertEqual(runtime.state.stage.area_attack_results, [])

    def test_native_area_attack_orders_arch_thunder_results_resources_and_finish_turn_without_battle(self):
        runtime = HeadlessScenarioRuntime()
        attacker = runtime._unit("Tianerx Optimus")
        attacker.weapon_info_set = "tianerx_optimus"
        attacker.num_weapons = 6
        attacker.ammo = (-1, -1, -1, -1, -1, 2)
        attacker.attack_adjust = 0
        attacker.cell_position = Position(0, 0)
        attacker.pilot_name = "Tiana"
        resolve_unit_info(attacker)

        pilot = runtime._pilot("Tiana")
        resolve_pilot_info(pilot)
        pilot.unit_name = attacker.name
        pilot.level = 11
        pilot.experience = 0
        pilot.will_power = 113
        pilot.will_power_change = 0
        pilot.faction = 0
        pilot.player_controlled = True
        attacker.current_energy = calculate_max_energy(runtime.state, attacker.name)

        stage = runtime.state.stage
        stage.active_unit = attacker.name
        runtime.state.field_screen_focus_cell = Position(1, 1)
        runtime.state.map_controller_focus_cell = Position(1, 1)
        stage.live_units[:] = [attacker.name]
        stage.active_weapon = None
        stage.did_attack = False
        stage.attack_area = Region(0, 0, 3, 3)
        stage.turn_finished_condition_signaled = False
        stage.is_game_over = False

        grid = FieldTypeGrid(
            path="<native-area-attack-test>",
            width=1,
            height=1,
            field_types=(1,),
        )
        energy_before = attacker.current_energy

        area_report = runtime.area_attack(grid, {})

        self.assertEqual(area_report.active_unit_name, attacker.name)
        self.assertEqual(area_report.pilot_name, pilot.name)
        self.assertTrue(area_report.player_controlled)
        self.assertFalse(area_report.player_pilot_save_requested)
        self.assertEqual(area_report.weapon_index, 5)
        self.assertEqual(area_report.area_weapon_id, 0)
        self.assertEqual(area_report.producer.targets, ())
        self.assertEqual(area_report.resources.weapon_name, "Arch Thunder")
        self.assertEqual(area_report.resources.energy_cost, 150)
        self.assertEqual(area_report.resources.energy_before, energy_before)
        self.assertEqual(area_report.resources.energy_after, max(0, energy_before - 150))
        self.assertEqual(area_report.resources.ammo_before, 2)
        self.assertEqual(area_report.resources.ammo_after, 1)
        self.assertEqual(area_report.resources.will_power_change_delta, -15)
        self.assertEqual(attacker.ammo[5], 1)
        self.assertEqual(attacker.current_energy, max(0, energy_before - 150))
        self.assertEqual(pilot.will_power_change, -15)
        self.assertTrue(stage.area_attack_resources_consumed)
        self.assertEqual(stage.area_attack_resource_unit, attacker.name)
        self.assertEqual(stage.area_attack_resource_weapon, 5)
        self.assertEqual(stage.active_weapon, 5)
        self.assertTrue(stage.did_attack)
        self.assertIsNone(stage.attack_area)
        self.assertTrue(stage.turn_finished_condition_signaled)
        self.assertEqual(stage.area_attack_results, [])

        event_types = [event["type"] for event in runtime.state.scene_events]
        produced_index = event_types.index("arch_thunder_attack_results_produced")
        resource_index = event_types.index("area_attack_weapon_resources_consumed")
        did_attack_index = event_types.index("area_attack_did_attack_set")
        signal_index = event_types.index("turn_finished_condition_signaled")
        self.assertLess(produced_index, resource_index)
        self.assertLess(resource_index, did_attack_index)
        self.assertLess(did_attack_index, signal_index)

        document = parse_scenario(
            "<begin 1>\\n<end 1>\\n",
            "native-area-attack-turn.txt",
        )
        finish_report = runtime.finish_turn_combat_branch(document)

        self.assertIsNotNone(finish_report)
        self.assertTrue(finish_report.resource_costs_verified)
        self.assertIsNone(finish_report.unsupported_reason)
        self.assertIsNotNone(finish_report.area_attack_finish)
        self.assertTrue(finish_report.area_attack_finish.completed)
        self.assertEqual(finish_report.area_attack_finish.processed_targets, [])
        self.assertIsNone(stage.battle, "native areaAttack does not use a Battle object")
        self.assertFalse(stage.area_attack_resources_consumed)
        self.assertIsNone(stage.area_attack_resource_unit)
        self.assertIsNone(stage.area_attack_resource_weapon)
        self.assertEqual(stage.area_attack_results, [])
        self.assertEqual(pilot.will_power_change, 0)




    def test_native_non_player_generic_area_attack_queues_results_consumes_resources_once_and_finishes(self):
        runtime = HeadlessScenarioRuntime()
        attacker = runtime._unit("Legnus")
        attacker.cell_position = Position(10, 10)
        attacker.pilot_name = "Tiana"
        resolve_unit_info(attacker)

        pilot = runtime._pilot("Tiana")
        resolve_pilot_info(pilot)
        pilot.unit_name = attacker.name
        pilot.faction = 0
        pilot.player_controlled = False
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
            unit.min_hp = 0
            unit.current_energy = calculate_max_energy(runtime.state, unit.name)
            unit.stored_item = None
            unit.stored_item_id = None
            targets.append(unit)

        stage = runtime.state.stage
        stage.active_unit = attacker.name
        stage.live_units[:] = [attacker.name, *(unit.name for unit in targets)]
        stage.active_weapon = None
        stage.did_attack = False
        stage.attack_area = Region(0, 0, 20, 20)
        stage.turn_finished_condition_signaled = False
        stage.is_game_over = False

        grid = FieldTypeGrid(
            path="<native-generic-area-turn>",
            width=21,
            height=21,
            field_types=(1,) * (21 * 21),
        )
        rolls = {
            unit.name: (0, 99)
            for unit in targets
        }
        energy_before = attacker.current_energy
        ammo_before = attacker.ammo

        report = runtime.area_attack(grid, rolls)

        self.assertFalse(report.player_controlled)
        self.assertTrue(report.player_pilot_save_requested)

        self.assertEqual(report.area_weapon_id, 4)
        self.assertEqual(report.weapon_index, 5)
        self.assertIsInstance(report.producer, __import__(
            "tools.headless_runtime", fromlist=["GenericAreaAttackProductionReport"]
        ).GenericAreaAttackProductionReport)
        self.assertEqual(report.producer.area_class_name, "BigBangAttackArea")
        self.assertEqual(report.producer.area_reach, 4)
        self.assertEqual(report.producer.gain, 3)
        self.assertEqual(
            tuple(item.unit_name for item in report.producer.targets),
            tuple(unit.name for unit in targets),
        )
        self.assertEqual(len(stage.area_attack_results), 3)
        self.assertEqual(report.resources.energy_before, energy_before)
        self.assertEqual(report.resources.energy_after, attacker.current_energy)
        self.assertEqual(attacker.ammo[-1], ammo_before[-1] - 1)
        self.assertEqual(report.resources.ammo_after, attacker.ammo[-1])
        self.assertTrue(stage.area_attack_resources_consumed)
        self.assertEqual(stage.area_attack_resource_unit, attacker.name)
        self.assertEqual(stage.area_attack_resource_weapon, 5)
        self.assertTrue(stage.did_attack)
        self.assertIsNone(stage.attack_area)
        self.assertTrue(stage.turn_finished_condition_signaled)

        methods = [event.get("method") for event in runtime.state.scene_events]
        self.assertIn("FieldMapScreen.savePlayerPilot:", methods)
        self.assertLess(
            methods.index("FieldMapScreen.savePlayerPilot:"),
            methods.index("FieldMapScreen.showAreaAttackSceneByUnit:"),
        )
        self.assertIn("-[GameStage genericAreaAttackByUnit:weapon:isEvent:damage:]", methods)
        self.assertLess(
            methods.index("-[GameStage genericAreaAttackByUnit:weapon:isEvent:damage:]"),
            methods.index("Unit.usedWeapon:"),
        )
        self.assertLess(methods.index("Unit.usedWeapon:"), methods.index("GameStage.didAttack"))
        self.assertLess(methods.index("GameStage.didAttack"), methods.index("signalTurnFinished"))

        document = parse_scenario(
            "<begin 1>\n<end 1>\n",
            "native-generic-area-turn.txt",
        )
        finish = runtime.finish_turn_combat_branch(document)

        self.assertIsNotNone(finish)
        self.assertTrue(finish.resource_costs_verified)
        self.assertIsNotNone(finish.area_attack_finish)
        self.assertTrue(finish.area_attack_finish.completed)
        self.assertEqual(len(finish.area_attack_finish.processed_targets), 3)
        self.assertEqual(stage.area_attack_results, [])
        self.assertFalse(stage.area_attack_resources_consumed)
        self.assertTrue(all(unit.current_hp < calculate_max_hp(runtime.state, unit.name) for unit in targets))

if __name__ == "__main__":
    unittest.main()
