# 独立流程管理页的 25 个流程

只在用户明确使用 /workflows、编号流程或已有 dramaId 时走这里。主工作台项目用 [studio](studio.md) 中的接口。两套存储、ID 和任务状态分开，不凭同名自动建立映射。

## 每一步怎么运行

1. `GET /api/workflow` 读当前阶段定义，`GET /api/dramas` 与 `GET /api/dramas/<dramaId>` 核对目标及上下游状态。确需新建时才 `POST /api/dramas`，传 title、episodeCount、episodeDuration（秒）和 aspectRatio。下表依据工作台 agent-tpl/manifest.json，依赖列用编号简写，按依赖执行，不能按数字顺序机械推进。
2. 令 `F=/api/dramas/<dramaId>/stages/<完整流程ID>`。按实际集号检查前置产物和版本，`POST F/initialize` 准备输入。初始化本身不启动模型。打开 `短剧/<dramaId>/flows/<完整流程ID>/`，读该目录 SKILL.md、context/task.json、inputs.json、global-snapshot.json 和所需私有上下文。
3. 让相应执行者只写本流程 output。按模板制作下表主产物、result.json 及索引，分集文件保留集号。组内共享信息通过 global-patch.json 交主导演审查。只展示或调整指定流程时不要自动推进下游。
4. 按本流程脚本约定运行 `python3 scripts/register_artifact.py --flow . --file <流程内相对路径> --title <名称>`，分集加 `--episode-id <集号>`。也可用 `POST F/artifacts?name=…` 上传登记。核对 artifacts.json 和回读结果。再 `PATCH F` 提交 status、note；无产物不标 completed，跳过说明理由，需补资料时按实际情况标记 waiting_input 或 waiting_tool。
5. 13 的 `GET/POST /api/dramas/<dramaId>/video-generations` 管理生成记录。登记不等于提交视频；每次真实重试用新 ID，同一次尝试更新原记录。遵守该接口的时长约束，不能直接套用工作台 5–15 秒组。12 的离线提示词和 13 的登记不会自动产生主工作台的双沙箱历史。

## 输入依赖、操作与主产物

| 流程 ID | 依赖 | 执行和检查 | 主产物 |
|---|---|---|---|
| 00-director | 无 | 主导演协调。明确改编范围、版本、责任和停止点 | project-plan.json |
| 01-topic | 无 | 选题。从创意或原文提炼受众、核心矛盾和结局方向 | topic.json |
| 02-story-outline | 01 | 大纲生成。将选题展开为人物选择和因果链，核对伏笔兑现 | story-outline.json |
| 03-character-bio | 02 | 人物小传。写人物动机、关系和辨识度，区分长期特征与临场行为 | character-bio.json |
| 04-episode-outline | 03 | 分集提纲。按事件划分分集起止，核对跨集承接 | episode-outline.json |
| 05-episode-script | 04 | 分集内容。写可演正文，明确动作、台词、心理和声源 | episode-script.json |
| 06-art-direction | 02 | 视觉风格统筹。统一年代、风格、空间和色彩，列出连续性要求 | style-bible.json |
| 07-character-design | 03、06 | 角色设定。按身份和造型建角色视觉资产，检查变体 | character-assets.json |
| 08-scene-design | 05、06 | 场景图。按场景方位和时段做空景，核对入口、光源、尺度 | scene-assets.json |
| 09-prop-design | 05、06 | 道具。按出镜状态设计道具，检查尺寸与持用方式 | prop-assets.json |
| 10-episode-ingest | 05、17 | 本集剧本接入。装配目标集定稿、审校结果和上下集边界 | episode-package.json |
| 11-shot-breakdown | 10、07、08、09、18 | 镜头拆分。结合场景、角色、道具和预演拆镜，检查轴线与时长 | shots.json |
| 12-video-prompts | 11 | 视频生成提示词。按组结合表演、摄影和真实引用编译请求，核对音画路由 | video-requests.json |
| 13-video-generation | 12 | H3 视频执行。按授权执行、追踪并登记每次生成，检查真实文件 | video-results.json |
| 14-voiceover | 11 | 配音。逐句安排发声者、音色与时窗，防止重复对白 | voice-results.json |
| 15-quality-review | 13、14 | 连续性质检。检查画面连续性、口型、声音和选用版本 | quality-report.json |
| 16-final-assembly | 15 | 成片合成。按审核通过的顺序混音合成，检查交付文件 | episode-delivery.json |
| 17-dialogue-review | 05 | 台词诊断。逐句试读，校正人物口吻、接话和信息重复 | dialogue-review.json |
| 18-action-previs | 10 | 动作预演。检查站位、动作方向和时间，复杂动作按需预演 | action-previs.json |
| 19-storyboard-board | 12 | 分镜看板。将每组镜头、参考和请求对应到可审阅看板 | storyboard-board.json |
| 20-acting-polish | 17 | 表演外化。把心理与台词意图落到可拍动作和反应 | acting-script.json |
| 21-script-gate | 20 | 剧本审核定稿。比对原著、事件、台词与审校意见，登记定稿版本 | script-gate.json |
| 22-keyframe | 11、07、08 | 关键帧。按镜头构图与人物场景关系制作关键帧 | keyframes.json |
| 23-first-frame | 22 | 精修首帧。对选中帧修正结构、身份和接镜状态 | first-frames.json |
| 24-take-review | 13 | 视频选片。对照原分镜比较各次生成，记录选用理由与返工项 | take-review.json |
