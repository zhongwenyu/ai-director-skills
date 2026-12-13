# 动作与特效的按需扩展

只处理当前拍实际呈现的事件。先在本拍 basis 中找到直接证据，取该键为 evidence。可用定稿 script、镜头表 shot、明确的用户要求 user、已确认的本镜参考 reference 或明确延续到本拍的相邻镜头 neighbor。题材、世界观和人物卡能约束演法，不能凭空引入事件。证据键通过校验后仍需核对原文是否真的支持本拍。

| 本拍内容 | 选用字段 |
|---|---|
| 武打剧中饮茶、闲谈，提起昨天的比试 | 基础 signals、lines，省略两项 |
| 同场转入需要协调走位和节奏的动作段，无特效 | 仅 choreography |
| 都市办公室中出现已定的非写实影像，人物坐着观察 | 仅 vfx，观察反应用 gaze 或 reaction |
| 已定的复杂身体运动和特效同时出现 | 两项并用，说明共同的时间节点 |
| 切回听者近景，场外仍有动静 | 只写可见反应和实际声源，不续写画外动作 |
| 动作结束后对话，镜中仍有已定特效逐渐消散 | 只在需要表现消散的拍保留 vfx，恢复普通光线后省略 |

每项用 subject 指明主体，action 取 keep 或 enhance，后者必须写 why。共享原有镜头、拍时窗和原稿约束。简单单一效果可沿用 signals.effect，避免同一事件重复描述。不要为了激活模块增加切点、慢动作、额外人物、特效或音效。

## choreography

仅在动作本身承担叙事且需要多阶段运动、复杂空间关系或精确配合时使用。武打、舞蹈、竞技均可适用。基础字段已能说清的跑动、起身、递接、日常手势直接用原有维度。

- phases 只列本拍可见的阶段，承接上拍姿态，结束位置交给下拍。动作中途切镜时不要提前收势。
- motionStyle 从既有人物运动特点、体力和世界规则取值。balance、coordination 交代支撑、重心和身体协调。trajectory、speedCurve 描述路径和速度变化。
- 多人同框时选 spacing、timing、silhouette 说明间距、错时和轮廓可读性。followThrough、recovery 交代余动与恢复。后续普通文戏里的呼吸和疲劳用基础字段。

## vfx

特效需有本拍实际表现。普通窗光、雨雾、衣摆、实景烟气等按 light、atmosphere、appearance 描述。人物说起能力或比喻性的“眼里冒火”不产生视觉效果。

- phase 只写当前阶段，如初现、持续、变化、衰减或残留。appearance 沿用既定形态、材质、色彩和亮度。世界规则及跨镜不变量复用 locks.invariants，来源记入 locks.basis。
- 按取景选 origin、scale、layers、motion、particles，交代来源、相对尺寸、前后层次、运动与拖尾。没有粒子就省略。
- 按实际作用选 lightResponse、materialResponse、atmosphereResponse、occlusion、residue，交代照明、材质、空气、遮挡和留存。效果在画外且只有反光可见时，用基础 light 表达即可。

摄影和声音共用现有 signals。camera、framing、rhythm 记录跟随对象、视差、焦点、速度变化与落幅。foley、ambience、silence 记录对应声源、方位、进入与衰减。只保留符合原镜头设计且能辨识的部分。
