# 工作台操作与任务管理

## 连接与定位

- 默认主界面为 `/#/projects`。从部署目录的 `AGENTS.md`、服务工作目录和当前代码确认入口。本机常用工作台根为 `/home/zhongwenyu/project/playlets-studio`，服务端可经 `http://127.0.0.1:8765` 访问。其他环境使用实际配置。优先用已授权会话。
- 新会话用 `POST /api/login`，JSON 字段 `password` 从部署端已有安全配置或 `runtime/initial-password.txt` 读取。仅在内存中保留返回的 Cookie。本次创建的会话结束时 `POST /api/logout`。不输出凭据、签名链接、数据库连接串或原始 HTTP 请求头。
- 本文各表的 `P` 代表 `/api/studio/projects/<projectId>`，`E`、`S` 分别代表真实 episode.id、shot.id。请求体用 JSON，上传二进制除外。以下路径中的占位符需替换。
- `GET /api/studio/projects` 按 ID、标题和范围找项目，`GET P` 查完整对象，`GET P/jobs` 查活动与近期任务。将目标集和镜号映射到 `episodes[].shots[]`，核对标题、原稿开头和相邻镜头。直达页为 `/#/shot/<projectId>/E/S`。
- 业务修改走工作台 API。工作台的 project.json 是数据库镜像，离线作品目录的 JSON 需要显式交接。覆盖已有正文、批量更新、替换资产前，在私有工作目录保留对应原值、ID 与媒体引用。更新后重新 GET 比对。删除、整批清空、外发和远程同步各自按用户授权处理。

## 选择执行方式

| 入口 | 用法与副作用 |
|---|---|
| 项目对话 | `POST P/agent` 传 `prompt,action,context`，普通对话用 `action:"chat"`。写明创作依据、范围、目标字段和停止点。单次编辑走 PATCH，避免在 Agent 写入时并发编辑 |
| 分集对话 | `POST P/episodes/E/agent`，传 `prompt`，按需传 `context.shotId`。由分集导演返回要修改的 shots。需要工作台双沙箱的目标镜设 `compileH3=true`，只拆镜设 false；编译轮 `generations=[]`。明确要求只审阅时不返回修改 |
| 全剧分阶段 | `POST P/drama-pipeline`，传 `fromStage,episodeBatchCount,generateMedia`。适合需要评分和逐阶段审批的项目。已有定稿时优先从相应步骤接续 |
| 分集分阶段 | `POST P/episode-pipeline` 传 `episodeId,fromStage`，依次 `skeleton → camera → acting`。骨架步骤可能重建本集分镜，已有绑定时先检查。完成后审阅，批准将向该集各镜派发视频流程 |
| 单镜双沙箱 | `POST P/shot-skills/E/S` 只编译文本对。两个阶段分别有历史查询，详见 [H3](h3.md) |
| 单镜或批量制作 | `POST P/video-pipeline`，显式指定 `episodeId,shotIds,fromStage,skipVideo`。默认可按镜派发多条任务，逐个记录 runs。省略镜号或传空列表可能覆盖整集 |
| 查 Agent 活动 | `GET P/agy-activity`、`GET P/agy-subagent/<sessionId>` 用于工作台关联会话。PE 与提示词优先查专属历史接口 |

### 阶段式审批

上述三个 `*-pipeline` 均可用 `GET P/<流水线名>/runs` 查列表，`GET P/<流水线名>/runs/<runId>` 看详情，`POST P/<流水线名>/runs/<runId>/stop` 请求停止。只对全剧或分集处于 `waiting_approval` 的节点使用 `POST …/runs/<runId>/approve`。先读当前阶段及实际批准后果。

| 全剧起点 | 应读材料和验收内容 | 批准后 |
|---|---|---|
| premise | 创意、故事规则、冲突与立项评分 | 人物设定 |
| personas | 人物短文、关系、说话辨识度与人设评分 | 剧情大纲 |
| outline | 因果与逐集推进、节奏评分 | 分集编剧 |
| writer | 各集可演正文、编剧评分 | 对白打磨 |
| dialogue | 原句与修订、对白评分、无背景盲审 | 资产阶段，可真实生成图像和声音 |
| assets | 视觉资产及音色清单、媒体与缺口 | 进入分集导演，可能启动多集拆镜 |

评分供判断，不自动代表用户验收。需要修订时按具体起点和 `revisionNote` 发起，按需带 `useLastScoreFeedback`。只要文本时停在所需产物处，不能依赖 `generateMedia:false` 阻止后续批准进入资产阶段。全剧剧本关卡传 `skipAssets:true` 会跳转分集；最终派发前明确非空 `episodeIds`，空值可能选中全部有正文的集。分集批准默认从灰模开始，包含视频。只做单镜时单独调度指定镜号。

## 查进度、失败与停止

1. 202 只说明受理。记录项目、目标、kind、jobId 或 runId；按实际任务间隔查询，运行中不重复 POST。401 重新登录，404 核对部署与 ID，409 先查占用及原任务。超时或断连先查历史、已有媒体和服务回执。普通 jobs 只含近期与活动任务，不能据此判定旧记录不存在。
2. 失败时区分输入缺口、沙箱执行、校验、入库、媒体服务和后期。先修原因。已有原片且仅混音失败时按服务支持的原片恢复路径处理。图片有可恢复的服务回执时使用 `POST P/resume-image` 加 `jobId`，先确认 provider 支持且没有停止要求。
3. 收到停止要求先停派发脚本、批量调度和对应流水线。项目对话用 `POST P/agent-stop`，分集对话用 `POST P/episodes/E/agent-stop`。两者不负责独立文本任务或 GPU 取消。独立 shot-skills 没有通用 stop 路由，按部署支持的任务管理方式精确定位运行 ID 和进程，不能凭模型名批量结束。
4. 对已送达的图片、语音、视频任务逐个核查实际 provider 和后台状态。未能取消的明确标为仍在运行或待确认。只有核对活动队列、对应进程与下游回执后才报告已停止。观察、更新文档、重启服务和查询历史都不构成恢复指令。
