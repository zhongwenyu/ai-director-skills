"""Validate the adaptation and render reader-facing screenplay text."""
import argparse
import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator

SCHEMA = Path(__file__).resolve().parents[1] / "references/screenplay.schema.json"
LABELS = {"action": "△ ", "sfx": "[SFX] ", "text": "[画面文字] ",
          "dialogue": "", "offscreen": "[画外]", "inner": "[OS]",
          "narration": "[VO]", "device": "[设备]", "system": "[系统]"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_json(path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, f"{path} 出现重复键 {key}")
            result[key] = value
        return result
    return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique)


def validate(obj, schema):
    for error in Draft202012Validator(read_json(schema)).iter_errors(obj):
        raise ValueError(f"{schema.name} {error.json_path} {error.message}")


def index_script(script):
    validate(script, SCHEMA)
    events, owners, seen = {}, {}, set()
    for scene in script["scenes"]:
        sid = scene["id"]
        require(sid not in seen, f"场号重复 {sid}")
        seen.add(sid)
        for event in scene["events"]:
            eid = event["id"]
            require(eid not in events, f"事件号重复 {eid}")
            for name in (event.get("speaker"), event.get("performance", {}).get("role")):
                if name:
                    require(name in script["characters"], f"{eid} 未登记角色或声源 {name}")
            events[eid] = event
            owners[eid] = scene
    return events, owners


def format_event(event):
    cue = f'（{event["direction"]}）' if "direction" in event else ""
    prefix = LABELS[event["kind"]]
    if "speaker" in event:
        return f'{event["speaker"]}{prefix}{cue}：{event["text"]}'
    return prefix + cue + event["text"]


def render(title, ids, events, owners):
    rows = [f"# {title}"]
    current = None
    for eid in ids:
        scene = owners[eid]
        if scene["id"] != current:
            current = scene["id"]
            continuation = "（续）" if eid != scene["events"][0]["id"] else ""
            rows.append(f'## {current}{continuation}　{scene["space"]}　{scene["place"]}　{scene["time"]}')
        rows.append(format_event(events[eid]))
    return "\n\n".join(rows) + "\n"


def save_outputs(files, inputs):
    """Check the entire batch before writing. Preserve edits to previous exports."""
    inputs = {p.resolve() for p in inputs}
    for path, content in files.items():
        require(path.resolve() not in inputs, f"输出不能覆盖源稿 {path}")
        if path.exists():
            require(path.read_text(encoding="utf-8") == content,
                    f"{path} 已有不同内容，请选用新的导出位置")
    for path, content in files.items():
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("x", encoding="utf-8") as handle:
                handle.write(content)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("screenplay", type=Path)
    parser.add_argument("--out", type=Path, help="写出可读的 Markdown 剧本")
    args = parser.parse_args()
    script = read_json(args.screenplay)
    events, owners = index_script(script)
    body = render(script["title"], events, events, owners)
    if args.out:
        save_outputs({args.out: body}, [args.screenplay])
    else:
        sys.stdout.write(body)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as exc:
        raise SystemExit(str(exc))
