import unittest

from tools.scenario_parser import (
    CommentLine,
    Directive,
    TextLine,
    parse_scenario,
    tokenize_payload,
)


class ScenarioParserTests(unittest.TestCase):
    def test_parses_sections_directives_and_dialogue_without_losing_text(self):
        source = """<begin header>
#stage: A Test Stage
#mapfield: Stage01
<end header>
<begin 1> ;#when $time(100) timeelapsed, go 1
#set $unit(Huben Draknir) $pos(2 3) $attr(ablevel=8)
Luke-calm: A synthetic dialogue line.
#endchat
<end 1>
"""
        doc = parse_scenario(source, "fixture.txt")
        self.assertEqual(doc.diagnostics, [])
        self.assertEqual([s.label for s in doc.sections], ["header", "1"])
        header_directives = [n for n in doc.sections[0].nodes if isinstance(n, Directive)]
        self.assertEqual([n.name for n in header_directives], ["stage", "mapfield"])
        set_node = next(n for n in doc.sections[1].nodes if isinstance(n, Directive) and n.name == "set")
        refs = [t for t in set_node.tokens if t.kind == "REFERENCE"]
        self.assertEqual([t.name for t in refs], ["unit", "pos", "attr"])
        self.assertEqual(refs[0].argument, "Huben Draknir")
        self.assertEqual(refs[2].argument, "ablevel=8")
        self.assertTrue(any(isinstance(n, TextLine) and n.value.startswith("Luke-calm:") for n in doc.sections[1].nodes))
        self.assertEqual(doc.sections[1].begin_comment, "#when $time(100) timeelapsed, go 1")

    def test_disabled_lines_are_comments_not_executable_directives(self):
        doc = parse_scenario("<begin 1>\n;#when $unit(A) isdestroyed, go 2\n; Luke says hello\n<end 1>\n")
        self.assertEqual(doc.diagnostics, [])
        self.assertEqual(doc.directives(), [])
        self.assertEqual(sum(isinstance(n, CommentLine) for n in doc.sections[0].nodes), 2)

    def test_if_elseif_else_endif_nesting_and_colon_conditions(self):
        doc = parse_scenario("""<begin 1>
#if $unit(A) : $unit(B) is $attr(hpisbelow=50)
#if $flag(inner)
#appear $unit(A)
#endif
#elseif $flag(retreat)
#else
#endif ; trailing note
<end 1>
""")
        self.assertEqual(doc.diagnostics, [])
        nodes = [n for n in doc.sections[0].nodes if isinstance(n, Directive)]
        self.assertEqual([n.name for n in nodes], ["if", "if", "appear", "endif", "elseif", "else", "endif"])
        if_tokens = nodes[0].tokens
        self.assertIn(("PUNCT", ":"), [(t.kind, t.value) for t in if_tokens])

    def test_semicolon_inside_reference_or_quotes_is_not_a_comment(self):
        tokens = tokenize_payload('$attr(pattern="a;b") $unit(A;B) value')
        self.assertEqual(tokens[0].argument, 'pattern="a;b"')
        self.assertEqual(tokens[1].argument, "A;B")
        doc = parse_scenario('<begin 1>\n#playsound "fx;variant" ; comment\n<end 1>\n')
        node = next(n for n in doc.sections[0].nodes if isinstance(n, Directive))
        self.assertEqual(node.payload, '"fx;variant"')
        self.assertEqual(node.comment, "comment")

    def test_unmatched_and_mismatched_section_boundaries_are_reported(self):
        doc = parse_scenario("<begin 1>\n<end 2>\n<end 3>\n")
        self.assertEqual(len(doc.diagnostics), 2)
        self.assertIn("does not match", doc.diagnostics[0])
        self.assertIn("unmatched section end", doc.diagnostics[1])

    def test_conditional_errors_are_reported_with_lines(self):
        doc = parse_scenario("<begin 1>\n#else\n#if $unit(A)\n#else\n#else\n<end 1>\n")
        self.assertEqual(len(doc.diagnostics), 3)
        self.assertIn("without an open #if", doc.diagnostics[0])
        self.assertIn("duplicate #else", doc.diagnostics[1])
        self.assertIn("not closed before section boundary", doc.diagnostics[2])

    def test_apostrophe_in_item_name_does_not_hide_trailing_comment(self):
        doc = parse_scenario("<begin 1>\\n#earn $item(Knight's Ring) ; grant item\\n<end 1>\\n")
        node = next(n for n in doc.sections[0].nodes if isinstance(n, Directive))
        refs = [token for token in node.tokens if token.kind == "REFERENCE"]
        self.assertEqual(refs[0].argument, "Knight's Ring")
        self.assertEqual(node.comment, "grant item")

    def test_apostrophes_inside_plain_atoms_are_not_quote_delimiters(self):
        tokens = tokenize_payload("don't re-enter user's-zone")
        self.assertEqual([token.value for token in tokens], ["don't", "re-enter", "user's-zone"])

    def test_unknown_directives_are_preserved(self):
        doc = parse_scenario("<begin 1>\n#endchaat\n<end 1>\n")
        node = next(n for n in doc.sections[0].nodes if isinstance(n, Directive))
        self.assertEqual(node.name, "endchaat")
        self.assertEqual(node.payload, "")
        self.assertEqual(doc.diagnostics, [])


if __name__ == "__main__":
    unittest.main()
