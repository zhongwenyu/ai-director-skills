"""Offline checks for the shared expression catalog and its lookup command."""
import json
import runpy
import subprocess
import sys
import unittest
from collections import Counter
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "micro-expression/scripts/search_expression.py"
library = runpy.run_path(str(SCRIPT))
cards = library["load_cards"]()


def lookup(*terms):
    return library["search"](cards, terms)


class MicroExpressionTests(unittest.TestCase):
    def test_catalog_and_round_trip(self):
        self.assertEqual([c["id"] for c in cards], [f"{i:02d}" for i in range(1, 91)])
        self.assertCountEqual(Counter(c["category"] for c in cards).values(), [10] * 5 + [5] * 8)
        self.assertEqual(len({c["prompt"] for c in cards}), len(cards))
        for card in cards:
            with self.subTest(number=card["id"]):
                self.assertTrue(all(card.values()))
                self.assertEqual(lookup(card["id"]), [card])
                self.assertEqual(lookup(card["name"])[0], card)
                for keyword in card["keywords"]:
                    self.assertIn(card, lookup(keyword))

    def test_find_expression_by_intent_and_action(self):
        self.assertEqual(lookup("害羞", "低头")[0]["id"], "01")
        self.assertEqual(lookup("害羞", "悄悄看")[0]["id"], "05")
        self.assertEqual(lookup("闭嘴笑")[0]["id"], "11")
        self.assertEqual(lookup("紧张", "微笑不露齿"), [])

    def test_similar_actions(self):
        self.assertEqual({c["category"] for c in lookup("轻咬唇")}, {"害羞与羞涩", "紧张"})
        self.assertEqual([c["id"] for c in lookup("紧张", "咬唇")], ["67"])
        self.assertEqual([c["id"] for c in lookup("露齿")], ["18"])
        self.assertEqual([c["id"] for c in lookup("不露齿")], ["11"])
        self.assertNotIn("55", [c["id"] for c in lookup("低头")])

    def test_cli_from_another_directory(self):
        result = subprocess.check_output(
            [sys.executable, "-B", str(SCRIPT), "微笑 不露牙"], cwd=SCRIPT.parents[2], text=True)
        self.assertEqual(json.loads(result), lookup("11"))
