from __future__ import annotations

import unittest

from tools.weapon_info import (
    NATIVE_WEAPON_RECORDS,
    NATIVE_WEAPON_TABLE_OFFSETS,
    NATIVE_WEAPON_TABLES,
    OPTIMUS_TIANERX_WEAPONS,
    native_weapon_table,
)


class NativeWeaponTableTests(unittest.TestCase):
    def test_extracts_the_complete_native_table_layout(self):
        self.assertEqual(len(NATIVE_WEAPON_TABLE_OFFSETS), 44)
        self.assertEqual(NATIVE_WEAPON_TABLE_OFFSETS[0], 0)
        self.assertEqual(NATIVE_WEAPON_TABLE_OFFSETS[-1], 151)
        self.assertEqual(len(NATIVE_WEAPON_RECORDS), 151)
        self.assertEqual(len(NATIVE_WEAPON_TABLES), 43)
        self.assertEqual(
            tuple(len(NATIVE_WEAPON_TABLES[i]) for i in range(43)),
            (4, 6, 4, 6, 4, 3, 5, 6, 4, 3, 4, 4, 6, 6, 5, 4, 5, 4,
             3, 3, 3, 3, 3, 4, 3, 2, 3, 2, 3, 5, 4, 3, 2, 3, 2, 2,
             2, 3, 2, 2, 1, 3, 2),
        )

    def test_each_record_has_the_native_signed_words_and_byte_flags(self):
        for index, record in enumerate(NATIVE_WEAPON_RECORDS):
            with self.subTest(index=index, name=record.name):
                self.assertTrue(record.name)
                self.assertEqual(len(record.values), 14)
                self.assertEqual(len(record.flags), 2)
                self.assertTrue(all(
                    isinstance(value, int) and not isinstance(value, bool)
                    and -(1 << 31) <= value <= (1 << 31) - 1
                    for value in record.values
                ))
                self.assertTrue(all(
                    isinstance(flag, int) and not isinstance(flag, bool)
                    and 0 <= flag <= 255
                    for flag in record.flags
                ))

    def test_existing_optimus_table_is_exact_unit_id_one_slice(self):
        self.assertIs(OPTIMUS_TIANERX_WEAPONS, NATIVE_WEAPON_TABLES[1])
        self.assertEqual(
            tuple(record.name for record in OPTIMUS_TIANERX_WEAPONS),
            ("Thunder Pulse", "Rapier", "Lightning Blade", "Lightning Vortex",
             "Thunderbolt", "Arch Thunder"),
        )
        self.assertEqual(
            tuple(record.ammo_capacity for record in OPTIMUS_TIANERX_WEAPONS),
            (-1, -1, -1, -1, -1, -1),
        )

    def test_area_weapon_ids_are_decoded_from_final_weapon_records(self):
        expected = {
            1: (0, "Arch Thunder"),
            3: (1, "Breath of Fire"),
            6: (2, "Judgement"),
            7: (3, "The Last Judgement"),
            12: (4, "The Abyss"),
            13: (5, "The Abyss"),
            14: (6, "The Big Bang"),
            15: (7, "Hecatomb"),
        }
        actual = {
            unit_id: (table[-1].values[2], table[-1].name)
            for unit_id, table in NATIVE_WEAPON_TABLES.items()
            if table[-1].area_attack_marker == 0
        }
        self.assertEqual(actual, expected)

    def test_table_lookup_rejects_non_native_and_invalid_ids(self):
        for value in (-1, 43, True, 1.0, "1"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    native_weapon_table(value)
        self.assertEqual(native_weapon_table(2), NATIVE_WEAPON_TABLES[2])


if __name__ == "__main__":
    unittest.main()
