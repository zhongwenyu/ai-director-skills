"""Offline checks. No provider, account, media or running workstation required."""
import json
import re
import runpy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / "examples"
BOARD = ROOT / "storyboard/scripts/board.py"
sys.path.insert(0, str(BOARD.parent))
board = runpy.run_path(str(BOARD))
context = runpy.run_path(str(ROOT / "h3-context/scripts/check.py"))
camera = runpy.run_path(str(ROOT / "camera-director/scripts/search_camera.py"))


def read(name):
    return board["read_json"](EX / name)


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.script = read("screenplay.json")
        self.plan = read("episodes.json")
        self.boards = [read("EP001.json"), read("EP002.json")]
        self.first = self.boards[0]["groups"][0]

    def prepare(self):
        return board["prepare"](self.script, self.plan, self.boards)

    def test_schemas_and_local_links(self):
        for path in ROOT.glob("*/references/*.schema.json"):
            Draft202012Validator.check_schema(json.loads(path.read_text(encoding="utf-8")))
        for path in ROOT.rglob("*.md"):
            for url in re.findall(r'\]\(([^)#]+)', path.read_text(encoding="utf-8")):
                if "://" not in url:
                    self.assertTrue((path.parent / url).exists(), (path, url))

    def test_complete_order_and_unmodified_dialogue(self):
        self.boards.reverse()
        ordered, events, owners = self.prepare()
        self.assertEqual([x for _, ids, _ in ordered for x in ids], list(events))
        self.assertEqual(len(ordered), 2)
        lines = [e["text"] for e in events.values() if "speaker" in e]
        needs = board["asset_needs"](self.script, ordered, events, owners)
        self.assertCountEqual([line["text"] for v in needs["voices"] for line in v["uses"]], lines)
        rendered = board["director_text"](ordered[0][0], ordered[0][2], events, owners)
        self.assertEqual(rendered.count(events["E04"]["text"]), 1)
        self.assertNotIn(events["E04"]["performance"]["objective"], rendered)
        self.assertEqual(len(needs["images"]), 4)
        self.assertFalse(needs["missingBoards"])

    def test_new_event_order_is_authoritative_for_adapted_scripts(self):
        scene = self.script["scenes"][0]
        self.script["revision"] = "draft-rewrite"
        scene["origin"] = "改编原创，承接前场误解"
        events = scene["events"]
        events.pop(1)  # 本版删去原先的心声
        events.insert(1, {
            "id": "R21", "kind": "action", "text": "罗青往旁边让了让。",
            "performance": {"role": "罗青", "audience": "门口留出了两个人并排的位置。"},
        })
        idx, owners = board["index_script"](self.script)
        split = board["split_episodes"]
        with self.assertRaisesRegex(ValueError, "版本不一致"):
            split(self.script, self.plan, idx)
        self.plan["scriptRevision"] = self.script["revision"]
        episode = split(self.script, self.plan, idx)["EP001"]
        self.assertEqual(episode, ["E01", "R21", "E03", "E04", "E05"])
        body = board["render"](self.script["title"], episode, idx, owners)
        self.assertNotIn("[OS]", body)
        self.assertNotIn(scene["origin"], body)
        self.assertNotIn(idx["R21"]["performance"]["audience"], body)
        self.assertLess(body.index(idx["R21"]["text"]), body.index(idx["E03"]["text"]))

    def test_scene_can_be_understood_without_sync_speech(self):
        self.script["characters"]["讲述者"] = {"identity": "画外叙述", "kind": "voice"}
        for index, line in enumerate(self.first["lines"][1:], 2):
            event = self.script["scenes"][0]["events"][index]
            event.update(kind="narration", speaker="讲述者")
            event.pop("to", None)
            line["source"] = "narration"
        ordered, events, owners = self.prepare()
        text = board["director_text"](ordered[0][0], ordered[0][2], events, owners)
        for line in self.first["lines"]:
            event = events[line["event"]]
            label = "[OS]" if event["kind"] == "inner" else "[VO]"
            self.assertIn(event["speaker"] + label, text)
            self.assertEqual(text.count(event["text"]), 1)
        self.first["lines"][1]["source"] = "onscreen"
        with self.assertRaisesRegex(ValueError, "改动原始声源"):
            self.prepare()

    def test_voice_only_silent_and_variants(self):
        self.script["characters"]["报时"] = {"identity": "广播", "kind": "voice"}
        self.script["scenes"][0]["events"][1].update(speaker="报时", kind="device")
        self.first["lines"][0]["source"] = "device"
        self.script["characters"]["过客"] = {"identity": "路人"}
        self.first["shots"][0]["cast"]["过客"] = "便装"
        self.first["shots"][0]["cast"]["罗青"] = "另一造型"
        self.boards = self.boards[:1]
        needs = board["asset_needs"](self.script, *self.prepare())
        images = [i["name"] for i in needs["images"]]
        voices = [v["speaker"] for v in needs["voices"]]
        self.assertNotIn("报时", images)
        self.assertIn("报时", voices)
        self.assertIn("过客", images)
        self.assertNotIn("过客", voices)
        self.assertEqual(images.count("罗青"), 2)
        self.assertEqual(voices.count("罗青"), 1)
        self.assertEqual(needs["missingBoards"], ["EP002"])

    def test_free_profile_reaches_context_without_becoming_dialogue(self):
        name = next(iter(self.first["shots"][0]["cast"]))
        profile = "话少。\n\n遇事愿意替人担责。"
        self.script["characters"][name] = {"identity": "邻居", "profile": profile}
        ordered, events, owners = self.prepare()
        packet = board["context_packet"](self.script, ordered, events, owners, self.first["id"])
        self.assertEqual(packet["characters"][name]["profile"], profile)
        self.assertNotIn(profile, str(packet["group"]["lines"]))
        self.script["characters"][name]["profile"] = {"required": ["gesture"]}
        with self.assertRaises(ValueError):
            self.prepare()

    def test_unknown_or_changed_source(self):
        self.first["lines"][0]["source"] = "onscreen"
        with self.assertRaisesRegex(ValueError, "声源"):
            self.prepare()
        self.first["lines"][0]["source"] = "inner"
        self.first["shots"][1]["cast"].pop("罗青")
        with self.assertRaisesRegex(ValueError, "未出镜"):
            self.prepare()

    def test_duplicate_and_missing_event(self):
        self.first["shots"][2]["events"].append("E01")
        with self.assertRaisesRegex(ValueError, "已结束"):
            self.prepare()
        self.first["shots"][2]["events"] = ["E04"]
        with self.assertRaisesRegex(ValueError, "覆盖"):
            self.prepare()

    def test_same_live_speaker_overlap(self):
        self.script["scenes"][0]["events"][1]["kind"] = "dialogue"
        self.first["lines"][0].update(source="onscreen", window=[1.8, 4.5])
        self.first["lines"][1]["overlap"] = "假定抢话"
        with self.assertRaisesRegex(ValueError, "现场发声重叠"):
            self.prepare()

    def test_partitions_and_revision(self):
        self.plan["episodes"][1]["from"] = "E05"
        with self.assertRaisesRegex(ValueError, "分集端点"):
            self.prepare()
        self.plan["episodes"][1]["from"] = "E06"
        self.boards[1]["scriptRevision"] = "earlier"
        with self.assertRaisesRegex(ValueError, "旧版"):
            self.prepare()

    def test_timing_and_duplicates(self):
        self.first["shots"][0]["window"][1] = 5.6
        with self.assertRaisesRegex(ValueError, "秒开始"):
            self.prepare()
        self.first["shots"][0]["window"][1] = 5.8
        self.first["lines"].append(self.first["lines"][-1])
        with self.assertRaisesRegex(ValueError, "发声缺失"):
            self.prepare()

    def test_performance_example_survives_pe_rendering(self):
        example = ROOT / "h3-context/references/example.json"
        plan = json.loads(example.read_text(encoding="utf-8"))
        self.assertEqual(context["check"](plan), [])
        pe = context["render_pe"](plan)
        self.assertNotIn(plan["context"]["audience"], pe)
        cues = [signal for shot in plan["shots"] for beat in shot["beats"]
                for signal in beat.get("signals", []) if signal["action"] == "enhance"]
        self.assertTrue(cues)
        last = -1
        for signal in cues:
            self.assertNotIn(signal["why"], pe)
            last = pe.index(signal["cue"], last + 1)

    def test_studio_pe_is_self_contained(self):
        ordered, events, owners = self.prepare()
        ep, _, source = ordered[0]
        self.first["shots"][0].update(light="暖白应急灯", sound="心声转对白")
        raw = board["director_text"](ep, source, events, owners).split("\n## ")[1]
        plan = read("EP001-G01.context.json")
        data = dict(group=plan["group"], board=raw, duration=12, aspectRatio="16:9")
        compare = context["compare_studio"]
        self.assertTrue(compare(plan, data))  # unassigned inner voice
        line = plan["shots"][0]["beats"][0]["lines"][0]
        line["route"] = "voiceTracks"
        self.assertEqual(compare(plan, data), [])
        pe = context["render_pe"](plan)
        for key in ("entry", "exit", "camera", "action", "visible", "scene", "light", "sound"):
            shot = plan["shots"][0]
            original = shot[key]
            self.assertIn(original, pe)
            shot[key] = "丢失"
            self.assertTrue(compare(plan, data), key)
            shot[key] = original
        for private in (line["why"], plan["sources"]["board"]["detail"], plan["context"]["audience"]):
            self.assertNotIn(private, pe)
        for key, value in (("speaker", "某人"), ("text", "改句"), ("window", [1, 2]), ("source", "device")):
            original = line[key]
            line[key] = value
            self.assertTrue(compare(plan, data), key)
            line[key] = original
        self.assertTrue(compare(plan, dict(data, board=raw + "\n[SFX] 短铃声。")))
        self.assertTrue(compare(plan, dict(data, plan={"sourceCoverage": [{"mode": "prompt", "sourceText": "漏项"}]})))

    def test_event_only_beats_keep_visible_effects(self):
        plan = read("EP001-G01.context.json")
        beat = plan["shots"][-1]["beats"][-1]
        beat.pop("signals", None)
        beat["vfx"] = [dict(subject="灯", phase="消退", appearance="微光", residue="余晖",
                            evidence="board", action="enhance", why="内部判断")]
        beat["choreography"] = [dict(subject="手", phases=["松开", "放下"], evidence="board", action="keep")]
        self.assertEqual(context["check"](plan), [])
        pe = context["render_pe"](plan)
        self.assertIn("余晖", pe)
        self.assertIn("松开 → 放下", pe)
        self.assertNotIn("内部判断", pe)

    def test_camera_and_h3(self):
        cards = camera["load_cards"]()
        self.assertEqual(len(cards), len({c["id"] for c in cards}))
        self.assertEqual({c["move"] for c in camera["search"](cards, ["环绕"])}, {"arc"})
        plan = read("EP001-G01.context.json")
        packet = board["context_packet"](self.script, *self.prepare(), self.first["id"])
        self.assertNotIn("exit", packet["scenes"][0])
        self.assertEqual(context["check"](plan), [])
        self.assertEqual(context["compare_board"](plan, packet), [])
        plan["shots"][0]["beats"][0]["lines"][0]["text"] += "改"
        self.assertTrue(context["compare_board"](plan, packet))
        self.first["shots"][1]["cameraRef"] = next(c["id"] for c in cards if c["move"] == "sequence")
        with self.assertRaisesRegex(ValueError, "单镜"):
            self.prepare()

    def test_export_preserves_author_edits(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cmd = [sys.executable, "-B", str(BOARD), str(EX/"screenplay.json"), str(EX/"episodes.json")]
            def export(*boards):
                return subprocess.run(cmd + [str(EX/file) for file in boards] + ["--out", tmp],
                                      cwd=root, capture_output=True, text=True)
            self.assertEqual(export().returncode, 0)
            second = root / "EP002/script.md"
            second.write_text("作者改稿", encoding="utf-8")
            self.assertEqual(export("EP001.json").returncode, 0)
            self.assertEqual(second.read_text(encoding="utf-8"), "作者改稿")
            needs = root / "asset-needs.json"
            before = needs.read_bytes()
            self.assertNotEqual(export("EP001.json", "EP002.json").returncode, 0)
            self.assertEqual(before, needs.read_bytes())
            self.assertFalse((root / "EP002/storyboard.md").exists())


if __name__ == "__main__":
    unittest.main()
