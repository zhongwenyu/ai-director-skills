"""Read-only derivations from an already checked screenplay and storyboard."""
from script import format_event


def line_source(timing, event):
    return timing.get("source", "onscreen" if event["kind"] == "dialogue" else event["kind"])


def spoken(group, events):
    for timing in group.get("lines", []):
        event = events[timing["event"]]
        yield {**timing, "source": line_source(timing, event), "speaker": event["speaker"],
               "language": event["language"], "text": event["text"]}


def scene_for(shot, owners):
    return owners[shot["events"][0]]


def director_text(ep, board, events, owners):
    rows = [f'# {ep["id"]}　{ep["title"]}　{board["aspectRatio"]}',
            ep["summary"], "入集　" + ep["entry"]]
    if "style" in board:
        rows.append("风格　" + board["style"])
    labels = {"onscreen": "画内", "offscreen": "画外", "inner": "内心",
              "device": "设备", "system": "系统", "narration": "旁白"}
    elapsed = 0
    for group in board["groups"]:
        rows.append(f'## {group["id"]}　集内第 {elapsed} 秒起，组长 {group["duration"]} 秒')
        elapsed += group["duration"]
        rows.extend("连续性　" + note for note in group.get("invariants", []))
        lines = list(spoken(group, events))
        played = set()
        for shot in group["shots"]:
            a, b = shot["window"]
            scene = scene_for(shot, owners)
            rows.append(f'### {shot["id"]}　{a}–{b} 秒　{scene["id"]} {scene["place"]} {scene["time"]}')
            rows.append(f'{shot["purpose"]}　〔{", ".join(shot["events"])}〕')
            if "transition" in shot:
                rows.append("转场　" + shot["transition"])
            rows.append(shot["frame"] + "　" + shot["camera"])
            visible = [scene["place"]] if shot["showPlace"] else []
            for field in ("cast", "props"):
                visible.extend(f"{name}（{state}）" for name, state in shot[field].items())
            if visible:
                rows.append("画面需求　" + "、".join(visible))
            rows.append(" → ".join(shot[k] for k in ("entry", "action", "exit")))
            for key, label in (("light", "光线"), ("sound", "声场")):
                if key in shot:
                    rows.append(label + "　" + shot[key])
            for eid in shot["events"]:
                if events[eid]["kind"] in ("text", "sfx") and eid not in played:
                    played.add(eid)
                    rows.append(format_event(events[eid]))
            for line in lines:
                start, end = line["window"]
                if a <= start < b:
                    event = events[line["event"]]
                    label = labels[line["source"]] if event["kind"] == "dialogue" else ""
                    rows.append(f'{start}–{end} 秒　{label}　{format_event(event)}')
                    if "overlap" in line:
                        rows.append("叠话　" + line["overlap"])
                elif start < a < end:
                    rows.append(f'承接{line["speaker"]}的 {line["event"]} 至 {end} 秒')
    rows.extend(["出集　" + ep["exit"], f"计划合计 {elapsed} 秒"])
    return "\n\n".join(rows) + "\n"


def asset_needs(script, ordered, events, owners):
    images, voices, other = {}, {}, []
    roles = script["characters"]
    scope = [ep["id"] for ep, _, board in ordered if board]

    def image(kind, name, state, use):
        item = images.setdefault((kind, name, state),
                                 {"type": kind, "name": name, "state": state, "uses": []})
        if kind == "character":
            item["identity"] = roles[name]["identity"]
            item["kind"] = roles[name].get("kind", "person")
        item["uses"].append(use)

    for ep, _, board in ordered:
        if not board:
            continue
        for group in board["groups"]:
            ref = {"episode": ep["id"], "group": group["id"]}
            for shot in group["shots"]:
                scene = scene_for(shot, owners)
                use = {**ref, "scene": scene["id"], "shot": shot["id"]}
                if shot["showPlace"]:
                    image("scene", scene["place"], scene["space"] + " " + scene["time"], use)
                for name, state in shot["cast"].items():
                    image("character", name, state, use)
                for name, state in shot["props"].items():
                    image("prop", name, state, use)
                for eid in shot["events"]:
                    event = events[eid]
                    if event["kind"] in ("text", "sfx"):
                        other.append({**use, "event": eid, "kind": event["kind"], "text": event["text"]})
            for line in spoken(group, events):
                name = line["speaker"]
                role = roles[name]
                voice = voices.setdefault(name, {"speaker": name, "kind": role.get("kind", "person"),
                                                   "voice": role.get("voice"), "speech": role.get("speech"),
                                                   "uses": []})
                voice["uses"].append({**ref, **line})
    return {"stage": "requirements", "title": script["title"], "scriptRevision": script["revision"],
            "episodes": scope, "missingBoards": [ep["id"] for ep, _, b in ordered if not b],
            "images": list(images.values()), "voices": list(voices.values()), "textAndSfx": other}


def scene_slice(scene, ids):
    # A shared scene may extend far beyond this episode or group.
    result = {k: v for k, v in scene.items() if k not in ("events", "entry", "exit")}
    if scene["events"][0]["id"] in ids:
        result["entry"] = scene["entry"]
    if scene["events"][-1]["id"] in ids:
        result["exit"] = scene["exit"]
    return result


def context_packet(script, ordered, events, owners, gid):
    for ep, _, board in ordered:
        if not board:
            continue
        groups = board["groups"]
        for index, group in enumerate(groups):
            if group["id"] != gid:
                continue
            ids = list(dict.fromkeys(e for shot in group["shots"] for e in shot["events"]))
            scenes = {owners[e]["id"]: owners[e] for e in ids}
            names = {name for shot in group["shots"] for name in shot["cast"]}
            for eid in ids:
                event = events[eid]
                names.update((event.get("speaker"), event.get("to"), event.get("performance", {}).get("role")))
            return {
                "stage": "context-input",
                "screenplay": {k: v for k, v in script.items() if k not in ("characters", "scenes")},
                "episode": ep, "aspectRatio": board["aspectRatio"], "style": board.get("style"),
                "previous": groups[index-1]["shots"][-1]["exit"] if index else ep["entry"],
                "next": groups[index+1]["shots"][0]["entry"] if index+1 < len(groups) else ep["exit"],
                "characters": {k: v for k, v in script["characters"].items() if k in names},
                "scenes": [scene_slice(s, ids) for s in scenes.values()],
                "events": [dict(events[e], scene=owners[e]["id"]) for e in ids],
                "group": {**group, "lines": list(spoken(group, events))}
            }
    raise ValueError(f"未提供组 {gid} 的分镜")
