"""用虚构素材验证试读统计，不按题材或字数给剧本评分。"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "screenplay/scripts/pace.py"


class PaceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "draft.json"
        speaker = "旅客"
        script = dict(title="末班车", revision="试读", source="虚构",
                      characters={speaker: {"identity": "旅客"}})
        events = [{"id": "Z", "kind": "text", "text": "站台广播"}]
        for kind in ("dialogue", "inner", "offscreen", "narration", "system", "device"):
            events.append(dict(id=kind, kind=kind, speaker=speaker, language="Chinese",
                               text="等 A2！", direction="犹豫"))
        events.append({"id": "A", "kind": "sfx", "text": "脚步声"})
        scene = dict(origin="原创", place="站台", space="外", time="夜", entry="等车", exit="上车")
        script["scenes"] = [dict(scene, id="S1", events=events[:3]),
                            dict(scene, id="S2", events=events[3:])]
        self.path.write_text(json.dumps(script), encoding="utf-8")

    def run_tool(self, *args):
        raw = self.path.read_bytes()
        proc = subprocess.run([sys.executable, "-B", TOOL, self.path, *args],
                              text=True, capture_output=True)
        self.assertEqual(raw, self.path.read_bytes())
        return proc

    def test_voice_only_in_script_order(self):
        result = self.run_tool("--before", "A", "--before", "dialogue", "--before", "offscreen")
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(list(report["beforeEvent"].items()), [("dialogue", 0), ("offscreen", 6), ("A", 18)])
        self.assertEqual(report["spokenCharacters"], 18)
        self.assertNotIn("targetSeconds", report)

    def test_explicit_target_only(self):
        report = json.loads(self.run_tool("--seconds", "12").stdout)
        self.assertEqual(report, {"spokenCharacters": 18, "beforeEvent": {},
                                  "targetSeconds": 12, "charactersPerTargetSecond": 1.5})

    def test_no_silent_fallback(self):
        for args in [("--before", "missing"), ("--seconds", "0"), ("--seconds", "nan"),
                     ("--seconds", "inf"), ("--seconds", "-1")]:
            with self.subTest(args=args):
                result = self.run_tool(*args)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")
