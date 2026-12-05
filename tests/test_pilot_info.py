from __future__ import annotations

import unittest

from tools.runtime_state import PilotState
from tools.pilot_info import (
    PILOT_INFOS,
    PILOT_PP_THRESHOLDS,
    find_pilot_info,
    pilot_pp_level,
    resolve_pilot_info,
    set_pilot_level,
    PILOT_BATTLE_PP_USED_INDICES,
    clear_pilot_pp_flags,
    pilot_battle_pp_used,
)


class PilotInfoTests(unittest.TestCase):
    def test_extracts_all_34_native_pilot_definitions(self):
        self.assertEqual(len(PILOT_INFOS), 34)
        luke = find_pilot_info("Luke")
        self.assertIsNotNone(luke)
        self.assertEqual(luke.pilot_id, 1)
        self.assertEqual(luke.common_name, "Braferd")
        self.assertEqual(
            (
                luke.ability.offense_power,
                luke.ability.defense_power,
                luke.ability.accuracy,
                luke.ability.dexterity,
                luke.ability.agility,
                luke.ability.wave_power,
                luke.ability.initial_will_power,
                luke.ability.min_critical,
                luke.ability.pilot_exp,
            ),
            (120, 106, 108, 110, 103, 118, 115, 3, 500),
        )
        self.assertIsNone(find_pilot_info("Braferd"))

    def test_resolve_initializes_pilot_id_abilities_will_and_pp_arrays(self):
        pilot = PilotState(name="Luke")
        resolve_pilot_info(pilot)
        self.assertEqual(pilot.pilot_id, 1)
        self.assertEqual(pilot.ability.offense_power, 120)
        self.assertEqual(pilot.ability.initial_will_power, 115)
        self.assertEqual(pilot.will_power, 115)
        self.assertEqual(pilot.level, 0)
        self.assertEqual(pilot.experience, 0)
        self.assertEqual(pilot.pp_levels, (0,) * 15)
        self.assertEqual(pilot.pp_flags, (0,) * 15)
        self.assertFalse(pilot.is_doom_pilot)
        self.assertFalse(pilot.is_mad_elemental)

    def test_special_pilot_types_derive_from_native_ids(self):
        doom = PilotState(name="Ascard")
        mad = PilotState(name="Mad Elemental")
        resolve_pilot_info(doom)
        resolve_pilot_info(mad)
        self.assertEqual(doom.pilot_id, 9)
        self.assertTrue(doom.is_doom_pilot)
        self.assertFalse(doom.is_mad_elemental)
        self.assertEqual(mad.pilot_id, 33)
        self.assertFalse(mad.is_doom_pilot)
        self.assertTrue(mad.is_mad_elemental)

    def test_native_pp_unlock_table_and_threshold_search(self):
        self.assertEqual(len(PILOT_PP_THRESHOLDS), 34)
        self.assertEqual(len(PILOT_PP_THRESHOLDS[0]), 15)
        self.assertEqual(PILOT_PP_THRESHOLDS[0][6], (0, 8, 57, 999, 999))
        self.assertEqual(pilot_pp_level(0, 6, 0), 1)
        self.assertEqual(pilot_pp_level(0, 6, 8), 2)
        self.assertEqual(pilot_pp_level(0, 6, 57), 3)
        self.assertEqual(PILOT_PP_THRESHOLDS[1][10], (14, 64, 999, 999, 999))
        self.assertEqual(pilot_pp_level(1, 10, 13), 0)
        self.assertEqual(pilot_pp_level(1, 10, 14), 1)
        self.assertEqual(pilot_pp_level(1, 10, 64), 2)

    def test_set_level_caps_at_99_and_recalculates_all_pp_levels(self):
        pilot = PilotState(name="Luke")
        resolve_pilot_info(pilot)
        pilot.experience = 1234
        set_pilot_level(pilot, 200, clear_experience=True)
        self.assertEqual(pilot.level, 99)
        self.assertEqual(pilot.experience, 0)
        self.assertEqual(pilot.pp_levels[10], 2)
        self.assertEqual(pilot.pp_flags, (0,) * 15)

        set_pilot_level(pilot, 14, clear_experience=False)
        self.assertEqual(pilot.level, 14)
        self.assertEqual(pilot.pp_levels[10], 1)
        self.assertEqual(pilot.experience, 0)

    def test_resolve_is_idempotent_and_does_not_reset_runtime_pp_state(self):
        pilot = PilotState(name="Tiana")
        resolve_pilot_info(pilot)
        pilot.pp_levels = tuple([9] * 15)
        pilot.pp_flags = tuple([1] * 15)
        pilot.level = 8
        resolve_pilot_info(pilot)
        self.assertEqual(pilot.pp_levels, (9,) * 15)
        self.assertEqual(pilot.pp_flags, (1,) * 15)
        self.assertEqual(pilot.level, 8)

    def test_invalid_ids_and_pp_indices_fail_closed(self):
        with self.assertRaisesRegex(ValueError, "0..33"):
            pilot_pp_level(34, 0, 1)
        with self.assertRaisesRegex(ValueError, "0..14"):
            pilot_pp_level(0, 15, 1)


class PilotBattlePPUseTests(unittest.TestCase):
    def make_pilot(self):
        pilot = PilotState(name="Tiana")
        resolve_pilot_info(pilot)
        pilot.pp_levels = tuple(range(15))
        pilot.pp_flags = (1,) * 15
        return pilot

    def test_battle_pp_used_clears_exact_native_index_vector_only(self):
        pilot = self.make_pilot()
        levels_before = pilot.pp_levels

        cleared = pilot_battle_pp_used(pilot)

        self.assertEqual(cleared, (0, 1, 2, 3, 4, 6, 9, 12, 14))
        self.assertEqual(cleared, PILOT_BATTLE_PP_USED_INDICES)
        expected = [1] * 15
        for index in cleared:
            expected[index] = 0
        self.assertEqual(pilot.pp_flags, tuple(expected))
        self.assertEqual(pilot.pp_levels, levels_before)

    def test_clear_pp_flags_validates_all_inputs_before_mutating(self):
        pilot = self.make_pilot()
        before = pilot.pp_flags
        with self.assertRaisesRegex(ValueError, "0..14"):
            clear_pilot_pp_flags(pilot, (2, 15))
        self.assertEqual(pilot.pp_flags, before)

    def test_clear_pp_flags_fails_closed_for_missing_or_malformed_native_array(self):
        pilot = self.make_pilot()
        pilot.pp_flags = None
        with self.assertRaisesRegex(ValueError, "15-entry"):
            pilot_battle_pp_used(pilot)
        pilot.pp_flags = (1,) * 14
        with self.assertRaisesRegex(ValueError, "15-entry"):
            pilot_battle_pp_used(pilot)
        pilot.pp_flags = (1,) * 14 + (256,)
        with self.assertRaisesRegex(ValueError, "unsigned byte"):
            pilot_battle_pp_used(pilot)


if __name__ == "__main__":
    unittest.main()
