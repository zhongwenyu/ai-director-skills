# AI 导演技能库

跨阶段制作、工作台操作和查询记录从 [director-workstation · 导演工作台调度](director-workstation/SKILL.md) 进入。单项创作可直接用下表中的技能。

从已经和作者讨论成形的短篇小说出发，先写全剧本，再分集和分镜。画面、音色需求从实际镜头和原句提取，资产就绪后再细化 H3 表演和摄影。

| 顺序 | 使用入口 | 拿到什么 |
|---|---|---|
| 按需 | [character-profile · 人物设定](character-profile/SKILL.md) | 按戏份提炼可跨场景复用的人物短文，保留作者自由文本 |
| 1 | [screenplay · 小说转剧本](screenplay/SKILL.md) | 围绕核心体验增删和重组剧情，交付连续剧本、声源和关键表演意图。忠实整理沿用原稿 |
| 2 | [storyboard · 分集与分镜](storyboard/SKILL.md) | 分集正文、逐镜导演稿、声画时窗、生成组与资产需求 |
| 2、4 | [camera-director · 摄影设计](camera-director/SKILL.md) | 分镜时设计拍法，分镜锁定后细化同步。96 张原型中有 86 张单镜卡和 10 张组接卡 |
| 按需 | [micro-expression · 人物微表情](micro-expression/SKILL.md) | 按人物和节拍归类，从[13 类 90 种神态](micro-expression/references/expressions.md)中查找可直接使用的短提示词 |
| 3 | [制作交接](storyboard/references/format.md#四分镜通过后的制作顺序) | 在工作台核对并制作人物、造型、场景、道具图和音色。区分只发声与只出镜 |
| 可选 | [performance-director · 表演导演](performance-director/SKILL.md) | 在分镜锁定后通读连续场次，创作有因果和回应的互动，给逐组 PE 一份共同排演稿 |
| 可选 | [action-vfx-director · 武打特效总导演](action-vfx-director/SKILL.md) | 统筹多组动作/特效戏的短镜快切、打击感四要素、炫目动效与跨组空间账本，交付 `action-vfx.md` |
| 4 | [h3-context · 逐拍增强](h3-context/SKILL.md) | 保留原句和切点，按实际需求补齐表演意图、动效与摄影（不做僵硬微操），交工作台编译并生成分镜视频 |
| 5 | [action-edit · 动作节奏剪辑](action-edit/SKILL.md) | 审看全套生成原片后产出结构化 `edit-plan.json`，用确定性 FFmpeg 管线完成动势卡点、打击冲击强化与声画无缝成片 |

调度 Skill 和各创作 Skill 放在同一个父目录里使用。编剧和导演判断由 Agent 完成，脚本负责核对、导出和检索。本仓库不包含工作台数据库、媒体生成服务或自动发布任务。

## 给 Agent 的请求示例

> 用 $director-workstation 核对当前项目第 1 集第 2 个分镜的 PE 和提示词生成记录。只查两个沙箱的会话与产物，不重新生成。

> 用 screenplay 把作品目录里定稿的短篇小说改成完整剧本。保留结尾的误会，处理心理和旁白，交付可以直接读的正文和下游结构稿。

> 用 storyboard 先分集，再做第一集的分镜。按 16:9 设计，使用 camera-director 构图。先给我分镜和图像、音色需求，暂不生成媒体。

> 用 $micro-expression 按镜头给每个人物归类。说话人说完后微笑不露齿，听者害羞低头，又悄悄抬眼。分别给出编号和一句提示词。

> 将已选素材和本组分镜交给 h3-context。只增强原有表演和摄影，复核原句、声源、发声时窗和切点。

## 走一遍离线样例

[虚构小说](examples/novel.md) → [剧本](examples/screenplay.json) → [分集](examples/episodes.json) → [第一集](examples/EP001.json) / [第二集](examples/EP002.json) → [首组增强方案](examples/EP001-G01.context.json)。样例刻意用同一场景跨集验证接续，集长与集数不作创作模板。没有提供真实媒体，内心声的制作路径尚未绑定。

使用 Python 3.9+，缺依赖时运行 `python3 -m pip install -r requirements.txt`。从仓库根目录运行以下命令。演示输出写到新的临时目录，正式创作时把输入和输出换成作品目录。

```bash
out=$(mktemp -d)
python3 -B screenplay/scripts/script.py examples/screenplay.json --out "$out/script.md"
python3 -B storyboard/scripts/board.py examples/screenplay.json examples/episodes.json --out "$out"
python3 -B micro-expression/scripts/search_expression.py 害羞 低头
python3 -B camera-director/scripts/search_camera.py 听者反应 --limit 2
python3 -B storyboard/scripts/board.py examples/screenplay.json examples/episodes.json examples/EP001.json examples/EP002.json --out "$out"
python3 -B storyboard/scripts/board.py examples/screenplay.json examples/episodes.json examples/EP001.json --group EP001-G01 > "$out/group.json"
python3 -B h3-context/scripts/check.py examples/EP001-G01.context.json --input "$out/group.json" --pe
echo "$out"
```

阅读 `script.md`、各集的 `script.md` 和 `storyboard.md`。在 `asset-needs.json` 核对画面和发声需求。例中灯只交接一次，罗青的邀请跨镜但只登记一次，“醋”被提到但没有入镜。需求不代表已经生成。结构检查通过后仍需审读剧本、试读对白和核对素材。

运行全部离线测试可用 `python3 -B -m unittest discover -s tests -v`。
