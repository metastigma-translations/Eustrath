from __future__ import annotations

import os
import unittest
from pathlib import Path

from tools.desktop_prototype import TERRAIN_COLORS, load_desktop_session, parse_tile_rows
from tools.runtime_state import Position


class DesktopPrototypeTests(unittest.TestCase):
    def test_parse_tile_rows_preserves_native_codes_and_orientation(self):
        rows = parse_tile_rows("pl rd\nwo fr\n", "fixture.fd")
        self.assertEqual(rows, (("pl", "rd"), ("wo", "fr")))

    def test_parse_tile_rows_rejects_ragged_rows(self):
        with self.assertRaisesRegex(ValueError, "expected 2 cells, got 1"):
            parse_tile_rows("pl rd\nwo\n", "bad.fd")

    def test_palette_has_readable_colors_for_native_field_codes(self):
        self.assertEqual(TERRAIN_COLORS["pl"], "#829568")
        self.assertEqual(TERRAIN_COLORS["l1"], "#628f9d")
        self.assertEqual(TERRAIN_COLORS["--"], "#18232b")
        self.assertTrue(all(value.startswith("#") for value in TERRAIN_COLORS.values()))

    def test_original_stage01_loads_and_player_move_uses_native_runtime(self):
        archive = os.environ.get("EUSTRATH_ORIGINAL_ARCHIVE_ROOT")
        if not archive:
            self.skipTest("set EUSTRATH_ORIGINAL_ARCHIVE_ROOT to original Stage01 inputs")
        root = Path(archive)
        session = load_desktop_session(root / "Stage01.isn", root / "Stage01.fd")
        self.assertEqual((session.field_grid.width, session.field_grid.height), (30, 30))
        self.assertEqual(session.active_unit_name, "Huben Draknir")
        self.assertEqual(len(session.state.stage.live_units), 8)
        move = session.move_active_unit(11, 16)
        self.assertTrue(move.reachable)
        self.assertTrue(move.did_move)
        self.assertEqual(session.state.units["Huben Draknir"].cell_position, Position(11, 16))
        self.assertTrue(session.state.stage.did_move)


if __name__ == "__main__":
    unittest.main()
