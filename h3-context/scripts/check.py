"""Validate one H3 context plan. Requires jsonschema with Draft 2020-12 support."""
import argparse
import json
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
    expected = group["lines"]
    if len(lines) != len(expected):
        errors.append("原句缺失、重复或新增")
    for before, after in zip(expected, lines):
        for key in ("text", "speaker", "language", "source", "window"):
            if before[key] != after[key]:
                errors.append(f'{before["event"]} 的 {key} 与原稿不符')
    return errors


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--input", type=Path, help="board.py --group 导出的本组输入")
    args = parser.parse_args()
    try:
        plan = json.loads(args.plan.read_text(encoding="utf-8"))
        errors = check(plan)
        if args.input and not errors:
            errors += compare_board(plan, json.loads(args.input.read_text(encoding="utf-8")))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise SystemExit(f"请核对方案和输入文件 {exc}")
    if errors:
        raise SystemExit("\n".join(errors))
    print("结构、来源键与时间范围检查通过" + ("，已核对分镜时窗和原句" if args.input else ""))
