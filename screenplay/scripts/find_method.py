"""按中文创作问题查询方法库。只读本地 Markdown，不接收作品文件。"""
import argparse
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "references"


# 同一创作问题的常见说法。只匹配这些短语，不把通用问句当作检索信号。
ALIASES = {
    "核心体验": ("没吸引力", "不吸引人", "抓不住人", "留不住人", "只讲背景", "卖点太晚", "看点太晚"),
    "互动后果": ("没有互动", "互动太少", "互动生硬", "人物没有来回", "配角工具人", "互动没有后果", "前后没呼应"),
    "对话推进": ("增加对白", "增加对话", "对话太少", "缺少对话", "对白推进", "只会自言自语"),
    "声画叙事": ("看不懂剧情", "看不懂情节", "听不懂背景", "增加画外音", "旁白太少", "声画配合"),
    "剧情再造": ("改动太小", "改编太保守", "增删剧情", "改编权限", "加戏", "新增剧情", "照搬小说", "缺少戏剧张力", "只有转述"),
    "因果推进": ("规则难懂", "交代规则", "看不懂规则", "解释设定"),
    "戏剧转折": ("换话题", "转移话题", "谁在改变局面", "没变化", "没有转折", "流水账"),
    "情绪释放": ("没有宣泄", "没有释放", "情绪出口", "情绪落点", "情绪没有落点"),
    "动静交替": ("看不清路线", "走位混乱", "路线不清", "两人走位"),
    "信息差": ("观众先知道", "观众先看见", "角色不知道", "人物不知道"),
    "视线关系": ("错开目光", "眼神交流", "对视", "目光错开"),
    "沉默": ("不接话", "没人说话", "没有回答"),
    "入场时机": ("进正戏太慢", "进入正题太慢", "入戏太慢", "开头太长", "铺垫太长"),
    "对话取舍": ("对白太长", "对白太多", "对话太长", "对话拖沓", "对话空转", "来回空转", "台词太密"),
    "情节压缩": ("剧情拖沓", "剧情拖拉", "进展太慢", "情节太长", "节奏太慢"),
    "人物欲望": ("人物扁平", "角色扁平", "很扁平", "缺乏主动性", "缺少目标"),
    "人物反差": ("千人一面", "没有个性", "没特点", "没有辨识度"),
    "余韵": ("仓促", "太赶", "节奏太快", "戛然而止", "太快结束"),
    "空间建立": ("方向感", "位置不清", "空间感", "看不懂位置"),
    "环境叙事": ("孤独感", "氛围感", "场景空洞", "环境讲故事"),
    "合理省略": ("哪些能删", "废戏", "过程太长", "无效情节", "只剩结果", "看不出谁", "不知道谁做的", "责任归属"),
    "话语权": ("掌控对话", "对话有火花", "谁主导", "说了算"),
    "心声与旁白": ("心里话", "内心戏像解说", "独白像小说", "心声像旁白", "独白像旁白", "念履历", "旁白生硬", "旁白像说明书"),
    "人物口吻": ("人物混声", "角色混声", "口吻雷同", "说话都一样", "说话像同一个人", "听不出谁在说"),
    "口语化": ("对白不自然", "台词不自然", "熟人互报背景", "接不上话", "对白真人化", "小说腔", "不像真人", "像念稿", "台词像小说", "对白像小说", "说话太书面", "背书", "背台词", "不像人话", "书面语", "人味", "真人感"),
    "多线交织": ("换线", "转线", "另一条线", "两条线", "多条线", "平行叙事"),
    "潜台词": ("不想直说", "话里有话", "言外之意", "不说破", "弦外之音"),
    "叙述外化": ("心里话", "心理活动", "心理描写", "内心独白", "心声", "旁白太多", "看不出想法", "心理没表现", "人物有没有察觉"),
    "场景进入": ("开局", "开场", "开头", "出场方式", "先拍什么"),
    "行为动机": ("没理由", "动机不足", "莫名其妙", "突然这样"),
    "性格一致性": ("人设崩", "性格变了", "前后不一"),
    "冲突升级": ("原地打转", "吵来吵去", "没有升级"),
    "情绪铺垫": ("没有铺垫", "太快就哭", "感情太突然"),
    "跨集呼应": ("上集", "上下集", "下一集", "接不上"),
    "时间压缩": ("时间跳跃", "几年过去", "时间跨度"),
    "延迟揭示": ("太早揭晓", "提前泄底", "太快揭晓"),
    "情绪递进": ("表演僵硬", "人物僵硬", "动作僵硬", "反应太弱", "情绪平", "没有反应"),
    "情绪反差": ("情绪落差", "悲喜交替"),
    "主题呼应": ("首尾呼应", "结尾点题"),
    "声音预告": ("声音先行", "先闻其声", "声音提前", "先听后看"),
}


def rows(path):
    group = ""
    for line in path.read_text(encoding="utf-8").splitlines():
        if line == "## 依据索引":
            break
        if line.startswith("## "):
            group = line[3:]
        elif line.startswith("| ") and not line.startswith(("| 能力 |", "| 入场方式 |")):
            yield group, [cell.strip() for cell in line.strip("|").split("|")]


def search(query, limit=3):
    """优先精确名称，其次匹配问题和能力名，排除反例和正文。"""
    cards = list(rows(ROOT / "methods.md"))
    domain = [(g, row) for g, row in cards if g == query]
    if domain:
        yield from domain
        return
    terms = re.findall(r"[一-鿿]+", query)
    ignored = {
        "怎么", "如何", "为什", "么办", "什么", "没有", "一个",
        "一下", "人物", "角色", "需要", "这个", "场景",
    }
    pairs = {t[i:i+2] for t in terms for i in range(len(t)-1)} - ignored
    ranked = []
    for group, row in cards:
        name, problem = row[:2]
        if name == query:
            yield group, row
            return
        score = 20 if name in query else 0
        if any(alias in query for alias in ALIASES.get(name, ())):
            score += 10
        score += sum(3 if p in name else 2 if p in problem else 0 for p in pairs)
        if score >= 3 or (len(query) == 2 and score):
            ranked.append((score, group, row))
    ranked.sort(key=lambda hit: -hit[0])
    for score, group, row in ranked[:limit]:
        if score * 2 >= ranked[0][0]:
            yield group, row


def lookup(query, limit=3):
    query = query.strip()
    entrances = [r for _, r in rows(ROOT / "entrances.md")]
    modes = [r for r in entrances if r[0] == query]
    header = ["入场方式", "适用条件", "示例", "风险", "试读"]
    if query in ("入场", "开场", "入场六案", "入场方式", "开场方式") or modes:
        return "\n".join(" | ".join(r) for r in [header] + (modes or entrances))
    blocks = []
    for group, (name, problem, a, b, fail, check, source) in search(query, limit):
        blocks.append(f"【{group} · {name}】{problem}\n甲　{a}\n乙　{b}\n"
                      f"失效　{fail}\n试读　{check}\n依据　{source}")
    if query == "场景进入":
        blocks.append("\n".join(" | ".join(r) for r in [header] + entrances))
    return "\n\n".join(blocks) or "无匹配。换用能力名或具体问题，勿强套方案。"


def comparisons():
    """读出成对的案例，保留另一种处理作为对照。"""
    text = (ROOT / "clip-studies.md").read_text(encoding="utf-8")
    for section in text.split("\n## ")[1:]:
        tags = re.findall(r"^### [^\n]+｜(.+)$", section, re.M)
        yield {word for line in tags for word in line.split("、")}, section.strip()


def lookup_cases(query, limit=1):
    query = query.strip()
    names = [query]
    if query in ("开场", "入场", "开场方式", "入场方式", "入场六案"):
        names.append("场景进入")
    elif not any(query == r[0] for _, r in rows(ROOT / "entrances.md")):
        names.extend(r[0] for _, r in search(query))
    pairs = list(comparisons())
    # 同一方法可能用于不同难题，按题目中的具体措辞区分同标签片例。
    words = {query[i:i+2] for i in range(len(query)-1)} - {"怎么", "如何", "怎样"}
    pairs.sort(key=lambda pair: -sum(w in pair[1].splitlines()[0] for w in words))
    matches = []
    for name in names:
        for tags, section in pairs:
            if name in tags and section not in matches:
                matches.append(section)
    if not matches:
        return "暂无配对片例。请查通用方法，勿强套案例。"
    note = "以下时间只对应链接上传版。只迁移选择依据，不复制情节或用片例改动已交付结果。"
    return note + "\n\n" + "\n\n".join("## " + s for s in matches[:limit])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query", help="问题、能力名、领域名或入场方式")
    parser.add_argument("--cases", action="store_true", help="查实看片段，默认返回一组对照")
    parser.add_argument("--limit", type=int, choices=range(1, 7),
                        help="问题匹配数量，默认三条方法或一组对照。精确领域名返回该领域全部方法。")
    args = parser.parse_args()
    find = lookup_cases if args.cases else lookup
    print(find(args.query, args.limit) if args.limit else find(args.query))
