"""Offline coverage and routing checks for the screenplay library."""
import re
import runpy
import unittest
from collections import Counter
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
METHODS = runpy.run_path(str(SKILL / "scripts/find_method.py"))
REF = SKILL / "references"
lookup = METHODS["lookup"]
cards = list(METHODS["rows"](REF / "methods.md"))


class MethodTests(unittest.TestCase):
    def test_coverage(self):
        expected = dict.fromkeys("影视化改编 戏剧结构 人物塑造 空间叙事 情绪设计 视听表达 节奏控制 长线叙事 主题表达".split(), 5)
        expected.update(观众心理=6, 对白设计=6, 类型融合=3)
        self.assertEqual(Counter(group for group, _ in cards), expected)
        names = {row[0] for _, row in cards}
        self.assertEqual(len(names), 60)
        self.assertTrue(set(METHODS["ALIASES"]) <= names)
        for group, count in expected.items():
            self.assertEqual(lookup(group).count("【"), count)

    def test_choices_and_sources(self):
        examples = (REF / "scene-library.md").read_text(encoding="utf-8")
        refs = set(re.findall(r"^## (A\d+)", examples, re.M))
        refs.update("入场 看片 改编 对白 剪辑 声音".split())
        for group, row in cards:
            with self.subTest(group=group, name=row[0]):
                self.assertEqual(len(row), 7)
                self.assertTrue(all(row))
                self.assertNotEqual(row[2], row[3])
                self.assertTrue(set(row[-1].split("、")) <= refs)
                for query in row[:2]:
                    self.assertIn(row[0], lookup(query).splitlines()[0])

    def test_entrances(self):
        modes = list(METHODS["rows"](REF / "entrances.md"))
        self.assertEqual([r[0] for _, r in modes],
                         "环境先行 人物先行 事件先行 声音先行 结果先行 直接进入".split())
        for _, row in modes:
            self.assertEqual(len(row), 5)
            self.assertTrue(all(row))
            self.assertIn(row[2], lookup(row[0]))
            self.assertIn(row[2], lookup("入场六案"))

    def test_free_text(self):
        for q, match in [
            ("怎么过渡到另一条线", "多线交织"), ("对话太像背书", "口语化"),
            ("不想把心里话说出来", "叙述外化"), ("开场拖沓", "场景进入"),
            ("恐怖和喜剧怎么结合", "恐怖与喜剧"), ("不知道谁做主", "话语权"),
            ("角色很扁平", "人物欲望"), ("结局太仓促", "余韵"),
            ("怎么做饭", "无匹配"), ("", "无匹配"),
        ]:
            with self.subTest(query=q):
                self.assertIn(match, lookup(q).splitlines()[0])


if __name__ == "__main__":
    unittest.main()
