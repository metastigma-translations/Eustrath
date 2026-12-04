import unittest

from tools.eustrath_des import (
    EUSTRATH_KEY,
    des_block,
    decrypt_scenario_bytes,
)


class DESTests(unittest.TestCase):
    def test_nist_des_known_answer_encrypt_and_decrypt(self):
        key = bytes.fromhex("133457799BBCDFF1")
        plaintext = bytes.fromhex("0123456789ABCDEF")
        ciphertext = bytes.fromhex("85E813540F0AB405")
        self.assertEqual(des_block(plaintext, key, decrypt=False), ciphertext)
        self.assertEqual(des_block(ciphertext, key, decrypt=True), plaintext)

    def test_eustrath_key_vector_and_unencrypted_tail(self):
        # Synthetic text only; this vector contains no original game dialogue.
        encrypted = bytes.fromhex(
            "8364916ce2ade0d44c529b296c7b0e758906cd61418e121458595a"
        )
        expected = b"Portable Eustrath vectorXYZ"
        self.assertEqual(EUSTRATH_KEY, bytes.fromhex("098b55f483c21089"))
        self.assertEqual(decrypt_scenario_bytes(encrypted), expected)

    def test_empty_and_short_inputs_are_preserved(self):
        self.assertEqual(decrypt_scenario_bytes(b""), b"")
        self.assertEqual(decrypt_scenario_bytes(b"tail"), b"tail")

    def test_rejects_wrong_key_size(self):
        with self.assertRaisesRegex(ValueError, "exactly 8 bytes"):
            des_block(b"12345678", b"short", decrypt=True)


if __name__ == "__main__":
    unittest.main()
