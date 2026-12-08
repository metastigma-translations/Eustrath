from __future__ import annotations

import unittest

from tools.dialogue_format import parse_dialogue_line


class DialogueFormatTests(unittest.TestCase):
    def test_speaker_expression_display_name_and_position_anchor(self) -> None:
        raw = "TianaCasual-sensing, Tiana @ $pos(8 23): body stays exact"
        parsed = parse_dialogue_line(raw, 64)
        self.assertEqual(parsed.kind, "speaker")
        self.assertEqual(parsed.line, 64)
        self.assertEqual(parsed.speaker_expression_raw, "TianaCasual-sensing")
        self.assertEqual(parsed.display_name_raw, "Tiana")
        self.assertEqual(parsed.anchor_raw, "$pos(8 23)")
        self.assertEqual(parsed.prefix_references, ("pos",))
        self.assertEqual(parsed.body_raw, " body stays exact")
        self.assertEqual(parsed.raw_line, raw)

    def test_named_anchor_and_no_display_name(self) -> None:
        parsed = parse_dialogue_line("Luke-weak @ Huben Draknir: text")
        self.assertEqual(parsed.speaker_expression_raw, "Luke-weak")
        self.assertIsNone(parsed.display_name_raw)
        self.assertEqual(parsed.anchor_raw, "Huben Draknir")

    def test_question_suffix_is_retained_as_part_of_opaque_expression(self) -> None:
        parsed = parse_dialogue_line("Evelin-huh ?: text")
        self.assertEqual(parsed.speaker_expression_raw, "Evelin-huh ?")

    def test_choice_identifier_is_opaque(self) -> None:
        parsed = parse_dialogue_line("- s5_mountains : choice")
        self.assertEqual(parsed.kind, "choice")
        self.assertEqual(parsed.choice_identifier_raw, "s5_mountains")
        self.assertIsNone(parsed.speaker_expression_raw)

    def test_side_reference_without_anchor_is_preserved(self) -> None:
        parsed = parse_dialogue_line("Speaker-calm $side(ally): body")
        self.assertEqual(parsed.prefix_references, ("side",))
        self.assertIn("$side(ally)", parsed.prefix_raw)
        self.assertIsNone(parsed.anchor_raw)

    def test_top_level_colon_not_reference_argument_colon(self) -> None:
        parsed = parse_dialogue_line("Speaker-calm @ $pos(8 23): a:b")
        self.assertEqual(parsed.anchor_raw, "$pos(8 23)")
        self.assertEqual(parsed.body_raw, " a:b")

    def test_unclassified_line_is_lossless(self) -> None:
        raw = "raw text without delimiter"
        parsed = parse_dialogue_line(raw, 9)
        self.assertEqual(parsed.kind, "unclassified")
        self.assertFalse(parsed.has_separator)
        self.assertEqual(parsed.raw_line, raw)
        self.assertEqual(parsed.body_raw, "")


if __name__ == "__main__":
    unittest.main()
