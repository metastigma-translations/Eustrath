import unittest

from tools.analyze_scenarios import analyze_text


class AnalyzeScenariosTests(unittest.TestCase):
    def test_counts_directives_attributes_and_references(self):
        text = """#stage: Test
#mapfield: Stage01
#set $unit(A) $pos(1 2) $attr(ablevel=3)
#when $unit(A) isdestroyed, go 2
"""
        result = analyze_text(text)
        self.assertEqual(result["directive_counts"]["stage"], 1)
        self.assertEqual(result["directive_counts"]["set"], 1)
        self.assertEqual(result["attribute_counts"], {"ablevel": 1})
        self.assertEqual(result["reference_counts"]["unit"], 2)
        self.assertEqual(result["reference_counts"]["pos"], 1)
        self.assertEqual(result["header_counts"], {"mapfield": 1, "stage": 1})
        self.assertNotIn("Test", str(result))


if __name__ == "__main__":
    unittest.main()
