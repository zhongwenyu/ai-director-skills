# 剧本格式和版本

以[全剧本 Schema](screenplay.schema.json)为准。可对照[小说样本](../../examples/novel.md)和[改编结构稿](../../examples/screenplay.json)。所有路径相对作品目录，技能目录只存方法和工具。

- `title` 是片名，`source` 写具体小说/剧本版本、采用的修订，`revision` 是本次改编稿版本。换稿必须换版本。可用 `premise` 和 `constraints` 简记全剧承诺、指定风格、必须保留的原句或禁止项。不要放凭据、会话全文和废案。
- `characters` 用稳定称呼作键，记录 `identity`。普通角色默认 person，群像用 group，只有声音的旁白或播报用 voice，其余用 other。出镜角色的内心声仍用本名。人物短文写入可选的 `profile`，详见[人物设定](../../character-profile/SKILL.md)。已有短文不重复拆栏。兼容 `baseline`、`relationships`、`speech`（措辞习惯）和 `voice`（音区、质感、节奏、口音等声音方向）。没有依据的部分留空缺，不假造已生成的音色。
- `scenes` 按播放顺序。场号 `id` 如 SC01，`origin` 写原文位置及本场改编来源。混合取材可简记所并段落与新写的关键行为。整场新写可标「改编原创」并简记承接的矛盾和对后文的影响，不编造章节出处。只整理时沿用原依据。`space/place/time` 为内外、地点、时间。用 `entry/exit` 记录会影响后续的进入与退出状态，包括信息差、时空、物件和关系。只写会影响这场的事实。
- `events` 按发生或起句顺序。每次独立的动作、发声、声音事实或可读文字各占一个事件。事件 `id` 全剧唯一，如 B012。同一句话说两遍仍有两个编号。合并或拆分时给新事件新编号，不能靠重新排序旧号掩盖语义变化。

| kind | text 写什么 |
|---|---|
| action | 可见行为及其必要结果，阅读稿以 △ 标记 |
| sfx / text | 非台词声音 / 观众必须读到的画面文字 |
| dialogue | 现场正常交谈，取景由分镜决定 |
| offscreen | 明确规定为画外的人声，如门外喊话 |
| inner / narration | 角色内心 OS / 叙述旁白 VO |
| device / system | 设备内人声或播报 / 设定中的系统声 |

所有发声事件必须有 `speaker`（角色键）与 `language`（例如 Chinese），可写 `to`。可念的文字只在 `text` 中保存一次。确需表演提示时填 `direction`，阅读稿显示为括注。没有发声的停顿写 action 或合并在相应行为里。

关键事件可写 `performance`，用 `role` 指明行为人或反应者。按需选择 objective、knows、believes、relationship、trueEmotion、surfaceEmotion、subtext、transition、speechIntent、intensity、audience、withhold。对方的独立反应若承担新信息，用新的动作事件承接。阅读稿只呈现可拍内容，结构稿保留完整意图。

从独立技能目录执行，校验失败时先修源稿。省略 `--out` 可在终端预览。工具只检查结构并渲染，不代写剧本。

```bash
python3 -B screenplay/scripts/script.py examples/screenplay.json --out /tmp/短剧样例/script.md
```

作者直接改动阅读稿时，先把修改合回结构稿并更新 revision，再重新导出。别用过期结构稿覆盖作者的修订。版本号由作者或负责编剧的 Agent 维护，工具不能发现版本号未更新的文字变动。

## 只读台词，检查耳朵听到的意思

```bash
python3 -B screenplay/scripts/script.py examples/screenplay.json --blind-dialogue
```

按首次发声顺序用同一编号代称同一说话人。只保留发声原文、声源类型和有发声的场次分隔。保留台词里的称呼，不能用作隐私脱敏。无发声时输出为空。默认输出完整阅读稿的行为不变。盲读仅供审阅，不能替换原稿用于制作。

先不看版本、角色说明和动作，标出听不清指代、接不上话、心声像复述前情的原句。再回到现场核对，分辨上下文能解释的省略和确实别扭的说法。人物有不同的说话对象，现场对话、心里话和有意讲述的旁白分开判断。比较多版时可以调换呈现顺序复核，允许各有所长。没有实际音频时只能判断文字听感。

## 比较观众在一件事发生前需要听多少话

对读时先在每稿正文各自找到同一个剧情变化，允许它们有不同的事件号。只读工具按正文顺序统计整稿和各事件开始前的发声字数。事件本身不计入此前字数。某稿缺少这个变化，单独记录缺失。不要拿场号、转场或另一件事替代。

```bash
python3 -B screenplay/scripts/pace.py examples/screenplay.json --before E03 --before E05 --seconds 30
```

仅计有说话人的 `text` 里的文字、字母和数字，不计标点、动作、表演提示、屏幕文字或音效。可选的 `--seconds` 指定**整份输入**的试排时长。总字数除以目标秒数只表示每秒平均要容纳的文字量。外语、数字、抢话、读屏和独立动作都可能改变用时。按实际语言和停顿试演，别据此判定成片时长或对创作打分。
