# 按镜头任务查运镜

[原型库](camera.jsonl)每行一张卡，检索仅依赖本技能和 Python 3 标准库。默认只返回三张简卡。按需查看选中的英文和来源，不要整库载入上下文。

## 选择顺序

1. **先锁定**原稿要求的景别、轴线、运动、画幅、人物位置和切点。判断观众先看到什么，哪一刻要注意谁，最后必须看清什么。画内运动或表演已经能完成信息交接时，保留定镜。
2. **再检索**。用短意图词搭配已知限制。多个词需同时命中。无结果时先换意图词，不放松硬约束。只有题材或笼统情绪时先找可见的触发动作。
3. **排除冲突**。逐张读 trigger 和 avoid。检验景深能否分离目标、人物能否走到指定位置、遮挡是否真实存在、动作与推拉是否有足够时间、末态能否接下镜。相邻镜头允许有意重复，用 exclude 排除无意重复。
4. **适配**。只取一个连贯方案。卡片给出的左右、具体表情和身体动作是演示，按已锁定的轴线、声源、参考图与表演调整。en 是单段摄影参考，需与表演合写并核对英文语义。原稿已定运动时只补触发、相对速度、焦点、停点等空缺。

以下命令在 camera-director 目录运行。

```bash
python3 scripts/search_camera.py 失落
python3 scripts/search_camera.py 对峙 --move static --scale MS
python3 scripts/search_camera.py 听者反应 --move rack_focus
python3 scripts/search_camera.py 环绕 --exclude C1705 --limit 2
python3 scripts/search_camera.py --id C1005
python3 scripts/search_camera.py --sequence 正反打 --full
```

如同样表现失落，观众还要看清眼神时可查固定近景。已读懂反应、接下来要交代人物与空场的关系时可查后拉。角色低头并不自动触发运镜。

## 卡片与检索字段

- `id` 是稳定卡号。用 `--id` 查一张完整卡。默认按意图词、名称、触发和轨迹匹配，排除禁忌、英文和来源文本。相同相关性下优先提供不同动作及构图。无匹配返回空数组。
- `--move` 选择主摄影动作。固定 static，缓推 slow_push，快推 fast_push，后拉 pull_back，横摇 pan，纵摇 tilt，跟拍 follow，横移 truck，手持 handheld，移焦 rack_focus，环绕 arc，甩镜 whip_pan。也支持中文动作名和常见旧库别名。按主动作筛选，手持跟拍可查 `--move follow` 加关键词“手持起伏”。
- `--scale` 指起幅景别，EWS、WS、MLS、MS、MCU、CU、ECU 从大远景至大特写。`--angle` 可取 eye、high、low、top、dutch。`--view` 可取 front、three_quarter、profile、back、ots、pov、detail、space，按主要视向或取景对象分类。
- `--sequence` 或明确检索 sequence 只查多镜组合。Design 可用它比较组接方案。Enhance 只核对已有切点、视线、声画与动作衔接，不得在单镜内增加剪切。已有画外音方案优先。
- `--full` 同时给出 intent、en、refs。来源是提炼依据，卡片不承诺逐帧复刻原片。可按下表在导演工作台仓库（ai-director-workstation）的源库查阅，普通使用无需源库。

| refs 前缀 | 相对工作台仓库路径 | 匹配字段 |
|---|---|---|
| gold | libraries/camera_library/gold_camera_archetypes.jsonl | entry_id |
| shot | libraries/camera_library/camera_shots.jsonl | entry_id |
| combo | libraries/camera_library/camera_combos.jsonl | entry_id |
| frame | libraries/camera_movements_library/camera_movements_library.jsonl | id |

frame 来源可据 images 查看已有参考帧。原始记录中的统一风格与叙事功能默认值不作为检索依据。筛选案例时区分定点摇摄和移动机位、跟随和拉开距离、变焦和前移。将剪辑类编码与单镜运动分开。新增卡保留不同来源编号，按新的可见触发和落点区分方案，避免仅替换角色、道具或题材。
