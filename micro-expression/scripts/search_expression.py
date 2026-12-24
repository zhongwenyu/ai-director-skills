"""从微表情表按编号、分类、名称、别称和动作检索短提示词。"""
import argparse
import json
import re
from pathlib import Path

CATALOG = Path(__file__).resolve().parents[1] / "references/expressions.md"


def load_cards():
    category = None
    cards = []
    for line in CATALOG.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            category = line[3:].strip()
        elif re.match(r"^\|\s*\d+", line):
            number, name, keywords, prompt = (s.strip() for s in line.strip("|").split("|"))
            cards.append(dict(id=number, category=category, name=name,
                              keywords=keywords.split(), prompt=prompt))
    return cards


def match(card, term):
    if term.isdecimal():
        return int(term.zfill(2) == card["id"])
    if term == card["name"]:
        return 5
    # “露齿”不应命中“不露齿”。
    pattern = re.compile(r"(?<!不)" + re.escape(term))
    if pattern.search(card["name"]):
        return 4
    if term in card["keywords"]:
        return 3
    if term in card["category"]:
        return 2
    return int(any(pattern.search(field) for field in [*card["keywords"], card["prompt"]]))


def search(cards, terms):
    ranked = []
    for card in cards:
        scores = [match(card, term) for term in terms]
        if all(scores):
            ranked.append((sum(scores), card))
    ranked.sort(key=lambda item: item[0], reverse=True)
    return [card for _, card in ranked]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("terms", nargs="+", help="同时匹配的词，用空格分隔")
    args = parser.parse_args()
    terms = " ".join(args.terms).split()
    if not terms:
        parser.error("请输入编号、分类、名称或动作")
    print(json.dumps(search(load_cards(), terms), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
