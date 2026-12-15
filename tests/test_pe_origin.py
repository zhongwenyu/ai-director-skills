"""Keep directing choices distinct from constraints, without changing the creative content."""
import copy
import json
import runpy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1] / "h3-context"
context = runpy.run_path(str(SKILL / "scripts/check.py"))
render = context["render_pe"]


class OriginTests(unittest.TestCase):
    def setUp(self):
        self.plan = json.loads((SKILL / "references/example.json").read_text(encoding="utf8"))

    def test_markers_only_annotate_the_actors_choices(self):
        before = copy.deepcopy(self.plan)
        pe = render(self.plan)
        self.assertEqual(self.plan, before)
        self.assertEqual(context["check"](self.plan), [])
        self.assertEqual(pe.splitlines()[0], render(self.plan, mark_actions=False).splitlines()[0])
        self.assertNotIn(self.plan["context"]["audience"], pe)
        for shot in self.plan["shots"]:
            for beat in shot["beats"]:
                for cue in beat.get("signals", []):
                    tag = "〔原定〕" if cue["action"] == "keep" else "〔演法〕"
                    self.assertIn(f'{tag}{cue["subject"]}（{cue["dimension"]}）{cue["cue"]}', pe)
                    if "why" in cue:
                        self.assertNotIn(cue["why"], pe)
                for line in beat.get("lines", []):
                    self.assertIn(f'：“{line["text"]}”　〔演法〕', pe)
                    self.assertIn(f'{line["source"]}/{line["route"]} [{line["language"]}]', pe)
                    self.assertNotIn(line["why"], pe)
        unmarked = "\n".join(s for s in pe.splitlines() if not s.startswith("编译说明　"))
        self.assertEqual(unmarked.replace("〔原定〕", "").replace("〔演法〕", ""),
                         render(self.plan, mark_actions=False))

    def test_delivery_survives_without_extending_speech_to_the_beat_end(self):
        beat = self.plan["shots"][0]["beats"][1]
        line = beat["lines"][0]
        self.assertLess(line["window"][1], beat["window"][1])
        for delivery in ({"pause": "句中略停"},
                         {"pace": "前缓后快", "stress": "你", "ending": "落音干脆",
                          "sync": "学徒听到重音才抬眼"}):
            with self.subTest(delivery=delivery):
                line["delivery"] = delivery
                self.assertEqual(context["check"](self.plan), [])
                pe = render(self.plan)
                row, = (r for r in pe.splitlines() if "onscreen/sync" in r)
                self.assertIn("1–2.2 秒", row)
                self.assertIn("1–4 秒", pe)
                self.assertIn(line["text"], row)
                self.assertEqual(row.split("〔演法〕", 1)[1],
                                 "，".join(f"{k}={v}" for k, v in delivery.items()))

    def test_only_decision_changed(self):
        original = render(self.plan)
        line = next(line for shot in self.plan["shots"] for beat in shot["beats"]
                    for line in beat.get("lines", []))
        line["action"] = "keep"
        line.pop("why")
        self.assertEqual(context["check"](self.plan), [])
        self.assertEqual(render(self.plan), original.replace("”　〔演法〕", "”　〔原定〕"))

    def test_effect_and_motion_keep_order_but_not_rationale(self):
        beat = self.plan["shots"][-1]["beats"][-1]
        beat["choreography"] = [dict(subject="笔", phases=["提起", "落下"], action="keep", evidence="board")]
        beat["vfx"] = [dict(subject="墨", phase="渗开", appearance="淡墨", action="enhance",
                            why="私有说明", evidence="board")]
        self.assertEqual(context["check"](self.plan), [])
        pe = render(self.plan)
        self.assertLess(pe.index("〔原定〕动作编排"), pe.index("〔演法〕特效"))
        self.assertIn("提起 → 落下", pe)
        self.assertIn("淡墨", pe)
        self.assertNotIn("evidence=", pe)
        self.assertNotIn("私有说明", pe)

    def test_compile_guidance_cannot_satisfy_source_coverage(self):
        data = dict(group=self.plan["group"], board="", duration=self.plan["locks"]["duration"],
                    aspectRatio=self.plan["locks"]["aspectRatio"])
        compare = context["compare_studio"]
        self.assertEqual(compare(self.plan, data), [])
        for token in ("〔演法〕", "〔原定〕", "编译说明"):
            with self.subTest(token=token):
                data["plan"] = {"sourceCoverage": [{"mode": "prompt", "sourceText": token}]}
                self.assertEqual(len(compare(self.plan, data)), 1)

    def test_shot_events_require_actual_content(self):
        data = dict(group=self.plan["group"], duration=6, aspectRatio="16:9")
        compare = context["compare_studio"]
        for event in ("[画面文字] 〔演法〕", "[SFX] 〔原定〕", "叠话　〔演法〕"):
            with self.subTest(event=event):
                data["board"] = f"### 1 0–4 秒\n{event}\n### 2 4–6 秒"
                self.assertEqual(compare(self.plan, data), ["1 缺少音效、画面文字或叠话"])
                plan = copy.deepcopy(self.plan)
                plan["shots"][0]["sound"] += event
                self.assertEqual(compare(plan, data), [])

    def test_review_excludes_dialogue_and_mandatory_stillness(self):
        first, second = self.plan["shots"][0]["beats"][:2]
        first["signals"][0]["cue"] = "表演按原分镜保持静止。"
        trial = first["signals"][1]
        trial["cue"] = "她推不动门又舍不得松手。"
        trial["why"] = "只能自己做决定。"
        second["lines"][0]["text"] = "只能我去。"
        self.assertEqual(list(context["performance_review"](self.plan)), [])
        trial["cue"] = "固定机位，画面静止。"
        trial["dimension"] = "camera"
        self.assertEqual(list(context["performance_review"](self.plan)), [])

    def test_review_locates_optional_motion_and_actual_speech_onset(self):
        first, second = self.plan["shots"][0]["beats"][:2]
        first["signals"][1]["cue"] = "全程保持原姿势，只让眼睛动。"
        first["choreography"] = [dict(subject="学徒", phases=["左肩不动", "手指轻抬"],
                                      action="enhance", why="试演", evidence="board")]
        line = second["lines"][0]
        line["window"] = [1.3, 2.2]
        line["delivery"] = {"sync": "Keep the chin motionless."}
        before = copy.deepcopy(self.plan)
        self.assertEqual(context["check"](self.plan), [])
        self.assertEqual(list(context["performance_review"](self.plan)), [
            "1 0s signals[1]「全程」", "1 0s choreography[0]「肩不动」", "1 1.3s lines[0]「motionless」"])
        self.assertEqual(before, self.plan)

    def test_review_catches_disguised_posture_holds_without_blocking(self):
        first, second = self.plan["shots"][0]["beats"][:2]
        first["signals"][1]["cue"] = "稳扎不退步，手臂一直悬停在胸前。"
        second["lines"][0]["delivery"] = {"sync": "手悬停直到说完才放下"}
        self.assertEqual(context["check"](self.plan), [])
        notes = list(context["performance_review"](self.plan))
        self.assertEqual(len(notes), 2)
        self.assertIn("稳扎不退", notes[0])
        self.assertIn("悬停直到说完", notes[1])
        pe = render(self.plan)
        self.assertIn("入镜、动作、出镜交代本镜叙事锚点与交接边界", pe)
        self.assertIn("拍内动作按因果先后连贯推进", pe)

    def test_advice_never_changes_export_or_exit_status(self):
        first = self.plan["shots"][0]["beats"][0]
        first["signals"][1]["cue"] = "上身不动。"
        with tempfile.TemporaryDirectory() as path:
            f = Path(path) / "plan.json"
            f.write_text(json.dumps(self.plan), encoding="utf-8")
            result = subprocess.run([sys.executable, "-B", str(SKILL / "scripts/check.py"),
                                     str(f), "--pe"], text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("演法复核", result.stderr)
            self.assertNotIn("演法复核", result.stdout)
            self.assertEqual(result.stdout.rstrip(), render(self.plan))
