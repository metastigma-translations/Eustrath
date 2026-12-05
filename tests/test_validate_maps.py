import unittest

from tools.validate_maps import parse_map_text


class ValidateMapsTests(unittest.TestCase):
    def test_parses_rectangular_map(self):
        result = parse_map_text("pl pl\nr1 ws\n", "fixture.fd")
        self.assertEqual((result.width, result.height, result.cells), (2, 2, 4))
        self.assertEqual(result.tile_counts, {"pl": 2, "r1": 1, "ws": 1})

    def test_ignores_blank_lines(self):
        result = parse_map_text("\npl ws\n\n", "fixture.fd")
        self.assertEqual((result.width, result.height), (2, 1))

    def test_rejects_ragged_rows(self):
        with self.assertRaisesRegex(ValueError, "expected 2 cells, got 1"):
            parse_map_text("pl ws\nr1\n", "bad.fd")

    def test_rejects_bad_tile_token(self):
        with self.assertRaisesRegex(ValueError, "invalid tile token"):
            parse_map_text("pl tile\n", "bad.fd")

    def test_rejects_empty_map(self):
        with self.assertRaisesRegex(ValueError, "contains no rows"):
            parse_map_text("\n  \n", "empty.fd")


if __name__ == "__main__":
    unittest.main()
