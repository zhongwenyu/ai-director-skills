"""Deterministic kinetic action-sequence editor executing a validated edit-plan.json.

Produces BOTH raw-concat.mp4 (untouched ordered raw clips) and edited-final.mp4
(trimmed, speed-ramped, impact-enhanced, audio-bridged, loudness-normalized).
"""
import argparse
import json
import math
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from jsonschema import Draft202012Validator
from PIL import Image

SKILL = Path(__file__).resolve().parents[1]
SCHEMA = SKILL / "references/edit-plan.schema.json"
AUDIO_SR = 48000
SHAKE_PX = {"none": 0.0, "light": 5.0, "medium": 9.0, "heavy": 14.0}


def probe_duration(path: Path) -> float:
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)],
        text=True,
    ).strip()
    return float(out)


def has_audio_stream(path: Path) -> bool:
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", str(path)],
        text=True,
    ).strip()
    return bool(out)


def validate_plan(plan: dict, base_dir: Path) -> list[str]:
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    errors = [f"{e.json_path}: {e.message}" for e in Draft202012Validator(schema).iter_errors(plan)]
    if errors:
        return errors

    for idx, clip in enumerate(plan["clips"]):
        src = Path(clip["source"])
        if not src.is_absolute():
            src = (base_dir / src).resolve()
        if not src.is_file():
            errors.append(f"clips[{idx}].source: 文件不存在 {src}")
            continue
        dur = probe_duration(src)
        prev_end = -1.0
        kept_ranges = []
        for j, seg in enumerate(clip["segments"]):
            s, e = seg["start"], seg["end"]
            spd = seg.get("speed", 1.0)
            if not (0 <= s < e <= dur + 0.08):
                errors.append(f"clips[{idx}].segments[{j}]: 区间 [{s}, {e}] 超出原片时长 {dur:.2f}s")
            if s < prev_end - 1e-6:
                errors.append(f"clips[{idx}].segments[{j}]: 分段重叠或乱序")
            if seg.get("hasDialogue") and abs(spd - 1.0) > 1e-6:
                errors.append(f"clips[{idx}].segments[{j}]: 含对白分段禁止变速 (speed={spd})")
            prev_end = e
            kept_ranges.append((s, e))
        for k, imp in enumerate(clip.get("impacts", [])):
            at = imp["at"]
            if not any(s <= at <= e for s, e in kept_ranges):
                errors.append(f"clips[{idx}].impacts[{k}]: 命中时刻 {at}s 不在保留分段内")
    return errors


def decode_video_rgb(path: Path, width: int, height: int, fps: int) -> np.ndarray:
    vf = f"fps={fps},scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}"
    cmd = [
        "ffmpeg", "-v", "error", "-i", str(path),
        "-vf", vf, "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
    ]
    raw = subprocess.check_output(cmd)
    frame_bytes = width * height * 3
    n = len(raw) // frame_bytes
    return np.frombuffer(raw[: n * frame_bytes], dtype=np.uint8).reshape(n, height, width, 3).copy()


def decode_audio_segment(path: Path, start: float, end: float, speed: float, sr: int = AUDIO_SR) -> np.ndarray:
    if not has_audio_stream(path):
        n = max(1, int(round((end - start) / speed * sr)))
        return np.zeros((n, 2), dtype=np.float32)
    dur = max(0.02, end - start)
    # Chain atempo if ever outside 0.5..2.0 (schema restricts 0.65..1.6 so single atempo suffices)
    afilter = f"atempo={speed:.6f}" if abs(speed - 1.0) > 1e-4 else "anull"
    cmd = [
        "ffmpeg", "-v", "error",
        "-ss", f"{start:.4f}", "-t", f"{dur:.4f}", "-i", str(path),
        "-vn", "-af", afilter, "-ac", "2", "-ar", str(sr), "-f", "f32le", "-",
    ]
    raw = subprocess.check_output(cmd)
    if not raw:
        n = max(1, int(round(dur / speed * sr)))
        return np.zeros((n, 2), dtype=np.float32)
    return np.frombuffer(raw, dtype=np.float32).reshape(-1, 2).copy()


def apply_crop_zoom_shake(frame: np.ndarray, zoom: float, dx: float, dy: float) -> np.ndarray:
    h, w, _ = frame.shape
    if zoom <= 1.0005 and abs(dx) < 0.4 and abs(dy) < 0.4:
        return frame
    # Ensure sufficient overscan so shake never exposes black edges
    needed_zoom = max(zoom, 1.0 + (2.0 * abs(dx) + 2.0) / w, 1.0 + (2.0 * abs(dy) + 2.0) / h)
    crop_w = w / needed_zoom
    crop_h = h / needed_zoom
    cx = w / 2.0 + dx
    cy = h / 2.0 + dy
    left = max(0.0, min(w - crop_w, cx - crop_w / 2.0))
    top = max(0.0, min(h - crop_h, cy - crop_h / 2.0))
    img = Image.fromarray(frame)
    cropped = img.crop((left, top, left + crop_w, top + crop_h)).resize((w, h), Image.Resampling.BILINEAR)
    return np.asarray(cropped, dtype=np.uint8)


def apply_flash(frame: np.ndarray, alpha: float, tint: tuple[int, int, int]) -> np.ndarray:
    if alpha <= 1e-4:
        return frame
    f = frame.astype(np.float32)
    t = np.array(tint, dtype=np.float32).reshape(1, 1, 3)
    # Soft screen-like lift that brightens impact without ugly clipping
    out = f * (1.0 - alpha * 0.45) + t * alpha + (255.0 - f) * (alpha * 0.35)
    return np.clip(out, 0, 255).astype(np.uint8)


def apply_impact_frame(frame: np.ndarray, style: str, offset: int, alpha: float, tint: tuple[int, int, int]) -> np.ndarray:
    if style == "none" and alpha <= 1e-4:
        return frame
    if style == "bw_contrast":
        if offset == 0:
            # 1 frame crisp high-contrast monochrome silhouette impact frame
            luma = (0.299 * frame[:, :, 0] + 0.587 * frame[:, :, 1] + 0.114 * frame[:, :, 2]).astype(np.float32)
            p45, p78 = np.percentile(luma, [45, 78])
            bw = np.clip((luma - p45) / max(12.0, p78 - p45), 0.0, 1.0)
            bw = np.where(bw > 0.55, 255.0, bw * 60.0)
            return np.stack([bw, bw, bw], axis=2).astype(np.uint8)
        if offset == 1:
            return apply_flash(frame, max(alpha, 0.30), tint)
        return frame
    if style == "red_bw_anime":
        if offset == 0:
            luma = (0.299 * frame[:, :, 0] + 0.587 * frame[:, :, 1] + 0.114 * frame[:, :, 2]).astype(np.float32)
            p40, p80 = np.percentile(luma, [40, 80])
            norm = np.clip((luma - p40) / max(12.0, p80 - p40), 0.0, 1.0)
            out = np.zeros_like(frame, dtype=np.float32)
            # Deep black shadows, crimson mid-highs, stark white highlights
            out[:, :, 0] = np.where(norm > 0.78, 255.0, np.where(norm > 0.35, 225.0, 10.0))
            out[:, :, 1] = np.where(norm > 0.78, 255.0, 12.0)
            out[:, :, 2] = np.where(norm > 0.78, 255.0, 18.0)
            return out.astype(np.uint8)
        if offset == 1:
            return apply_flash(frame, max(alpha, 0.32), tint)
        return frame
    # Default / cinematic_flash: tasteful highlight lift + slight contrast punch
    if offset < 2 and alpha > 1e-4:
        f_alpha = alpha * (1.0 if offset == 0 else 0.42)
        return apply_flash(frame, f_alpha, tint)
    return frame


def synth_whoosh_lead(strength: float, sr: int = AUDIO_SR) -> np.ndarray:
    """Short rising air-whip transient placed right before impact (layer 1 of 3-layer impact audio)."""
    dur = 0.12
    n = int(round(dur * sr))
    t = np.linspace(0.0, dur, n, endpoint=False, dtype=np.float32)
    env = (t / dur) ** 2.2 * np.exp(-np.maximum(0.0, t - dur * 0.88) / 0.015)
    # Deterministic broadband-like frequency sweep (260Hz -> 1450Hz)
    sweep = np.sin(2.0 * np.pi * (260.0 * t + 5000.0 * t * t) + 1.8 * np.sin(2.0 * np.pi * 890.0 * t))
    wave = sweep * env * (0.16 * strength)
    return np.stack([wave, wave], axis=1).astype(np.float32)


def synth_sub_punch(strength: float, sr: int = AUDIO_SR) -> np.ndarray:
    dur = 0.16
    n = int(round(dur * sr))
    t = np.linspace(0.0, dur, n, endpoint=False, dtype=np.float32)
    # Exponential frequency sweep 96Hz -> 42Hz + short transient crack
    phase = 2.0 * np.pi * (42.0 * t + (96.0 - 42.0) * (1.0 - np.exp(-t / 0.035)) * 0.035)
    body = np.sin(phase) * np.exp(-t / 0.055)
    # Deterministic crisp attack transient (no RNG needed for reproducibility)
    crack = np.sin(2.0 * np.pi * 420.0 * t + 3.0 * np.sin(2.0 * np.pi * 1300.0 * t)) * np.exp(-t / 0.008)
    wave = (0.78 * body + 0.22 * crack) * (0.34 * strength)
    return np.stack([wave, wave], axis=1).astype(np.float32)


def crossfade_audio_list(chunks: list[np.ndarray], fades_sec: list[float], sr: int = AUDIO_SR) -> np.ndarray:
    if not chunks:
        return np.zeros((1, 2), dtype=np.float32)
    out = chunks[0].copy()
    for chunk, fade_s in zip(chunks[1:], fades_sec):
        fade_n = int(round(fade_s * sr))
        fade_n = min(fade_n, len(out) // 3, len(chunk) // 3)
        if fade_n > 8:
            ramp = np.linspace(0.0, 1.0, fade_n, dtype=np.float32)[:, None]
            blended = out[-fade_n:] * (1.0 - ramp) + chunk[:fade_n] * ramp
            out = np.concatenate([out[:-fade_n], blended, chunk[fade_n:]], axis=0)
        else:
            out = np.concatenate([out, chunk], axis=0)
    return out


def render_clip(clip: dict, base_dir: Path, width: int, height: int, fps: int) -> tuple[list[np.ndarray], np.ndarray]:
    src = Path(clip["source"])
    if not src.is_absolute():
        src = (base_dir / src).resolve()
    src_frames = decode_video_rgb(src, width, height, fps)
    src_n = len(src_frames)
    src_dur = src_n / fps
    impacts = sorted(clip.get("impacts", []), key=lambda x: x["at"])

    out_frames: list[np.ndarray] = []
    audio_chunks: list[np.ndarray] = []
    seg_fades: list[float] = []
    mapped_impacts: list[tuple[int, dict]] = []

    used_impacts = set()
    for seg_idx, seg in enumerate(clip["segments"]):
        s = max(0.0, float(seg["start"]))
        e = min(src_dur, float(seg["end"]))
        speed = float(seg.get("speed", 1.0))
        out_dur = (e - s) / speed
        n_out = max(1, int(round(out_dur * fps)))
        seg_start_out_idx = len(out_frames)

        # Find impacts in this segment
        seg_impacts = []
        for i_idx, imp in enumerate(impacts):
            if i_idx not in used_impacts and s <= imp["at"] <= e:
                used_impacts.add(i_idx)
                rel_out_frame = int(round(((imp["at"] - s) / speed) * fps))
                rel_out_frame = max(0, min(n_out - 1, rel_out_frame))
                seg_impacts.append((rel_out_frame, imp))

        hitstop_by_rel = {}
        for rel_f, imp in seg_impacts:
            hs = int(imp.get("hitStopFrames", 0))
            if hs > 0:
                hitstop_by_rel[rel_f] = hitstop_by_rel.get(rel_f, 0) + hs

        # Build video frames for segment (inserting exact hit-stop freeze frames)
        extra_so_far = 0
        for f_i in range(n_out):
            src_t = s + (f_i + 0.5) / fps * speed
            src_idx = max(0, min(src_n - 1, int(round(src_t * fps))))
            out_idx_now = len(out_frames)
            for rel_f, imp in seg_impacts:
                if rel_f == f_i:
                    mapped_impacts.append((out_idx_now, imp))
            out_frames.append(src_frames[src_idx].copy())
            hs = hitstop_by_rel.get(f_i, 0)
            for _ in range(hs):
                out_frames.append(src_frames[src_idx].copy())
                extra_so_far += 1

        # Decode audio for segment and pad cleanly to exact segment video length (including hit-stop)
        a_seg = decode_audio_segment(src, s, e, speed, AUDIO_SR)
        target_samples = int(round((len(out_frames) - seg_start_out_idx) / fps * AUDIO_SR))
        if len(a_seg) < target_samples:
            pad = np.zeros((target_samples - len(a_seg), 2), dtype=np.float32)
            a_seg = np.concatenate([a_seg, pad], axis=0)
        elif len(a_seg) > target_samples:
            a_seg = a_seg[:target_samples]
        audio_chunks.append(a_seg)
        if seg_idx > 0:
            seg_fades.append(0.015)

    clip_audio = crossfade_audio_list(audio_chunks, seg_fades, AUDIO_SR)
    # Match exact video length after micro-fades
    exact_samples = int(round(len(out_frames) / fps * AUDIO_SR))
    if len(clip_audio) < exact_samples:
        clip_audio = np.concatenate([clip_audio, np.zeros((exact_samples - len(clip_audio), 2), dtype=np.float32)], axis=0)
    else:
        clip_audio = clip_audio[:exact_samples]

    # Apply per-impact visual & sub-punch effects
    total_f = len(out_frames)
    for hit_f, imp in mapped_impacts:
        shake_amp = SHAKE_PX.get(imp.get("shake", "none"), 0.0)
        shake_frames = max(1, int(round(float(imp.get("shakeDuration", 0.20)) * fps)))
        zoom_peak = float(imp.get("punchZoom", 1.0))
        zoom_frames = max(4, int(round(0.24 * fps)))
        flash_max = float(imp.get("flashIntensity", 0.0))
        impact_style = imp.get("impactFrameStyle", "cinematic_flash" if flash_max > 0.005 else "none")
        flash_tint = tuple(imp.get("flashTint", [235, 248, 255]))
        sub_strength = float(imp.get("subPunch", 0.0))
        whoosh_strength = float(imp.get("whooshLead", 0.0))
        pre_dip = imp.get("preImpactDip") or {}

        span = max(shake_frames, zoom_frames, 3)
        for offset in range(span):
            fi = hit_f + offset
            if fi >= total_f:
                break
            dx = dy = 0.0
            if shake_amp > 0 and offset < shake_frames:
                decay = math.exp(-3.2 * offset / max(1, shake_frames))
                # Deterministic alternating high-frequency damped vector
                angle = offset * 2.35 + (hit_f % 7) * 0.7
                dx = shake_amp * decay * math.cos(angle)
                dy = shake_amp * decay * 0.72 * math.sin(angle * 1.3)
            zoom = 1.0
            if zoom_peak > 1.001 and offset < zoom_frames:
                z_decay = math.exp(-3.5 * offset / max(1, zoom_frames))
                zoom = 1.0 + (zoom_peak - 1.0) * z_decay
            out_frames[fi] = apply_crop_zoom_shake(out_frames[fi], zoom, dx, dy)
            if impact_style != "none" or flash_max > 0.005:
                out_frames[fi] = apply_impact_frame(out_frames[fi], impact_style, offset, flash_max, flash_tint)

        hit_s = int(round(hit_f / fps * AUDIO_SR))
        if pre_dip:
            dip_dur = float(pre_dip.get("duration", 0.22))
            dip_gain = float(pre_dip.get("gain", 0.25))
            dip_n = int(round(dip_dur * AUDIO_SR))
            d_start = max(0, hit_s - dip_n)
            actual_n = hit_s - d_start
            if actual_n > 16:
                # Smooth cosine ramp down into brief vacuum then hold tight right up to impact frame
                ramp_n = max(8, actual_n // 3)
                env = np.full(actual_n, dip_gain, dtype=np.float32)
                t_r = np.linspace(0.0, np.pi, ramp_n, dtype=np.float32)
                env[:ramp_n] = dip_gain + (1.0 - dip_gain) * 0.5 * (1.0 + np.cos(t_r))
                clip_audio[d_start:hit_s] *= env[:, None]

        if whoosh_strength > 0.01:
            whoosh = synth_whoosh_lead(whoosh_strength, AUDIO_SR)
            w_start = max(0, hit_s - len(whoosh))
            w_slice = whoosh[len(whoosh) - (hit_s - w_start) :]
            if len(w_slice):
                clip_audio[w_start:hit_s] += w_slice

        if sub_strength > 0.01:
            punch = synth_sub_punch(sub_strength, AUDIO_SR)
            start_s = hit_s
            end_s = min(len(clip_audio), start_s + len(punch))
            if end_s > start_s:
                clip_audio[start_s:end_s] += punch[: end_s - start_s]

    return out_frames, clip_audio


def encode_mux(frames: list[np.ndarray], audio: np.ndarray, width: int, height: int, fps: int, out_path: Path, target_lufs: float):
    # Soft-limit audio before encoding so layered sub-punches never clip
    peak = float(np.max(np.abs(audio))) if len(audio) else 0.0
    if peak > 0.92:
        audio = np.tanh(audio / max(peak, 1.0) * 1.15) * 0.92
    with tempfile.TemporaryDirectory() as tmp:
        wav_path = Path(tmp) / "audio.wav"
        vid_path = Path(tmp) / "video.mp4"
        # Write 48kHz stereo PCM via ffmpeg
        p_a = subprocess.Popen(
            ["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(AUDIO_SR), "-ac", "2", "-i", "-", str(wav_path)],
            stdin=subprocess.PIPE,
        )
        p_a.stdin.write(audio.astype(np.float32).tobytes())
        p_a.stdin.close()
        if p_a.wait() != 0:
            raise RuntimeError("Failed writing temp audio")

        p_v = subprocess.Popen(
            [
                "ffmpeg", "-v", "error", "-y",
                "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{width}x{height}", "-r", str(fps), "-i", "-",
                "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p", str(vid_path),
            ],
            stdin=subprocess.PIPE,
        )
        for fr in frames:
            p_v.stdin.write(fr.tobytes())
        p_v.stdin.close()
        if p_v.wait() != 0:
            raise RuntimeError("Failed encoding temp video")

        # Final mux + loudness normalization
        subprocess.run(
            [
                "ffmpeg", "-v", "error", "-y",
                "-i", str(vid_path), "-i", str(wav_path),
                "-c:v", "copy",
                "-af", f"loudnorm=I={target_lufs:.1f}:TP=-1.5:LRA=11",
                "-c:a", "aac", "-b:a", "192k", "-ar", str(AUDIO_SR), "-ac", "2",
                "-movflags", "+faststart", "-shortest", str(out_path),
            ],
            check=True,
        )


def build_raw_concat(plan: dict, base_dir: Path, out_path: Path):
    w, h, fps = plan["resolution"]["width"], plan["resolution"]["height"], plan["fps"]
    inputs, v_parts, a_parts = [], [], []
    for i, clip in enumerate(plan["clips"]):
        src = Path(clip["source"])
        if not src.is_absolute():
            src = (base_dir / src).resolve()
        inputs.extend(["-i", str(src)])
        v_parts.append(f"[{i}:v]fps={fps},scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1[v{i}]")
        if has_audio_stream(src):
            a_parts.append(f"[{i}:a]aformat=sample_rates={AUDIO_SR}:channel_layouts=stereo[a{i}]")
        else:
            dur = probe_duration(src)
            a_parts.append(f"anullsrc=r={AUDIO_SR}:cl=stereo,atrim=0:{dur:.4f}[a{i}]")
    concat_in = "".join(f"[v{i}][a{i}]" for i in range(len(plan["clips"])))
    fc = ";".join(v_parts + a_parts) + f";{concat_in}concat=n={len(plan['clips'])}:v=1:a=1[v][a]"
    subprocess.run(
        [
            "ffmpeg", "-v", "error", "-y", *inputs,
            "-filter_complex", fc, "-map", "[v]", "-map", "[a]",
            "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out_path),
        ],
        check=True,
    )


def assemble(plan_path: Path, out_dir: Path) -> dict:
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    base_dir = plan_path.resolve().parent
    errors = validate_plan(plan, base_dir)
    if errors:
        raise ValueError("\n".join(errors))

    out_dir.mkdir(parents=True, exist_ok=True)
    raw_out = out_dir / "raw-concat.mp4"
    edited_out = out_dir / "edited-final.mp4"
    build_raw_concat(plan, base_dir, raw_out)

    w, h, fps = plan["resolution"]["width"], plan["resolution"]["height"], plan["fps"]
    audio_cfg = plan.get("audio") or {}
    target_lufs = float(audio_cfg.get("targetLufs", -16.0))
    default_fade = float(audio_cfg.get("defaultCrossfade", 0.08))

    all_frames: list[np.ndarray] = []
    clip_audios: list[np.ndarray] = []
    seam_fades: list[float] = []
    clip_stats = []

    for idx, clip in enumerate(plan["clips"]):
        frames, aud = render_clip(clip, base_dir, w, h, fps)
        all_frames.extend(frames)
        clip_audios.append(aud)
        if idx > 0:
            seam_fades.append(float(clip.get("audioCrossfadeIn", default_fade)))
        clip_stats.append({
            "id": clip["id"],
            "frames": len(frames),
            "editedSeconds": round(len(frames) / fps, 3),
            "impacts": len(clip.get("impacts", [])),
        })

    # Zero-drift audio seam bridge: keep exact A/V sync across all clips while bleeding a short faded audio tail
    # from clip i over the first frames of clip i+1 so ambience and impact reverb never dip abruptly at hard cuts.
    total_samples = int(round(len(all_frames) / fps * AUDIO_SR))
    final_audio = np.zeros((total_samples, 2), dtype=np.float32)
    cursor_f = 0
    for idx, (clip, aud) in enumerate(zip(plan["clips"], clip_audios)):
        n_f = clip_stats[idx]["frames"]
        start_s = int(round(cursor_f / fps * AUDIO_SR))
        end_s = min(total_samples, start_s + len(aud))
        seg = aud[: end_s - start_s].copy()
        fade_in_s = float(clip.get("audioCrossfadeIn", default_fade)) if idx > 0 else 0.015
        fade_out_s = float(plan["clips"][idx + 1].get("audioCrossfadeIn", default_fade)) if idx + 1 < len(plan["clips"]) else 0.04
        fi_n = min(int(round(fade_in_s * AUDIO_SR)), len(seg) // 4)
        fo_n = min(int(round(fade_out_s * AUDIO_SR)), len(seg) // 4)
        if fi_n > 4:
            seg[:fi_n] *= np.linspace(0.0, 1.0, fi_n, dtype=np.float32)[:, None]
        if idx + 1 == len(plan["clips"]) and fo_n > 4:
            seg[-fo_n:] *= np.linspace(1.0, 0.0, fo_n, dtype=np.float32)[:, None]
        final_audio[start_s:end_s] += seg
        # L-cut reverb bleed into next clip if source has post-cut tail audio
        if idx + 1 < len(plan["clips"]) and fade_out_s > 0.01:
            src = Path(clip["source"])
            if not src.is_absolute():
                src = (base_dir / src).resolve()
            last_seg = clip["segments"][-1]
            src_dur = probe_duration(src)
            avail = max(0.0, src_dur - float(last_seg["end"]))
            bleed_s = min(fade_out_s, avail)
            if bleed_s > 0.02:
                tail = decode_audio_segment(src, float(last_seg["end"]), float(last_seg["end"]) + bleed_s, 1.0, AUDIO_SR)
                bleed_n = min(len(tail), total_samples - end_s)
                if bleed_n > 8:
                    final_audio[end_s : end_s + bleed_n] += tail[:bleed_n] * np.linspace(1.0, 0.0, bleed_n, dtype=np.float32)[:, None]
            elif fo_n > 4:
                final_audio[end_s - fo_n : end_s] *= np.linspace(1.0, 0.0, fo_n, dtype=np.float32)[:, None]
        cursor_f += n_f

    encode_mux(all_frames, final_audio, w, h, fps, edited_out, target_lufs)
    report = {
        "rawConcat": str(raw_out),
        "editedFinal": str(edited_out),
        "rawDuration": round(probe_duration(raw_out), 3),
        "editedDuration": round(probe_duration(edited_out), 3),
        "clips": clip_stats,
    }
    (out_dir / "edit-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = assemble(args.plan, args.out_dir)
    except Exception as exc:
        raise SystemExit(f"剪辑组装失败: {exc}")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
