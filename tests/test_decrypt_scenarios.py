import tempfile
import unittest
from pathlib import Path

from tools.decrypt_scenarios import decrypt_file
from tools.eustrath_des import EUSTRATH_KEY


class DecryptScenarioFileTests(unittest.TestCase):
    def test_decrypts_synthetic_file_to_utf8(self):
        encrypted = bytes.fromhex(
            "8364916ce2ade0d44c529b296c7b0e758906cd61418e121458595a"
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source = root / "fixture.isn"
            destination = root / "out" / "fixture.txt"
            source.write_bytes(encrypted)
            size = decrypt_file(source, destination, EUSTRATH_KEY)
            self.assertEqual(size, len(b"Portable Eustrath vectorXYZ"))
            self.assertEqual(destination.read_bytes(), b"Portable Eustrath vectorXYZ")
            self.assertFalse(destination.with_name("fixture.txt.tmp").exists())

    def test_rejects_non_utf8_decryption(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source = root / "broken.isn"
            destination = root / "out" / "broken.txt"
            source.write_bytes(b"\xff" * 8)
            with self.assertRaises(UnicodeDecodeError):
                decrypt_file(source, destination)
            self.assertFalse(destination.exists())


if __name__ == "__main__":
    unittest.main()
