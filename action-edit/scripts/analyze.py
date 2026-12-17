"""Analyze motion energy, audio transients, dead tails, and candidate impact peaks in action clips."""
import argparse
import json
import subprocess
from pathlib import Path

import numpy as np


def probe_clip(path: Path) -> dict:
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "stream=codec_type,width,height,r_frame_rate,avg_frame_rate:format=duration",
        "-of", "json", str(path),
    ]
    data = json.loads(subprocess.check_output(cmd, text=True))
    v = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
    a = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
    if not v:
        raise ValueError(f"No video stream in {path}")
    rate = v.get("avg_frame_rate") or v.get("r_frame_rate") or "24/1"
    num, den = (map(float, rate.split("/")) if "/" in rate else (float(rate), 1.0))
    return {
        "path": str(path),
        "duration": round(float(data["format"]["duration"]), 3),
        "width": int(v["width"]),
        "height": int(v["height"]),
        "fps": round(num / den, 3) if den else 24.0,
        "hasAudio": a is not None,
    }


def extract_motion(path: Path, sample_fps: int = 8, w: int = 160, h: int = 90) -> np.ndarray:
    cmd = [
        "ffmpeg", "-v", "error", "-i", str(path),
        "-vf", f"fps={sample_fps},scale={w}:{h},format=gray",
        "-f", "rawvideo", "-pix_fmt", "gray", "-",
    ]
    raw = subprocess.check_output(cmd)
    n = len(raw) // (w * h)
    if n < 2:
        return np.zeros(max(1, n), dtype=np.float32)
    frames = np.frombuffer(raw[: n * w * h], dtype=np.uint8).reshape(n, h, w).astype(np.float32)
    diffs = np.mean(np.abs(frames[1:] - frames[:-1]), axis=(1, 2))
    return np.concatenate([[diffs[0]], diffs])


def extract_audio_rms(path: Path, bins: int, duration: float, sr: int = 16000) -> np.ndarray:
    cmd = [
        "ffmpeg", "-v", "error", "-i", str(path),
        "-ac", "1", "-ar", str(sr), "-f", "f32le", "-",
    ]
    raw = subprocess.check_output(cmd)
    samples = np.frombuffer(raw, dtype=np.float32)
    if len(samples) == 0 or bins <= 0:
        return np.zeros(max(1, bins), dtype=np.float32)
    per_bin = max(1, int(round(duration * sr / bins)))
    out = np.zeros(bins, dtype=np.float32)
    for i in range(bins):
        seg = samples[i * per_bin : (i + 1) * per_bin]
        if len(seg):
            out[i] = float(np.sqrt(np.mean(seg * seg)))
    return out


def analyze_clip(path: Path) -> dict:
    info = probe_clip(path)
    sample_fps = 8
    motion_8 = extract_motion(path, sample_fps=sample_fps)
    # Aggregate into 0.25s bins (2 samples per bin)
    n_bins = max(1, int(np.ceil(info["duration"] / 0.25)))
    motion_bins = np.zeros(n_bins, dtype=np.float32)
    for i in range(n_bins):
        seg = motion_8[i * 2 : (i + 1) * 2]
        motion_bins[i] = float(np.mean(seg)) if len(seg) else 0.0
    audio_bins = extract_audio_rms(path, n_bins, info["duration"]) if info["hasAudio"] else np.zeros(n_bins, dtype=np.float32)

    med_m = float(np.median(motion_bins)) if len(motion_bins) else 0.0
    max_m = float(np.max(motion_bins)) if len(motion_bins) else 1.0
    max_a = float(np.max(audio_bins)) if len(audio_bins) else 1.0
    norm_m = motion_bins / max(max_m, 1e-6)
    norm_a = audio_bins / max(max_a, 1e-6)
    impact_score = 0.55 * norm_m + 0.45 * norm_a

    # Detect sluggish head & static/dead tail (motion < 40% of median)
    low_thresh = max(1.2, med_m * 0.45)
    head_low = 0
    while head_low < n_bins and motion_bins[head_low] < low_thresh:
        head_low += 1
    tail_low = 0
    while tail_low < n_bins and motion_bins[n_bins - 1 - tail_low] < low_thresh:
        tail_low += 1

    # Local impact peaks spaced at least 0.75s apart
    peaks = []
    for i in range(1, n_bins - 1):
        if impact_score[i] >= impact_score[i - 1] and impact_score[i] >= impact_score[i + 1] and impact_score[i] >= 0.45:
            t = round((i + 0.5) * 0.25, 2)
            if not peaks or t - peaks[-1]["at"] >= 0.75:
                peaks.append({
                    "at": t,
                    "score": round(float(impact_score[i]), 3),
                    "motion": round(float(motion_bins[i]), 2),
                    "audioRms": round(float(audio_bins[i]), 4),
                })
    peaks.sort(key=lambda x: x["score"], reverse=True)

    info["summary"] = {
        "medianMotion": round(med_m, 2),
        "peakMotion": round(max_m, 2),
        "sluggishHeadSec": round(head_low * 0.25, 2),
        "staticTailSec": round(tail_low * 0.25, 2),
        "suggestedTailTrimAt": round(max(0.0, info["duration"] - tail_low * 0.25), 2) if tail_low >= 3 else None,
        "candidateImpacts": sorted(peaks[:6], key=lambda x: x["at"]),
    }
    info["timeline"] = [
        {
            "t": round(i * 0.25, 2),
            "motion": round(float(motion_bins[i]), 2),
            "audioRms": round(float(audio_bins[i]), 4),
        }
        for i in range(n_bins)
    ]
    return info


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("clips", nargs="+", type=Path)
    parser.add_argument("--out", type=Path, help="Write JSON telemetry to file")
    args = parser.parse_args()
    results = [analyze_clip(p) for p in args.clips]
    text = json.dumps({"clips": results}, ensure_ascii=False, indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
        print(f"Wrote analysis for {len(results)} clips to {args.out}")
    else:
        print(text)


if __name__ == "__main__":
    main()
