# 分集、分镜和资产交接

使用同一版 [screenplay 全剧本](../../screenplay/references/format.md)。下列是创作阶段的数据格式。事件、镜号和角色称呼均为创作索引，不可当作数据库或媒体 ID。工具不登录、不改项目、不生成媒体。

## 一、分集

按 [episodes.schema.json](episodes.schema.json) 写一份 [episodes.json 示例](../../examples/episodes.json) 所示的分集方案。

- `scriptRevision` 与全剧本 `revision` 相同。每集 `id` 如 EP001，`title` 是标题，`from/to` 是首、末事件号，两端都计入。全剧按数组顺序紧密覆盖。不要从小说章节号推断集号，也不要在大纲中再抄一版对白。
- `summary` 概述本集变化，`entry/exit` 写边界状态。必要时写 `estimatedSeconds`、`aspectRatio`。分集可在场中落点，下一集保留原场号并显示“续”。集数、每集时长和用户指定的揭露时间另按实际剧本验算。

## 二、每集分镜

按 [storyboard.schema.json](storyboard.schema.json) 为每集写一份文件。例如[第一集](../../examples/EP001.json)有一条跨镜对白，[第二集](../../examples/EP002.json)有跨组持物交接。以下是设计选择，实际数量依剧情和时长而定。

| 层级 | 约定 |
|---|---|
| 单集 | `scriptRevision`、`episode` 与上游对应，`aspectRatio` 取本集优先的实际画幅。可补 `style` |
| 生成组 groups | `id` 全剧唯一，建议带集号。整数秒 `duration`，可写 `invariants`。每组独立从 0 计时 |
| 剪辑镜头 shots | `id` 本集唯一。组内秒 `window` 为 [开始,结束]，可以是小数。按序从 0 铺满，不留空档 |
| 来源 events | 引用本镜承载的剧本事件号，首次出现顺序必须与源稿一致。一个镜头只引用同场的事件。同组相邻镜可承接同一事件，不允许跨组重复登记。长动作先在上游按自然阶段拆成几个稳定事件 |
| 拍法 | `purpose` 说清要读到的变化。用 `frame` 写景别、角度、朝向、构图，`camera` 写运动或固定、触发、焦点和落幅。可选 `cameraRef` 只接受单镜卡号 |
| 调度 | `entry/action/exit` 表示首态、可拍过程、末态。需要时用 `light/sound` 说明光线与声场，用 `transition` 说明接镜。组内换场须在新场第一镜说明切入方式 |
| 可见项 | `cast` 是角色键到可见造型名的映射。无人物用空对象。稳定的造型名称跨镜复用，表情变化不新建造型。群像用上游群体键。需要场景一致性时 `showPlace` 为 true，纯局部按实际取景选择。用 `props` 记录关键物件名到可见状态的映射，持有变化写在动作中 |
| 发声 lines | 组内按起句顺序写 `event` 与 `window`。直接引用原事件，禁止另抄台词。起句镜必须包含事件。跨切点后继续听到同一句时不再登记。各句在组内说完，确有叠话时在后一句用 `overlap` 说明原因 |
| 声源 source | dialogue 默认 onscreen，起句人必须在该镜 cast 中且能看到发音。若起句就在画外，写 offscreen。原定 offscreen、inner、narration、device、system 原样继承。画面文字和非语言声音不占人声行 |

## 三、执行和交付

在技能集合目录执行。使用 Python 3 和支持 Draft 2020-12 的 jsonschema。命令中的样例路径换成作品路径即可。分集和分镜都由创作 Agent 先写，工具只做校验、渲染和需求归并。每次使用当前版本专属的导出目录，避免不同批次的旧稿混入。省略 `--out` 只检查。

```bash
python3 -B storyboard/scripts/board.py examples/screenplay.json examples/episodes.json --out /tmp/短剧样例/分集
python3 -B storyboard/scripts/board.py examples/screenplay.json examples/episodes.json examples/EP001.json examples/EP002.json --out /tmp/短剧样例/分镜
python3 -B storyboard/scripts/board.py examples/screenplay.json examples/episodes.json examples/EP001.json --group EP001-G01
```

第一条导出每集 `script.md`。第二条只导出已提供分镜集的正文、 `storyboard.md` 和本批次 `asset-needs.json`。只传部分分镜可单独检查，`missingBoards` 列出未提供的集，不能拿局部清单覆盖全剧素材。要汇总全剧请一次给齐所有已定分镜。已存在的同名文件内容不同时整批停止写入，换一个新目录导出即可。遇到语速提示请按实际语言试读，它不决定表演速度。

第三条将一组输入写到标准输出。它保留前后状态、本集概要、全剧约束、本组场次与人物、逐镜时间和原句。将其交给 [h3-context](../../h3-context/SKILL.md) 前，核实实际资产和声音路径。全剧梗概、本集结尾、人物误信与暂缓揭示的信息只供推理。

## 四、分镜通过后的制作顺序

1. **核对需求。** `images` 按类型、规范名、造型或状态合并并保留使用位置。逐项检查近义名、局部出镜、群体与造型变体。跨集同一人不因换衣重建身份。只在台词里提到的物件不出图。文字与音效在 `textAndSfx`，对照事件安排，连续出现不表示要重复播放。
2. **资产制作。** 有工作台时参考现有 jimeng-assets 和 jimeng-asset-images。先查已选资产并解析同一身份，再补必要的基准图、变体、场景和道具。人数、造型与画面状态以分镜为准。只绑定该组确需的真实可用图片，并按实际上传顺序编号。
3. **声音制作。** `voices` 按发声人归并，含逐句原文、来源和窗口。依据角色常态、现有音色和用户选择交给 jimeng-character-voices。群体、系统或设备播报要单独判断处理方式，不能批量克隆。复用已选声音，样本时长限制仅针对样本。画外音、内心声和旁白不驱动画内口型，按已确定的独立轨或分轨流程处理，未定先记缺口。
4. **分镜视频。** 实际图、音色、声轨和组内来源就绪后，由 h3-context 结合已选媒体细化表演，交给工作台 minimax-h3-video、h3-prompt-writing 编译。按工作台要求，一集的 `script.md` 对应单集正文，一组对应一个工作台 shot，`description` 为该组中文导演稿，`dialogue` 按发声次序汇总，`duration` 为组长。只在已授权制作时由工作台按真实 ID 排队。没有工作台时只交付需求及文稿，不宣称已入库或生成。
