"""Search the bundled camera cards with Python's standard library."""
import argparse
import json
from collections import Counter
from pathlib import Path

LIBRARY = Path(__file__).resolve().parents[1] / "references/camera.jsonl"
ALIASES = {
    "static": "固定 定机 定镜 固定机位 locked_off static_hold",
    "slow_push": "缓推 慢推 缓慢推进 slow_push_in",
    "fast_push": "快推 急推 快速推进",
    "pull_back": "后拉 拉远 拉镜 dolly_out",
    "pan": "横摇 水平摇摄 pan_horizontal",
    "tilt": "纵摇 垂直摇摄 tilt_vertical",
    "follow": "跟拍 跟随 跟镜 tracking_follow",
    "truck": "横移 侧移 平移 lateral_track",
    "handheld": "手持 微晃 handheld_breath",
    "rack_focus": "移焦 拉焦 转焦 换焦",
    "arc": "弧移 环绕 绕拍 orbit_arc arc_orbit",
    "whip_pan": "甩镜 甩摇",
    "sequence": "剪辑 组接 多镜",
}
MOVES = {a: key for key, words in ALIASES.items() for a in [key, *words.split()]}


def load_cards():
    with LIBRARY.open(encoding="utf-8") as stream:
        return [json.loads(line) for line in stream if line.strip()]


def rank(card, terms):
    """Match purpose first. Never match warnings, source IDs or sample English."""
    score = 0
    for term in terms:
        if term in card["intent"]:
            score += 8
        elif term in card["name"] or any(term in tag for tag in card["intent"]):
            score += 5
        elif term in card["trigger"]:
            score += 3
        elif term in card["path"]:
            score += 1
        else:
            return 0
    return score + 1


def search(cards, terms=(), *, move=None, sequence=False, scale=None, angle=None,
           view=None, exclude=(), limit=3):
    terms = list(dict.fromkeys(t.lower() for t in terms))
    moves = {MOVES[t] for t in terms if t in MOVES}
    if move:
        moves.add(MOVES[move.lower()])
    if len(moves) > 1:
        return []
    terms = [t for t in terms if t not in MOVES]
    filters = {"scale": scale, "angle": angle, "view": view}
    candidates = []
    for card in cards:
        if card["id"] in exclude or (card["move"] == "sequence") != sequence:
            continue
        if moves and card["move"] not in moves:
            continue
        if any(value and value != card[k] for k, value in filters.items()):
            continue
        score = rank(card, terms)
        if score:
            candidates.append((score, card))

    # Prefer distinct motion and framing among equally relevant results.
    seen_moves, seen_views, seen_scales = Counter(), Counter(), Counter()
    results = []
    while candidates and len(results) < limit:
        def priority(pair):
            score, card = pair
            return (score, -seen_moves[card["move"]], -seen_views[card["view"]],
                    -seen_scales[card["scale"]])
        best = max(candidates, key=priority)
        candidates.remove(best)
        card = best[1]
        seen_moves[card["move"]] += 1
        seen_views[card["view"]] += 1
        seen_scales[card["scale"]] += 1
        results.append(card)
    return results


def main():
    cards = load_cards()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("terms", nargs="*", help="用空格分隔需要同时命中的中文意图词")
    parser.add_argument("--move", type=str.lower, choices=sorted(MOVES))
    parser.add_argument("--sequence", action="store_true", help="只查多镜组接")
    for field in ("scale", "angle", "view"):
        parser.add_argument("--" + field, choices=sorted({c[field] for c in cards}))
    parser.add_argument("--exclude", default="", help="已用卡号，逗号分隔")
    parser.add_argument("--limit", type=int, default=3)
    parser.add_argument("--full", action="store_true", help="返回英文、意图和来源")
    parser.add_argument("--id", help="直接按卡号查看完整原型，忽略检索条件")
    args = parser.parse_args()
    if args.limit < 1:
        parser.error("--limit must be positive")
    if args.id:
        rows = [c for c in cards if c["id"] == args.id]
    else:
        terms = " ".join(args.terms).split()
        seq = args.sequence or any(MOVES.get(t.lower()) == "sequence" for t in terms + [args.move or ""])
        rows = search(cards, terms, move=args.move, sequence=seq, scale=args.scale,
                      angle=args.angle, view=args.view, exclude=args.exclude.split(","), limit=args.limit)
    if not (args.full or args.id):
        rows = [{k: v for k, v in c.items() if k not in ("refs", "en", "intent")} for c in rows]
    print(json.dumps(rows, ensure_ascii=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
