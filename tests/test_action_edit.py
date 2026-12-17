"""Tests for action-edit schema, motion/audio telemetry, dialogue speed safety, and deterministic assembly."""
import json
import runpy
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ANALYZE = runpy.run_path(str(ROOT / "action-edit/scripts/analyze.py"))
ASSEMBLE = runpy.run_path(str(ROOT / "action-edit/scripts/assemble.py"))


def make_synthetic_clip(path: Path, duration: float = 3.0):
    subprocess.run(
        [
            "ffmpeg", "-v", "error", "-y",
            "-f", "lavfi", "-i", f"testsrc2=size=320x180:rate=24:duration={duration}",
            "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=48000:duration={duration}",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(path),
        ],
        check=True,
    )


class ActionEditTests(unittest.TestCase):
    def test_analyze_validate_and_assemble_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            c1, c2 = d / "c1.mp4", d / "c2.mp4"
            make_synthetic_clip(c1, 3.0)
            make_synthetic_clip(c2, 3.0)

            info1 = ANALYZE["analyze_clip"](c1)
            self.assertAlmostEqual(info1["duration"], 3.0, delta=0.15)
            self.assertTrue(info1["hasAudio"])
            self.assertGreater(len(info1["timeline"]), 5)

            bad_plan = {
                "version": 1,
                "title": "bad",
                "fps": 24,
                "resolution": {"width": 320, "height": 180},
                "clips": [
                    {
                        "id": "G01",
                        "source": str(c1),
                        "segments": [{"start": 0.0, "end": 2.0, "speed": 1.25, "hasDialogue": True}],
                    }
                ],
            }
            errs = ASSEMBLE["validate_plan"](bad_plan, d)
            self.assertTrue(any("含对白分段禁止变速" in e for e in errs))

            plan = {
                "version": 1,
                "title": "unit-test-action",
                "fps": 24,
                "resolution": {"width": 320, "height": 180},
                "audio": {"targetLufs": -16.0, "defaultCrossfade": 0.08},
                "clips": [
                    {
                        "id": "G01",
                        "source": str(c1),
                        "segments": [
                            {"start": 0.2, "end": 1.2, "speed": 1.25, "hasDialogue": False},
                            {"start": 1.2, "end": 2.2, "speed": 1.0, "hasDialogue": True},
                        ],
                        "impacts": [
                            {
                                "at": 0.8,
                                "why": "测试重击",
                                "hitStopFrames": 2,
                                "impactFrameStyle": "cinematic_flash",
                                "shake": "medium",
                                "punchZoom": 1.06,
                                "flashIntensity": 0.25,
                                "whooshLead": 0.5,
                                "subPunch": 0.6,
                            }
                        ],
                    },
                    {
                        "id": "G02",
                        "source": str(c2),
                        "audioCrossfadeIn": 0.1,
                        "segments": [{"start": 0.0, "end": 2.0, "speed": 0.9, "hasDialogue": False}],
                        "impacts": [
                            {
                                "at": 1.0,
                                "why": "测试终击",
                                "hitStopFrames": 2,
                                "impactFrameStyle": "bw_contrast",
                                "shake": "heavy",
                                "punchZoom": 1.08,
                                "preImpactDip": {"duration": 0.22, "gain": 0.2},
                                "whooshLead": 0.6,
                                "subPunch": 0.85,
                            }
                        ],
                    },
                ],
            }
            plan_path = d / "edit-plan.json"
            plan_path.write_text(json.dumps(plan), encoding="utf-8")
            out_dir = d / "out"
            report = ASSEMBLE["assemble"](plan_path, out_dir)
            self.assertTrue((out_dir / "raw-concat.mp4").is_file())
            self.assertTrue((out_dir / "edited-final.mp4").is_file())
            self.assertGreater(report["rawDuration"], 5.5)
            # 0.8s + 1.0s + 2/24s + 2.22s ~= 4.1s
            self.assertLess(report["editedDuration"], report["rawDuration"] - 1.0)
            subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", str(out_dir / "edited-final.mp4"), "-f", "null", "-"], check=True)

    def test_pre_impact_dip_ducks_audio_before_hit(self):
        import numpy as np

        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            c = d / "tone.mp4"
            make_synthetic_clip(c, 2.5)
            base_clip = {"id": "C", "source": str(c), "segments": [{"start": 0.0, "end": 2.0, "speed": 1.0}], "impacts": []}
            dip_clip = {
                "id": "C",
                "source": str(c),
                "segments": [{"start": 0.0, "end": 2.0, "speed": 1.0}],
                "impacts": [{"at": 1.0, "why": "必杀蓄压", "preImpactDip": {"duration": 0.24, "gain": 0.2}}],
            }
            _, aud_plain = ASSEMBLE["render_clip"](base_clip, d, 320, 180, 24)
            _, aud_dip = ASSEMBLE["render_clip"](dip_clip, d, 320, 180, 24)
            sr = ASSEMBLE["AUDIO_SR"]
            # Check the 100ms right before 1.0s is significantly attenuated
            win = slice(int(0.88 * sr), int(0.98 * sr))
            rms_plain = float(np.sqrt(np.mean(aud_plain[win] ** 2)))
            rms_dip = float(np.sqrt(np.mean(aud_dip[win] ** 2)))
            self.assertLess(rms_dip, rms_plain * 0.35)


if __name__ == "__main__":
    unittest.main()
