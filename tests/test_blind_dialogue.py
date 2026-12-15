"""读稿与盲读都从结构稿导出，盲读只改变说明信息的可见性。"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / "screenplay/scripts/script.py"


class BlindDialogueTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "draft.json"
        scene = dict(origin="原创", place="站台", space="外", time="夜", entry="等车", exit="上车")
        silent = [dict(id="A", kind="action", text="起身"),
                  dict(id="T", kind="text", text="列车晚点"),
                  dict(id="S", kind="sfx", text="汽笛声")]
        self.data = dict(title="无名测试", revision="某版", source="虚构",
                         characters={"林芳": {"identity": "旅客"}, "小齐": {"identity": "站务员"}},
                         scenes=[dict(scene, id="Z", events=silent)])

    def run_script(self, *args):
        raw = json.dumps(self.data, ensure_ascii=False).encode()
        self.path.write_bytes(raw)
        result = subprocess.run([sys.executable, "-B", TOOL, self.path, *args],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(raw, self.path.read_bytes())
        return result.stdout

    def test_preserve_voice_channels_and_order(self):
        def voice(eid, kind, name, line):
            return dict(id=eid, kind=kind, speaker=name, language="Chinese",
                        text=line, direction="轻声", performance=dict(role=name, objective="赶车"))
        first = self.data["scenes"][0]
        first["events"].extend([voice("E9", "dialogue", "林芳", "等等！"),
                                voice("E4", "inner", "林芳", "别又晚了。"),
                                voice("E2", "offscreen", "小齐", "等等！")])
        self.data["scenes"].append(dict(first, id="B", events=[
            voice("E3", "narration", "林芳", "那天没下雨。"),
            voice("E5", "device", "小齐", "请注意。"),
            voice("E6", "system", "小齐", "已到站。")]))
        self.assertEqual(self.run_script("--blind-dialogue"),
                         "【片段 1】\n声音1：等等！\n声音1[OS]：别又晚了。\n声音2[画外]：等等！\n"
                         "【片段 2】\n声音1[VO]：那天没下雨。\n声音2[设备]：请注意。\n声音2[系统]：已到站。\n")
        self.assertIn("林芳[OS]（轻声）：别又晚了。", self.run_script())

    def test_silent_scene(self):
        self.assertEqual(self.run_script("--blind-dialogue"), "")
        self.assertIn("△ 起身", self.run_script())
