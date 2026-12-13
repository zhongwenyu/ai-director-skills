"""Check one screenplay, a full episode plan and any completed episodes."""
import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE.parent / "screenplay/scripts"))
from script import index_script, read_json, render, require, save_outputs, validate

from handoff import asset_needs, context_packet, director_text, line_source


def split_episodes(script, plan, events):
    validate(plan, HERE / "references/episodes.schema.json")
    require(plan["scriptRevision"] == script["revision"], "分集和剧本版本不一致")
    ids = list(events)
    pos = {eid: i for i, eid in enumerate(ids)}
    result, cursor = {}, 0
    for ep in plan["episodes"]:
        key = ep["id"]
        require(key not in result, f"集号重复 {key}")
        start, end = pos.get(ep["from"], -1), pos.get(ep["to"], -1)
        require(start == cursor and end >= start, f"{key} 分集端点缺失、错序、遗漏或重叠")
        result[key] = ids[start:end+1]
        cursor = end + 1
    require(cursor == len(ids), f"全剧仍有 {len(ids)-cursor} 个事件未分集")
    return result


def check_lines(group, covered, events):
    gid = group["id"]
    lines = group.get("lines", [])
    expected = [eid for eid in covered if "speaker" in events[eid]]
    require([line["event"] for line in lines] == expected,
            f"{gid} 发声缺失、重复或错序，应为 {expected}")
    for i, line in enumerate(lines):
        eid = line["event"]
        event = events[eid]
        a, b = line["window"]
        require(0 <= a < b <= group["duration"], f"{gid} {eid} 发声窗口越界")
        # A warning for implausibly dense Chinese text, never a rewrite or a speed mandate.
        han = len(re.findall(r"[一-鿿]", event["text"]))
        if han >= 3 and han > (b-a) * 8:
            print(f"请试读 {gid} {eid}，{han} 个汉字仅安排 {b-a:g} 秒", file=sys.stderr)
        shot = next(s for s in group["shots"] if s["window"][0] <= a < s["window"][1])
        require(eid in shot["events"], f"{gid} {eid} 起句与承载镜头不符")
        source = line_source(line, event)
        allowed = ("onscreen", "offscreen") if event["kind"] == "dialogue" else (event["kind"],)
        require(source in allowed, f"{gid} {eid} 改动原始声源")
        if source == "onscreen":
            require(event["speaker"] in shot["cast"], f"{gid} {eid} 起句时说话人未出镜")
        for earlier in lines[:i]:
            start, end = earlier["window"]
            require(a >= start, f"{gid} {eid} 发声顺序与原剧本不符")
            if a < end:
                previous = events[earlier["event"]]
                live = {"onscreen", "offscreen"}
                if source in live and line_source(earlier, previous) in live:
                    require(previous["speaker"] != event["speaker"], f"{gid} {eid} 同一角色现场发声重叠")
                require(line.get("overlap"), f"{gid} {eid} 须注明叠话依据")


def check_board(board, expected, events, owners, roles, cards, group_ids):
    ep = board["episode"]
    seen, shot_ids = [], set()
    for group in board["groups"]:
        gid = group["id"]
        require(gid not in group_ids, f"组号重复 {gid}")
        group_ids.add(gid)
        cursor, previous_scene, covered = 0, None, {}
        previous_events = set()
        for shot in group["shots"]:
            sid = shot["id"]
            require(sid not in shot_ids, f"{ep} 镜号重复 {sid}")
            shot_ids.add(sid)
            a, b = shot["window"]
            require(a == cursor and a < b <= group["duration"], f"{gid} {sid} 应从 {cursor} 秒开始并在组内结束")
            cursor = b
            if "cameraRef" in shot:
                require(shot["cameraRef"] in cards, f"{sid} 须引用已有单镜卡")
            for name in shot["cast"]:
                require(name in roles and roles[name].get("kind") != "voice", f"{sid} 未知或纯声音角色出镜 {name}")
            eids = shot["events"]
            require(all(e in events for e in eids), f"{sid} 出现未知事件")
            scenes = {owners[e]["id"] for e in eids}
            require(len(scenes) == 1, f"{sid} 同一镜不能混用不同场的事件")
            scene = scenes.pop()
            if previous_scene and previous_scene != scene:
                require(shot.get("transition"), f"{sid} 组内换场缺少转场说明")
            previous_scene = scene
            replayed = (set(eids) & covered.keys()) - previous_events
            require(not replayed, f"{sid} 重复引用已结束的事件 {sorted(replayed)}")
            covered.update(dict.fromkeys(eids))
            previous_events = set(eids)
        require(cursor == group["duration"], f"{gid} 镜头未铺满生成组")
        check_lines(group, covered, events)
        seen.extend(covered)
    if seen != expected:
        offset = next((i for i, pair in enumerate(zip(seen, expected)) if pair[0] != pair[1]),
                      min(len(seen), len(expected)))
        raise ValueError(f"{ep} 事件覆盖异常，预期 {expected[offset:offset+3]}，实际 {seen[offset:offset+3]}")


def prepare(script, plan, boards):
    events, owners = index_script(script)
    ranges = split_episodes(script, plan, events)
    by_id, group_ids = {}, set()
    single = None
    for board in boards:
        validate(board, HERE / "references/storyboard.schema.json")
        key = board["episode"]
        require(key in ranges and key not in by_id, f"未规划或重复提供的分集 {key}")
        require(board["scriptRevision"] == script["revision"], f"{key} 分镜对应旧版剧本")
        if single is None and any("cameraRef" in s for g in board["groups"] for s in g["shots"]):
            with (HERE.parent / "camera-director/references/camera.jsonl").open(encoding="utf-8") as f:
                single = {c["id"] for c in map(json.loads, f) if c["move"] != "sequence"}
        check_board(board, ranges[key], events, owners, script["characters"], single, group_ids)
        by_id[key] = board
    ordered = []
    for ep in plan["episodes"]:
        key = ep["id"]
        board = by_id.get(key)
        if board and "aspectRatio" in ep:
            require(ep["aspectRatio"] == board["aspectRatio"], f"{key} 分镜画幅不符")
        ordered.append((ep, ranges[key], board))
    return ordered, events, owners


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("screenplay", type=Path)
    parser.add_argument("episodes", type=Path)
    parser.add_argument("boards", type=Path, nargs="*")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--out", type=Path, help="输出派生阅读稿和本次所给分镜的素材需求")
    mode.add_argument("--group", help="仅向标准输出写入一组的上下文输入 JSON")
    args = parser.parse_args()
    script = read_json(args.screenplay)
    ordered, events, owners = prepare(script, read_json(args.episodes), [read_json(p) for p in args.boards])
    if args.group:
        packet = context_packet(script, ordered, events, owners, args.group)
        print(json.dumps(packet, ensure_ascii=False, indent=2))
        return
    outputs = {}
    for ep, ids, board in ordered:
        if args.boards and not board:
            continue
        key = ep["id"]
        title = key + " " + ep["title"]
        outputs[key + "/script.md"] = render(title, ids, events, owners)
        status = "未提供分镜"
        if board:
            outputs[key + "/storyboard.md"] = director_text(ep, board, events, owners)
            status = f'{len(board["groups"])} 组，计划 {sum(g["duration"] for g in board["groups"])} 秒'
        print(f"{title}，{len(ids)} 个事件，{status}")
    if args.out:
        if args.boards:
            needs = asset_needs(script, ordered, events, owners)
            outputs["asset-needs.json"] = json.dumps(needs, ensure_ascii=False, indent=2) + "\n"
        files = {args.out / k: v for k, v in outputs.items()}
        for path in files:
            require(args.out.resolve() in path.resolve().parents, f"输出位置冲突 {path}")
        save_outputs(files, [args.screenplay, args.episodes, *args.boards])


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as exc:
        raise SystemExit(str(exc))
