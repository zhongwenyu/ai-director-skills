"""Validate one H3 context plan. Requires jsonschema with Draft 2020-12 support."""
import argparse
import json
import re
import sys
from pathlib import Path

from jsonschema import Draft202012Validator

SKILL = Path(__file__).resolve().parents[1]
SCHEMA = SKILL / "references/context.schema.json"
CAMERA_LIBRARY = SKILL.parent / "camera-director/references/camera.jsonl"


def check(plan):
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)
    errors = [f"{e.json_path}: {e.message}" for e in validator.iter_errors(plan)]
    if errors:
        return errors

    def check_refs(item, path):
        for key in ("basis", "references"):
            for ref in item.get(key, []):
                if ref not in plan["sources"]:
                    errors.append(f"{path}.{key}: 未登记来源 {ref}")

    def timeline(items, start, end, path):
        cursor = start
        for i, item in enumerate(items):
            a, b = item["window"]
            if a != cursor or not a < b <= end:
                errors.append(f"{path}[{i}]: 应从 {cursor} 开始且在 {end} 以内结束")
            cursor = b
        if cursor != end:
            errors.append(f"{path}: 未在 {end} 结束")

    check_refs(plan["locks"], "locks")
    check_refs(plan["context"], "context")
    for name, role in plan["context"].get("cast", {}).items():
        check_refs(role, f"context.cast.{name}")
    duration = plan["locks"]["duration"]
    timeline(plan["shots"], 0, duration, "shots")
    camera_ids = set()
    if any("cameraRef" in shot for shot in plan["shots"]):
        try:
            with CAMERA_LIBRARY.open(encoding="utf-8") as stream:
                camera_ids = {c["id"] for c in map(json.loads, stream) if c["move"] != "sequence"}
        except (OSError, ValueError, KeyError, TypeError) as exc:
            return [f"cameraRef 校验需要可读的运镜库 {CAMERA_LIBRARY} ({exc})"]
    seen = set()
    for i, shot in enumerate(plan["shots"]):
        if "cameraRef" in shot and shot["cameraRef"] not in camera_ids:
            errors.append(f"shots[{i}].cameraRef: 需使用素材库中存在的单镜编号")
        if shot["id"] in seen:
            errors.append(f"shots[{i}]: 镜号重复")
        seen.add(shot["id"])
        path = f"shots[{i}].beats"
        timeline(shot["beats"], *shot["window"], path)
        for j, beat in enumerate(shot["beats"]):
            check_refs(beat, f"{path}[{j}]")
            for module in ("choreography", "vfx"):
                for k, event in enumerate(beat.get(module, [])):
                    key = event["evidence"]
                    source = plan["sources"].get(key, {})
                    if key not in beat["basis"] or source.get("kind") not in {
                        "script", "shot", "user", "reference", "neighbor"
                    }:
                        errors.append(f"{path}[{j}].{module}[{k}]: 缺少本拍直接事件依据 {key}")
            start, end = beat["window"]
            for k, line in enumerate(beat.get("lines", [])):
                a, b = line["window"]
                if not (start <= a < end and a < b <= duration):
                    errors.append(f"{path}[{j}].lines[{k}]: 需在本拍起句并在组内结束")
    return errors


def compare_board(plan, packet):
    """Compare a structurally valid plan with board.py --group output."""
    if packet.get("stage") != "context-input":
        return ["需使用 board.py --group 导出的原始输入"]
    errors = []
    group = packet["group"]
    if plan["group"] != group["id"]:
        errors.append("生成组编号不一致")
    if (plan["locks"]["duration"], plan["locks"]["aspectRatio"]) != (group["duration"], packet["aspectRatio"]):
        errors.append("生成组时长或画幅改变")
    def signature(shots):
        return [(s["id"], s["window"], s.get("cameraRef")) for s in shots]
    if signature(plan["shots"]) != signature(group["shots"]):
        errors.append("镜号、顺序、切点或运镜引用改变")
    lines = [line for shot in plan["shots"] for beat in shot["beats"] for line in beat.get("lines", [])]
    errors.extend(compare_fields(plan, group))
    expected = group["lines"]
    if len(lines) != len(expected):
        errors.append("原句缺失、重复或新增")
    for before, after in zip(expected, lines):
        for key in ("text", "speaker", "language", "source", "window"):
            if before[key] != after[key]:
                errors.append(f'{before["event"]} 的 {key} 与原稿不符')
    return errors


FIELDS = {"scene": "场景", "transition": "转场", "frame": "构图", "camera": "运镜",
          "visible": "画面需求", "entry": "入镜", "action": "动作", "exit": "出镜",
          "light": "光线", "sound": "声场"}


def render_pe(plan, production=None, *, mark_actions=True):
    """Only the executable layer is handed to the second session."""
    def seconds(item):
        return "–".join(map(str, item["window"])) + " 秒"

    def details(item):
        return "，".join(f"{k}={v}" for k, v in item.items())

    def origin(item):
        if not mark_actions:
            return ""
        return {"keep": "〔原定〕", "enhance": "〔演法〕"}[item["action"]]

    locks = plan["locks"]
    rows = [f'{plan["group"]}　{locks["duration"]} 秒　{locks["aspectRatio"]}', '风格　' + locks["style"]]
    if mark_actions:
        rows.append("编译说明　入镜、动作、出镜交代本镜叙事锚点与交接边界，逐拍〔原定〕与〔演法〕是实际表演与动作执行顺序，切勿把头段与逐拍重复编译。"
                    "〔原定〕沿用原要求。〔演法〕保留具体互动、语气转折和节奏，幅度、头肩联动与衔接可自然调整。"
                    "拍内动作按因果先后连贯推进，局部状态不默认持续整拍。交接姿态只约束落点，明定的持续状态照原时段执行。"
                    "台词标记只指演法，保留原句、说话人、时窗和声源。标记不入画、不发声。")
    for key, label in (("invariants", "连续性"), ("prohibitions", "限制")):
        rows.extend(label + "　" + v for v in locks.get(key, []))
    for key, label in (("blackIntervals", "后期黑屏"), ("muteIntervals", "后期静音")):
        for interval in (production or {}).get(key, []):
            end = locks["duration"] if interval["end"] == "end" else interval["end"]
            rows.append(f'{label}　{interval["start"]}–{end} 秒')
    for shot in plan["shots"]:
        rows.append(f'\n{shot["id"]}　{seconds(shot)}')
        rows.extend(label + "　" + shot[k] for k, label in FIELDS.items() if k in shot)
        for beat in shot["beats"]:
            rows.append(f'{seconds(beat)}　{beat["trigger"]} → {beat["focus"]}')
            for cue in beat.get("signals", []):
                rows.append(f'  {origin(cue)}{cue["subject"]}（{cue["dimension"]}）{cue["cue"]}')
            for kind, label in (("choreography", "动作编排"), ("vfx", "特效")):
                for event in beat.get(kind, []):
                    fields = {k: " → ".join(v) if isinstance(v, list) else v for k, v in event.items()
                              if k not in ("action", "why", "evidence")}
                    rows.append("  " + origin(event) + label + "　" + details(fields))
            for line in beat.get("lines", []):
                who = line["speaker"] + (" → " + line["to"] if "to" in line else "")
                rows.append(f'  {seconds(line)}　{line["source"]}/{line["route"]} [{line["language"]}] '
                            f'{who}：“{line["text"]}”　{origin(line)}{details(line["delivery"])}')
    return "\n".join(rows)


def compare_fields(plan, group):
    errors = []
    for note in group.get("invariants", []):
        if note not in plan["locks"].get("invariants", []):
            errors.append("连续性约束缺失 " + note)
    for src, shot in zip(group["shots"], plan["shots"]):
        for key, label in FIELDS.items():
            if key in src and src[key] not in shot.get(key, ""):
                errors.append(shot["id"] + " 未保留" + label)
        for key in ("cast", "props"):
            for name, state in src.get(key, {}).items():
                if f"{name}（{state}）" not in shot["visible"]:
                    errors.append(shot["id"] + " 缺少画面需求 " + name)
    return errors


TIME = r"(\d+(?:\.\d+)?)\s*[-–—~至]\s*(\d+(?:\.\d+)?)\s*秒"
SOURCES = {"画内": "onscreen", "画外": "offscreen", "内心": "inner", "旁白": "narration",
           "设备": "device", "系统": "system", "OS": "inner", "VO": "narration"}


def compare_studio(plan, data):
    """Check the workstation director_text format against the immutable input."""
    errors = []
    if (plan["group"], plan["locks"]["duration"], plan["locks"]["aspectRatio"]) != (
            data["group"], data["duration"], data["aspectRatio"]):
        errors.append("组号、时长或画幅改变")
    shots, expected, notes = [], [], []
    for row in map(str.strip, data["board"].splitlines()):
        if not row:
            continue
        if row.startswith("连续性　"):
            notes.append(row.split("　", 1)[1])
            continue
        cut = re.fullmatch(r"###\s+(\S+)\s+" + TIME + r"(?:\s+(.+))?", row)
        if cut:
            sid, a, b, scene = cut.groups()
            shots.append(dict(id=sid, window=[float(a), float(b)], scene=scene or ""))
            continue
        timed = re.fullmatch(TIME + r"\s+(?:(画内|画外|内心|旁白|设备|系统)\s+)?"
                             r"([^：:（\[]+?)(?:\[(\w+)\])?(?:（[^）]*）)?[：:](.+)", row)
        if timed:
            a, b, label, speaker, tag, text = timed.groups()
            expected.append(([float(a), float(b)], SOURCES[tag or label or "画内"], speaker.strip(), text))
            continue
        if re.match(TIME, row) and "：" in row:
            errors.append("无法核对带时窗的对白 " + row)
        if not shots:
            continue
        sh = shots[-1]
        label, sep, value = row.partition("　")
        if label in ("画面需求", "光线", "声场", "转场"):
            sh[{"画面需求": "visible", "光线": "light", "声场": "sound", "转场": "transition"}[label]] = value
        elif row.count(" → ") == 2:
            sh["entry"], sh["action"], sh["exit"] = row.split(" → ")
        elif row.startswith(("[SFX]", "[画面文字]", "叠话　")):
            event = value if label == "叠话" else row.split("]", 1)[1].strip()
            sh.setdefault("events", []).append(event)
        elif sep and not value.startswith("〔") and "frame" not in sh and not re.match(TIME, row):
            sh["frame"], sh["camera"] = label, value
    if shots and [(s["id"], s["window"]) for s in shots] != [(s["id"], s["window"]) for s in plan["shots"]]:
        errors.append("子镜或切点不符")
    errors.extend(compare_fields(plan, dict(shots=shots, invariants=notes)))
    for src, shot in zip(shots, plan["shots"]):
        body = render_pe(dict(plan, shots=[shot]), mark_actions=False).split("\n\n", 1)[1]
        for event in src.get("events", []):
            if event not in body:
                errors.append(shot["id"] + " 缺少音效、画面文字或叠话")
    lines = [l for s in plan["shots"] for b in s["beats"] for l in b.get("lines", [])]
    if any(l["route"] == "unresolved" or (l["source"] == "onscreen" and l["route"] != "sync") for l in lines):
        errors.append("工作台对白音轨未确定或画内对白未同步")
    if expected:
        if expected != [(l["window"], l["source"], l["speaker"], l["text"]) for l in lines]:
            errors.append("台词数量、时窗、声源、说话人或原文不符")
    else:
        quoted = re.findall(r'[“「"]([^”」"\n]+)[”」"]', data.get("dialogue") or "")
        if quoted and quoted != [l["text"] for l in lines]:
            errors.append("对白原句缺失或顺序改变")
        if not quoted:
            for row in (data.get("dialogue") or "").splitlines():
                match = re.fullmatch(r"([^：:]+)[：:]\s*(.+)", row.strip())
                if match and not any(l["text"] == match[2] for l in lines):
                    errors.append("未保留对白 " + row)
    production = data.get("plan") or {}
    for track in production.get("voiceTracks", []):
        if not any(l["text"] == track["text"] for l in lines):
            errors.append("独立音轨原句缺失")
    body = render_pe(plan, mark_actions=False)
    for item in production.get("sourceCoverage", []):
        if item.get("mode") == "prompt" and item["sourceText"] not in body:
            errors.append("未覆盖制作计划中的原文约束 " + item["sourceText"])
    return errors


# A prompt for the director's judgement, never a reason to reject or rewrite a beat.
PERFORMANCE = {
    "gaze", "face", "breath", "head", "posture", "gesture", "locomotion",
    "contact", "blocking", "reaction", "ensemble", "vocal",
}
MOTION_LIMIT = re.compile(
    r"(?:一动|纹丝|保持|身体|躯干|四肢|五官|下巴|下颌|姿势|姿态|[身脸肩腰头颈手足脚腿臂肘])不动|"
    r"静止|僵住|锁死|定格[至到]|稳扎不退|不挪步|只许|只能|仅限|"
    r"(?:只|仅)(?=动|转|靠|让|用|允许|能|活动)|(?:禁止|不许|不准|(?<!舍)不得)(?=动|转|移|眨|抬|低|松|笑)|"
    r"(?:一直|始终|全程|从头到尾)(?=定住|固定|维持|保持|紧闭|悬停|不动)|"
    r"(?:保持|维持|悬停|定住)[^。；，]{0,12}(?:不变|[到至]切|直到说完|至句尾)|"
    r"\b(?:motionless|immobile|unmoving|unblinking|only moves?|perfectly still|held frozen)\b", re.I
)


def performance_review(plan):
    """Locate optional choices worth reading against the board. Ignore quoted dialogue."""
    for shot in plan["shots"]:
        for beat in shot["beats"]:
            for kind in ("signals", "choreography", "lines"):
                for index, item in enumerate(beat.get(kind, [])):
                    if item["action"] != "enhance":
                        continue
                    if kind == "signals":
                        if item["dimension"] not in PERFORMANCE:
                            continue
                        values = [item["cue"]]
                    elif kind == "lines":
                        values = item["delivery"].values()
                    else:
                        values = [v for k, v in item.items() if k not in ("subject", "evidence", "why", "action")]
                    for value in values:
                        text = " ".join(value) if isinstance(value, list) else value
                        match = MOTION_LIMIT.search(text)
                        if match:
                            start = item.get("window", beat["window"])[0]
                            yield f'{shot["id"]} {start}s {kind}[{index}]「{match[0]}」'
                            break


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--input", type=Path, help="board.py --group 导出的本组输入")
    parser.add_argument("--studio", type=Path, help="工作台单组输入")
    parser.add_argument("--pe", action="store_true", help="仅打印独立增强分镜")
    args = parser.parse_args()
    try:
        plan = json.loads(args.plan.read_text(encoding="utf-8"))
        errors = check(plan)
        if args.input and not errors:
            errors += compare_board(plan, json.loads(args.input.read_text(encoding="utf-8")))
        studio = {}
        if args.studio and not errors:
            studio = json.loads(args.studio.read_text(encoding="utf-8"))
            errors += compare_studio(plan, studio)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise SystemExit(f"请核对方案和输入文件 {exc}")
    if errors:
        raise SystemExit("\n".join(errors))
    if args.pe:
        notes = list(performance_review(plan))
        if notes:
            print("演法复核（仅供判断）　" + "、".join(notes) +
                  "。请对照原分镜，检查限制对象和时段。保留有依据的静止与禁令，放开无必要的限制。", file=sys.stderr)
    print(render_pe(plan, studio.get("plan")) if args.pe else "结构、来源键与时间范围检查通过" + ("，已核对分镜时窗和原句" if args.input else ""))
