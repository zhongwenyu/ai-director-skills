# 资产、声音、视频与成片

P、E、S 和鉴权沿用[工作台接入](studio.md)。先确定本次只提取需求、实际制作、选择已有版本还是重新生成。每一步只处理目标范围，批量前展开确切的非空目标列表。

## 1. 从分镜提取

- 读 [storyboard 的交接规则](../../storyboard/references/format.md) 和本次导出的 asset-needs.json。按 images、voices、textAndSfx 分类，记录出现的集、组、人物造型、场景方向、道具状态、发声者、原句和时间窗。只被提起的物品不自动出图，画外发声者不自动入画，无声角色不因此创建音色。
- 按稳定身份、造型和使用条件匹配项目资产。先核对已有变体、正面图、主图、音色及选用状态。只提取时交付需求与缺口表，到此停止。
- 需要入库时 `POST P/assets` 传 name、type、description、prompt。常用类型为 character、scene、prop，服装和发型按实际资产类型选择。回读新增 ID，用 `PATCH P` 的 asset 对象更新指定项。跨项目复用走 `POST P/import-asset`，传 sourceProjectId、assetId，使用导入后的新 ID。已有文件用 `POST P/upload?name=…&targetId=…&type=…` 上传真实二进制，回读归属。
- `POST P/asset-association` 用于整理人物变体关联。referenceAssetIds 是关联资产 ID，referenceIds 是已存媒体 ID。核对图像生成依赖顺序，防止循环。分镜的 assetNames 使用入库后的准确名称。

## 2. 图像

调用工作台的 asset-image-gen 等对应技能设计图像提示词。默认按项目与服务配置执行，部署默认使用 Spark MiniMax H3 Image；未获授权不要换服务。单人先建立正面基准，再完成五格主图；单人变体参考关联人物的正面基准，群体用 group 单图。场景保留空间方位，道具白底完整留边。

- 单项 `POST P/generate` 传 `kind:"image"`、targetId、prompt、resolution、aspectRatio、referenceIds。批量 `POST P/batch-assets` 明确传 `assetIds`，省略会扩大到全项目。只做一集时先按该集需求筛选，跨集共用素材只做一次。
- 核对返回的 jobs、skipped、errors。已有、执行中和缺提示词是不同跳过原因。完成后查 imageId、frontImageId、sheetImageId 和真实媒体，查看五官、比例、服装、空间和完整性。生成后保留旧版本，人工确认单独记录。

## 3. 音色和独立音轨

- 用工作台 jimeng-character-voices 处理需发声的单人人物。优先复用已选音色。已有样本用 `POST P/select-voice` 传 assetId、mediaId。可从已有原声 `POST P/voice-from-media` 传 assetId、sourceMediaId、start、end、text，选完整干净短句，最长 3 秒。
- 新声线用 `POST P/generate` 传 `kind:"audio"`、targetId、prompt、speechText、language、seed、previewOnly。先试听再选择，核对 voiceId 与 voiceSampleId；群体不当单人。3 秒限制针对参考样本，整句对白按表演窗口正常制作。
- 对照每句台词和声源。独立音轨需要 productionPlan.voiceTracks，填写实际时间、原句、说话者、characterAssetId、provider、voiceId 或可用的同句 mediaId，不能捏造 ID。声音路由与当前编译路径一致，不让同一句在主画面和独立音轨重复播放。对白装不下时回到分镜调整。

### H3 主视频和画外音

每镜先核对声源与时窗。主视频只走 5090，保留同步对白与现场音效。无画外发声时不请求 4070 Ti SUPER，机外脚步、风声、撞击、环境音及无声画面文字均不触发支线。旁白、内心话、画外对白、设备或系统人声逐句登记在 `productionPlan.voiceTracks`，写明 source 与说话者，避免将其写进主提示词。不可用空计划覆盖已有声源。

只有 H3 独立画外音分支允许未指定参考音色的系统播报使用模型自身声音。保留 `source: "system"`、原句、说话者和窗口，省略未绑定的音色和资产字段。已指定音色的系统声、真人对白、心声与旁白仍核验真实引用，不得借用其他角色或虚构 ID。

有画外发声时，工作台按相同种子、组时长和画幅向 4070 Ti SUPER 的 H3 提交一次 368p 请求。只提取 WAV 作为独立音轨，通过主视频的 `voiceoverMediaId` 定位。核对任务的 `voiceoverRequest`、`voiceoverMetadata` 和媒体，用户明确要求听辨时再检查语句完整性、重复对白、音色、声音窗口及是否有额外环境声。相同种子不能保证不同分辨率逐帧同步。

按原样保存规则，视频请求传 `rawH3: true`。保留主视频原始字节，跳过混入环境音、配音、硬字幕重试及后期。需要试听时单独播放分轨。若主视频成功而支线失败，先查媒体与回执，勿直接重提主视频。

## 4. 编译与提交

按[双沙箱操作](h3.md)完成或复核 PE 与最终提示词。画幅优先取分集设置。核对 `assetNames` 解析出来的选用素材、人物五格图、场景与道具编号，存在空间空景或站位参考时把它们计入最终顺序。确认音色对应人物。当前参考模式最多 9 张图片、3 个音频。核对 sourceCoverage、spatialInvariants、blackIntervals、muteIntervals、voiceTracks 及提示词证据。

| 需求 | 入口与参数 | 注意 |
|---|---|---|
| 原有提示词直接生成 | `POST P/video-pipeline` 传 `{"episodeId":"E","shotIds":["S"],"fromStage":"video","skipVideo":false}` | 先核准目标有完整提示词，且当前自动选材与编译时一致。会真实提交视频 |
| 重新做空间、编译和视频 | 同一入口，从 greybox 起 | 灰模阶段可生成参考素材。fromStage 为 prompt 则从双沙箱开始。只更新文本优先用 shot-skills |
| 精确指定手动请求 | `POST P/generate` 传 kind 为 video、episodeId、targetId、prompt、mode、duration、aspectRatio、resolution、productionPlan 和对应引用 | mode 取 text、first、first-last、reference。首尾帧给真实 firstFrameId、lastFrameId。参考模式传有序 referenceIds 和 referenceAudioIds。默认 512p、turbo 为 false，依部署核对参数 |
| 指定多镜 | 按集传明确的 shotIds。逐镜顺序制作时每次只提交一镜，完成核验后再提交下一镜 | 批量默认可并行。不要把空列表交给 batch 或视频流水线；部分路径会退回整集 |

先核查活动任务与历史回执。视频服务可能执行较长时间。提交后保存 jobId、runId、媒体 ID，断连先查后续回执。对照实际 generationInput、模型、时长、分辨率、图片顺序、音频与最终输出，不能用最新文本推断旧视频使用了什么参数。

## 5. 质检、后期和交付

1. 通过带会话的 `GET /api/studio/media/<mediaId>` 读取实际文件，可用 Range 检查播放。下载到授权位置后用 ffprobe 查时长、画面尺寸与音轨，用 ffmpeg 解码检查。只有用户明确要求内容复核时，才使用本机 Antigravity 核看身份、持物手、轴线、切点、口型、动作因果、特效和前后镜衔接；核听语气、错声、字尾、混音和静音区间。技术通过与人工验收分开报告。
2. 返工只影响指定镜头。先按原因定位原稿、资产、PE、编译、画面或后期。问题单独记录，保留原始媒体。明确要求高清化才 `POST P/upscale` 传原始分镜 MP4 的 sourceId。
3. `GET P/episodes/E/video` 查整集状态。所有分镜都有当前视频且没有待执行的视频任务时工作台可自动合并；先查现有成片。获准合并且需要手动启动或重试时 `POST P/episodes/E/video`。兼容入口 `POST P/export` 加 episodeId，二者选一个。变更镜头、顺序、画幅或高清来源后复核版本与来源，不能拿旧片交差。
4. 核对成片集号、版本、片长和顺序。需要复核内容时再检查音画同步和结尾。给用户可访问的文件或工作台播放入口。只发给指定接收方，不把登录态附在链接上。
