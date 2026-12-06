import unittest

from tools.area_attack import (
    AREA_ATTACK_RESULT_SIZE,
    decode_area_attack_result_record,
    make_area_attack_result_record,
)
from tools.runtime_state import AttackResult


class AreaAttackResultRecordTests(unittest.TestCase):
    def make_result(self):
        return AttackResult(
            damage=0x01020304,
            hp=0x11121314,
            experience=0x21222324,
            level=0x31323334,
            hit=True,
            critical=False,
            destroyed=True,
            native_word_0x14=0x41424344,
            native_word_0x18=0x51525354,
            native_word_0x1c=0x61626364,
            native_word_0x20=0x71727374,
            native_word_0x24=-0x01020304,
            native_word_0x28=-0x11121314,
            native_word_0x2c=-0x21222324,
        )

    def test_record_is_exactly_0x30_bytes_with_native_field_offsets(self):
        source = self.make_result()
        record = make_area_attack_result_record("Enemy", source)
        data = record.attack_result_data
        self.assertEqual(len(data), AREA_ATTACK_RESULT_SIZE)
        self.assertEqual(data[0:16], bytes.fromhex(
            "04030201141312112423222134333231"
        ))
        self.assertEqual(data[0x10:0x14], bytes((1, 0, 1, 0)))
        self.assertEqual(data[0x14:0x30], bytes.fromhex(
            "44434241545352516463626174737271"
            "fcfcfdfeececedeedcdcddde"
        ))

    def test_native_data_with_bytes_semantics_snapshot_source_at_creation(self):
        source = self.make_result()
        record = make_area_attack_result_record("Enemy", source)
        source.damage = 999
        source.native_word_0x20 = 888
        decoded = decode_area_attack_result_record(record)
        self.assertEqual(decoded.damage, 0x01020304)
        self.assertEqual(decoded.native_word_0x20, 0x71727374)

    def test_round_trip_preserves_signed_words_and_flags(self):
        result = self.make_result()
        record = make_area_attack_result_record("Enemy", result)
        decoded = decode_area_attack_result_record(record)
        self.assertEqual(decoded, result)

    def test_unknown_fields_and_non_boolean_flags_fail_closed(self):
        result = self.make_result()
        result.critical = None
        with self.assertRaisesRegex(ValueError, "critical"):
            make_area_attack_result_record("Enemy", result)
        result.critical = False
        result.native_word_0x24 = None
        with self.assertRaisesRegex(ValueError, "word_0x24"):
            make_area_attack_result_record("Enemy", result)

    def test_invalid_payload_size_and_mutable_buffer_are_rejected(self):
        from tools.runtime_state import AreaAttackResultRecord
        for payload in (b"", bytes(0x2f), bytes(0x31), bytearray(0x30)):
            record = AreaAttackResultRecord("Enemy", payload)
            with self.subTest(length=len(payload)):
                with self.assertRaises(ValueError):
                    decode_area_attack_result_record(record)


if __name__ == "__main__":
    unittest.main()
