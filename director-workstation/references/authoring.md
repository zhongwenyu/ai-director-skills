# 创作与入库

## 创意、原著和剧本

交给编剧时分清作者指定的事实与边界、作者希望观众追看的内容、用来说明偏好的举例。把已有的看点判断连同适用范围明确传给编剧，保留原意，别只概括成“加强张力”。举例里的开场、视角或具体事件只有在作者要求采用时才成为指令。作者没定看点时，让编剧根据全篇的主动选择、关系变化和后续回报自行判断。沿用本次确定的看点和本版剧本交接给分镜与表演导演，具体演法留给各自决定。

1. 只有创意时，从人物选择和后果入手，每轮解决最影响后续的一项分歧，逐步完成短篇小说。已有正文则沿用它，记录范围和修订版本。指定前 N 章与指定前 N 集的覆盖要求不同。除作者明确要求，不默认一章一集。
2. 提取故事设定、已知事实、关系与主要剧情，区分观众已知、角色已知和传言。用 [character-profile](../../character-profile/SKILL.md) 得到每人一段可编辑短文，避免把一次反应概括为常用微表情。造型、单句重音和本场走位分别交给资产、分镜和 PE。
3. 用 [screenplay](../../screenplay/SKILL.md) 改编连续剧本。根据说话目的、关系和对象判断是否需要停顿、口语词、接话或自我修正。能用行动让观众读懂的心理尽量外化；必须听到的叙述写明旁白、内心声或画外对白。新编时按核心表达取舍剧情，允许增删、重构事件及调整话轮，区分原著与原创来源。忠实整理时保留原稿。通读与试读之后再锁定事件顺序。关键内容在剧本中有可演或可听的事件，分镜里有能看清或听清的时段，PE 里有具体演法。按本次授权阶段检查，不能以意图说明代替声画。
4. 用 [storyboard](../../storyboard/SKILL.md) 通读剧本，按事件范围和时长设计分集边界，检查跨集动作和信息承接，先交付逐集正文。已有正式分集沿用原编号与边界。只要求剧本或分集时在这里停止。

## 分镜与摄影

以目标集定稿、相邻集边界、场景空间、在场人和可用时长为输入。每个生成组对应工作台一个 shot，5–15 整数秒；组内子镜允许更短。按组内时间从零连续排到组尾，逐句安排起止、听者、声源和口型可见性。一次发声只登记一次，跨切点可延续。

调用 [camera-director](../../camera-director/SKILL.md) 的 Design 模式。给每镜明确注意点、景别、角度、画面左右、轴线、运动触发与停点、焦点和接镜状态。叙事无需移动时固定机位。武打或特效按实际段落启用，先明确空间、接触、反应和环境结果。日常镜头不因题材自动增加这些要求。详见[分镜文件格式与制作顺序](../../storyboard/references/format.md)。

## 离线校验和导出

在技能库根目录执行，`WORK` 为作品目录，`OUT` 为新的交付目录，`BOARD` 为已写好的目标集分镜 JSON 路径。脚本核对和导出已有作品，创作内容由 Agent 按相应 Skill 完成。只执行本轮用到的命令。

```bash
python3 -B screenplay/scripts/script.py "$WORK/screenplay.json" --out "$OUT/script.md"
python3 -B storyboard/scripts/board.py "$WORK/screenplay.json" "$WORK/episodes.json" --out "$OUT/episodes"
python3 -B storyboard/scripts/board.py "$WORK/screenplay.json" "$WORK/episodes.json" "$BOARD" --out "$OUT/boards"
```

逐集核对 `<集号>/script.md`、`<集号>/storyboard.md` 和输出根的 `asset-needs.json`。多集同时交付时把多个分镜路径放在同一次 board.py 调用中。保留事件、集、组和工作台 ID 的对应表，写在私有作品目录。

## 与工作台交接

先读[接入和定位规则](studio.md)。创作或修订由获授权的 Agent 调用相关 Skill。以下写入仅用于保存已经完成的内容，避免同时启动重复创作。

| 目标 | 操作 | 回读检查 |
|---|---|---|
| 项目 | `POST /api/studio/projects` 至少传 title、aspectRatio，可带 brief、style、stylePrompt 和 script。已有项目按 ID 复用 | 画幅、风格、改编范围和已有分集 |
| 故事和人物 | `PATCH P` 传 setting、outline 等实际修改项。单人用 `{"persona":{"name":"人物名","profile":"自由文本"}}`，更新时附原 id | 在 personas 中读回；勿把人物设定卡与人物图片资产混为一个对象 |
| 总剧本 | `PATCH P` 传 script，带可解析的分集标题时可能合并到 episodes | 对照写入前后的各集 ID、标题、正文和已有镜头，不能仅凭总剧本长度判断 |
| 单集 | 缺集才 `POST P/episodes` 传 title、script。已有集 `PATCH P` 传 `episode:{id,title,script,aspectRatio}` 中需要的项 | 当前实现修改单集标题或正文时可能重组总剧本，回读两层。省略不改的字段，空字符串可能清空 |
| 分镜组 | 新组 `POST P/shots` 传 episodeId，从返回项目找新增 UUID。用 `PATCH P` 的 shot 对象传 episodeId、id、description、rawDescription、dialogue、duration、assetNames，按需加 cameraDescription | 原稿只含本组，切点、台词、资产名与真实目标一致。PE 优先读取 rawDescription，改源稿时同步核对。保留旧媒体，标出待复核的下游 |

工作台分集对话、评分流程和单镜双沙箱入口见[工作台操作](studio.md)。另有固定命令 `POST P/episodes/E/storyboard`、`POST P/batch-storyboards` 加 limit。后者选择前若干集，不适合任意离散集。固定命令可能同时制作提示词，不能据此声称已运行两次 Carbon High 沙箱。需要仅交付原稿时采用上面的分集交接或分集对话明确关闭编译。`POST P/acting-polish` 传非空 episodeIds 做分集剧本文戏精修，回读修改后再判断哪些分镜需调整。
