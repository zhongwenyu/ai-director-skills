"""只读统计发声文字。字数不能替代带动作、停顿和重叠声音的实际试演。"""
import argparse
import json
import math
from pathlib import Path

from script import index_script, read_json, require


def measure(script, before=(), seconds=None):
    events, _ = index_script(script)
    if seconds is not None:
        require(math.isfinite(seconds) and seconds > 0, "目标秒数须为有限正数")
    marks = set(before)
    for eid in marks:
        require(eid in events, f"找不到事件 {eid}")
    total = 0
    prior = {}
    for eid, event in events.items():
        if eid in marks:
            prior[eid] = total
        if "speaker" in event:
            total += sum(char.isalnum() for char in event["text"])
    result = {"spokenCharacters": total, "beforeEvent": prior}
    if seconds is not None:
        rate = total / seconds
        require(math.isfinite(rate), "目标秒数过小")
        result.update(targetSeconds=seconds, charactersPerTargetSecond=round(rate, 2))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("screenplay", type=Path)
    parser.add_argument("--before", action="append", default=[], help="统计指定事件开始前的累计字数，可重复")
    parser.add_argument("--seconds", type=float, help="整稿试排秒数，只算平均每秒需容纳多少字")
    args = parser.parse_args()
    try:
        result = measure(read_json(args.screenplay), args.before, args.seconds)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
