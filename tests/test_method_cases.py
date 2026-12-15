"""只核验研究索引、检索与通用约束，不依赖外部媒体。"""
import re
import runpy
import unittest
from pathlib import Path

METHOD = runpy.run_path(str(Path(__file__).resolve().parents[1] /
                           "screenplay/scripts/find_method.py"))


class Comparisons(unittest.TestCase):
    def test_reachable_evidence(self):
        terms = {r[0] for file in ("methods.md", "entrances.md")
                 for _, r in METHOD["rows"](METHOD["ROOT"] / file)}
        sections = list(METHOD["comparisons"]())
        self.assertGreaterEqual(len(sections), 10)
        urls = set()
        for tags, section in sections:
            self.assertTrue(tags and tags <= terms, tags)
            self.assertEqual(section.count("\n### "), 2)
            for card in section.split("\n### ")[1:]:
                match = re.search(r' (\d+):(\d+)–.*?\]\((https://[^)?]+(?:\?t=(\d+))?)\)', card)
                self.assertIsNotNone(match, card)
                minutes, seconds, url, start = match.groups()
                if "bilibili.com/" in url:
                    self.assertEqual(int(minutes)*60 + int(seconds), int(start))
                else:
                    self.assertRegex(url, r"^https://www\.douyin\.com/video/\d+$")
                self.assertLess(int(seconds), 60)
                self.assertNotIn(url, urls)
                urls.add(url)
                for key in card.splitlines()[0].split("｜")[1].split("、"):
                    self.assertIn(url, METHOD["lookup_cases"](key, 6))

    def test_scene_problems(self):
        for question, name in [("怎么交代规则", "交代规则"), ("换话题", "换话题"),
                               ("情绪没有落点", "落点"), ("两人走位混乱", "两人走位")]:
            with self.subTest(question=question):
                result = METHOD["lookup_cases"](question)
                self.assertIn(name, result.split("## ", 1)[-1].splitlines()[0])

    def test_audience_and_performance_questions(self):
        for problem, method in [
            ("过程省了以后只剩结果", "合理省略"),
            ("观众看不出谁完成了交接", "合理省略"),
            ("怎么表现人物有没有察觉", "叙述外化"),
            ("日常对话里人物僵硬", "情绪递进"),
            ("反应太弱", "情绪递进"),
        ]:
            with self.subTest(problem=problem):
                self.assertEqual(next(METHOD["search"](problem))[1][0], method)
                self.assertIn(method, METHOD["lookup_cases"](problem))

    def test_rewriting_and_pacing_are_distinct(self):
        for query, expected in [
            ("开篇不吸引人", "核心体验"), ("卖点太晚", "核心体验"),
            ("照搬小说", "剧情再造"), ("情节只有转述", "剧情再造"),
            ("剧情拖沓", "情节压缩"), ("情绪没有落点", "情绪释放"),
        ]:
            with self.subTest(query=query):
                group, row = next(METHOD["search"](query))
                self.assertEqual(row[0], expected)
                self.assertIn(f"【{group} · {expected}】", METHOD["lookup"](query))

    def test_dialogue_and_adaptation_needs(self):
        for query, expected in [
            ("想用对白推进情节", "对话推进"), ("人物只会自言自语", "对话推进"),
            ("光看动作看不懂剧情", "声画叙事"), ("需要增加画外音", "声画叙事"),
            ("旁白太少", "声画叙事"), ("旁白太多", "叙述外化"),
            ("互动没有后果", "互动后果"), ("配角工具人", "互动后果"),
            ("改编太保守", "剧情再造"), ("台词像背书", "口语化"),
        ]:
            with self.subTest(query=query):
                self.assertEqual(next(METHOD["search"](query))[1][0], expected)

    def test_pacing_keeps_distinct_causes(self):
        for query, expected in [
            ("进正戏太慢", "入场时机"), ("开头铺垫太长", "入场时机"),
            ("对白太长", "对话取舍"), ("人物来回空转", "对话取舍"),
            ("台词太密", "对话取舍"), ("对话太少", "对话推进"),
            ("剧情拖沓", "情节压缩"), ("节奏太快", "余韵"),
        ]:
            with self.subTest(query=query):
                group, row = next(METHOD["search"](query))
                self.assertEqual(row[0], expected)
                self.assertIn(f"【{group} · {expected}】", METHOD["lookup"](query, 1))

    def test_dialogue_register_and_private_speech(self):
        for query, expected in [
            ("对白不自然", "口语化"), ("人物混声", "人物口吻"),
            ("角色说话都一样", "人物口吻"), ("几个角色的口吻很像同一个人", "人物口吻"),
            ("分不清谁在说话", "人物口吻"),
            ("对白真人化", "口语化"), ("小说腔", "口语化"), ("不像真人说话", "口语化"),
            ("熟人互报背景", "口语化"), ("心里话像小说", "心声与旁白"),
            ("内心独白像小说", "心声与旁白"), ("心声像旁白", "心声与旁白"),
            ("旁白生硬", "心声与旁白"), ("旁白太多", "叙述外化"),
        ]:
            with self.subTest(query=query):
                self.assertEqual(next(METHOD["search"](query))[1][0], expected)
        methods = [row[0] for _, row in METHOD["search"]("对白和心里话不像真人说话")]
        self.assertIn("口语化", methods)
        self.assertIn("心声与旁白", methods)

    def test_scope(self):
        cases = METHOD["lookup_cases"]
        self.assertIn("视线关系", cases("怎么表现目光错开"))
        self.assertIn("信息差", cases("观众先看见"))
        self.assertIn("场景进入", cases("开场"))
        self.assertIn("暂无配对片例", cases("无关查询"))
        self.assertEqual(cases("话语权").count("\n### "), 2)
        self.assertGreater(cases("话语权", 2).count("\n### "), 2)
        self.assertNotIn("https://", METHOD["lookup"]("沉默"))
        self.assertIn("直接进入", METHOD["lookup"]("开场"))
