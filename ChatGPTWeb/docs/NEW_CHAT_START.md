# 全新对话启动约定

多张独立镜头默认使用[低成本批处理](BATCH.md)。每个登记聊天首镜全量，目视核验后 collect 记录 verified_anchor 和实际 uploaded_numbers，后续 handoff --cards 自动沿用同聊一致角色参考。结构图逐镜上传。注册、强制背面裁片、漂移或上下文不明时用 --full。恢复先查 status 和网页，再取 packet，禁止自动重发。

多镜头已有场景优先用 [Blender 批量导出](BLENDER_BATCH.md)。按[首镜核验规则](BATCH.md#减少同聊上传)先试一镜，稳定后每组串行推进，使用小预览与局部裁片审核。

适用于附着本项目目录的新 Codex 对话。三个入口 `$enhanced-imagegen`、`$chatgpt-web-route`、`$chatgpt-imagegen` 都启动下述完整流程，而不依赖旧对话记忆。原生 `$imagegen-route` 保留为显式后端选择；“ImageGen2.6 / Chat 中 ImageGen”指网页路线，不等同于“Codex 内置”。

新安装若只有初始化的空骨架目录，按根目录 README 的普通三参考流程运行。下列专属骨架清单、预设和历史数量仅适用于已装对应本地库的工作区。

## 从磁盘恢复上下文

1. 由实际 SKILL.md 位置向上三级解析项目根，切到该目录。读取 AGENTS.md、docs/AGENT_WORKFLOW.md、ChatGPTWeb/workflow.json 和 [DAILY_WORKFLOW](DAILY_WORKFLOW.md)。当前默认已经是网页，不重复问路线。
2. 依据 Shared/RESOURCE_MAP.json 检索主体别名、身份组、风格、动作及兼容 rig；读取实际 profile 和图片。不要求用户重新上传已注册图，不把上次生成图自动当身份锚点。无需前一对话的 task_id、tab、browser 或临时变量。
3. 读取实际使用工具的帮助/文档，而不是照猜旧接口。既有工具：ImageGen/scripts/reference_inputs.py、Shared/scripts/subject_rigs.py、Shared/scripts/hero_rig_library.py、Shared/scripts/three_layer_rigs.py、ChatGPTWeb/scripts/web_task.py。Python 用项目 .venv；Blender 路径按本机检测。先确认已安装 chatgpt-imagegen 与本地 verifier 存在。依赖缺失时说明具体缺什么，可继续独立准备；不可把缺依赖误报为已完成。需要精细手/足/可选附肢或自由摆姿时，从 `docs/HERO_RIG_LIBRARY.md` 恢复 6 个体型模板与 17 个 Hero 的绑定；需要真实身体网格和三层的部位隔离时，从 `docs/THREE_LAYER_MODEL_SYSTEM.md` 恢复 `L1_RIG / L2_BODY / L3_IDENTITY`。
4. 需要人物手部、动态动作、兽类附肢、物种比例或复杂服装时，读取 [STRUCTURE_AND_ANATOMY_QA](STRUCTURE_AND_ANATOMY_QA.md) 与 `ChatGPTWeb/assets/hero_generation_contracts.yaml`。准备器必须自动注入主体解剖/服装硬锁和用户已知漂移；中性骨架只能约束骨长、骨链和附肢数量，不能写成动作锁定。

## Hero 注册交付检查

任何新注册或正式更新的 Hero 开新对话后都沿用同一门槛：

- 必须有实际完成的正面、角色自身左侧 90 度侧面、180 度背面人物三视图。
- 角色有常驻武器、法器或召唤器时，必须有绑定到人物、但不单独注册为武器的参考图。
- 明确无武器时记录 `weapon_not_applicable`，不得虚构武器。
- 三视图和武器参考分别保持 `candidate / Needs Review`；未获用户明确批准，不晋升正式参考。

实际过程见 [角色注册三视图规范](../../docs/CHARACTER_REGISTRATION_REFERENCE.md)；机器可读摘要见 `ChatGPTWeb/workflow.json` 的 `hero_registration_deliverables`。

## 结构质量门

- 中性 `fine_v3` 骨架不是 ControlNet，也不是逐图动作锁定。无动作专用结构时，bundle 必须记录 `pose_control=text_only_neutral_skeleton`。
- 龙类高风险脊柱/颈部动作必须显式覆盖完整链并写入 `chain_validation`；黑龙 7 段脊柱+8 段颈骨、泡狐龙 10 段脊柱+8 段颈骨不得稀疏摆姿。缺段或折角超限时实例化直接失败。
- 高风险动作结构图应带半透明躯干/头部体块包络；细碎骨架线不能替代体块。泡狐龙 3.1.0 已缩短躯干/颈链并增大头部。
- 画面涉及背面衣摆、披风开衩或转身轮廓时，必须使用从三视图隔离出的独立背面裁片；不得重新上传三列设定板。
- 强风只移动已有衣片，不得新增布片、衣摆层、飘带或翼状外套。
- 人形每只完整手必须是五指；兽类必须逐项核对四肢、独立双翼和单尾。
- 回收后必须在完整原图上做手、腿、附肢和衣摆区域复核。文件哈希通过不等于视觉通过。

## DeepSeek 请求体保护

如果当前 Codex 后端是 DeepSeek，审核任何图片前先执行 `Shared/scripts/postprocess.py review`，生成不超过 350 KB 的 JPEG 预览，再查看预览；禁止在 `exec`/code mode 中回传 `view_image(...)+image(...)` 的原图 data URL。每回合默认最多 2 张，细节问题先裁小范围。出现 413 时不要重试原请求：当前会话的历史工具输出已经过重，应把任务状态写入 manifest，新开对话并从 manifest 与磁盘产物继续。

## 从准备一直执行到回收

| 阶段 | 新对话必须得到的实际产物或观察 |
|---|---|
| 设计与结构 | 用户约束和Agent设计区分；已选身份/画风/动作/rig；Codex按需求复用或修改源场景与实际参数，导出必要的姿势/整体构图图及快照 |
| 准备校验 | 既有 prepare-daily / prepare-composition / prepare-scene 的新任务与 validate 通过；本机缓存可复用，不能复用失效哈希 |
| 网页交接 | web_task.py prepare 生成新的本路线 run，保留输入图号/职责/哈希和工作流快照；查看实际输入，不以路径文字冒充附件 |
| 浏览器启动 | 通过本对话实际可用的公开浏览器工具获取浏览器/标签页；按工具首次调用约定初始化。复用正常登录会话和“绘图工程 ChatGPT Imagegen”项目。按 [会话模式](SESSION_MODES.md) 执行：默认 batch，优先复用本工程创建并登记的绘图对话；对照实验、一次性测试和临时独立任务用 ephemeral，新建并登记。无法访问旧 tab 时从本地登记的确切 URL 恢复，不猜前次内部 ID |
| 生成 | 批处理按 packet，其余按图号实际上传，确认全部完成再发完整prompt；记录确切文本和实际会话定位。网页版本未公开显示则记录未核实。生成时不重复提交 |
| 下载与回收 | 确认本轮assistant最终图片及完成状态；用公开pageAssets/downloadMedia/可见下载按钮下载；collect写入原始文件、真实格式/尺寸/SHA256、prompt、引用和父轮回执。ephemeral 仅在全部提示词、参考图、原图、回收凭据和校验结果本地保存并复核成功后自动删除登记的确切对话；任何失败保留现场。batch 不自动删除 |
| 视觉审核与验收 | Codex 按结构质量门逐张审查原图，记录区域、证据与结论；视觉通过图交用户最终验收，严重结构错误图作废 |

Codex负责建模、骨架姿势、相机和构图；网页只负责最终图像生成与视觉修改。结构性反馈先改本地源场景并重导出，不让网页自由重排结构来代替Codex工作。复用流程和能力边界见DAILY_WORKFLOW。没有实施的动作控制必须说明，不能用成图掩盖未执行的结构准备。

用户要求完整成图时执行到下载/回收；用户明确只要准备或审查时止于该阶段。登录、验证码、额度、权限、浏览器能力或参考缺失是具体阻塞，不自动切后端、不调用私有API、不声称成功。若需要用户完成登录，保留当前页面后交接；已完成的离线产物须可复用。

## 本机安装与换机区别

本机新对话读取现有 `.agents/skills/chatgpt-imagegen`，不需重新安装或获取旧对话。该上游本地副本因许可未明被Git忽略，**新克隆/换机**需要按 README.md 的固定提交安装并保留本工程适配；不能把“换机缺安装”混同于“同工程新对话不支持”。当前工程入口和本文件属于持久文件，不是聊天备注。平台未提供浏览器工具时不能靠Skill文件自行创造工具权限。

冷启动验收见 [NEW_CHAT_ACCEPTANCE](../tests/results/NEW_CHAT_ACCEPTANCE.md) 及其中的独立报告；真实网页生成的既有证据见 [GREY_G_REPORT](../tests/results/GREY_G_REPORT.md)。独立离线通过不代表每个未来环境都能登录或有生图额度。
