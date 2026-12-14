---
name: chatgpt-web-route
description: 通过正常登录的 ChatGPT 网页生成或连续修改图片，复用本工程 Hero、Style、Pose、Composition 参考，并下载原图回收到 ChatGPTWeb。作为 ImageGen 默认渲染终端。
---

# ChatGPT Web 路线

新对话先读 [NEW_CHAT_START](../../../ChatGPTWeb/docs/NEW_CHAT_START.md)。这是完整项目路线入口，不能将调用本 Skill 简化为直接把用户原文发送到网页，也不能依赖前一对话的 tab/任务变量。用户要求成图时从准备一直执行到原图回收；仅在用户限定准备阶段或存在明确阻塞时停止。

本工程日常默认采用“Codex 设计和结构准备 → ChatGPT 网页最终渲染 → Codex 检查与回收”。先读 [日常工作流](../../../ChatGPTWeb/docs/DAILY_WORKFLOW.md)，不再因用户未逐次点名后端而询问。用户称终端为 ImageGen2.6；以正常页面证据记录实际入口，未显示底层版本时注明未验证，不能从 GPT 聊天模型名称推定绘图版本。任务记录包含 workflow.json 的当次快照。

新注册或正式更新 Hero 时，同一注册批次必须实际交付干净人物三视图（正面、角色自身左侧 90 度侧面、180 度背面）；角色有常驻武器、法器或召唤器时，还必须交付人物绑定武器参考。武器不单独注册资产，不混用其他版本；明确无武器时记录 `weapon_not_applicable`。三视图与武器参考分别保持 `candidate / Needs Review`，不能在用户批准其中一项时自动批准另一项。新对话从 `NEW_CHAT_START.md` 与 `workflow.json` 恢复本门槛。

Codex 必须先检索共享主体、画风、动作和兼容骨架，按需实际完成建模、FK、相机与构图、导出和 validate，再组织网页附件。不将建模/动作设计委托网页自由发挥；不因简单“画一张”省略结构准备。已明确无结构/局部视觉编辑按相应入口。结构性修改回到 Codex 生成新的参考 bundle；只有画风/材质/光照等视觉修改沿用同聊。未实现的关节、物种或接触能力明确记录，不冒充已执行。

涉及手部、动态腿、兽类附肢、物种比例或复杂服装轮廓时，执行 [结构质量门](../../../ChatGPTWeb/docs/STRUCTURE_AND_ANATOMY_QA.md)。准备器必须注入 `ChatGPTWeb/assets/hero_generation_contracts.yaml` 的主体硬锁与用户漂移。中性骨架只能约束骨长、骨链和附肢数量，不能写成逐图动作锁定；背面衣摆或披风需要独立背面裁片，禁止重新上传三列设定板。

龙类动作涉及脊柱或颈部弯折时，姿势 JSON 必须显式覆盖完整链并通过 `chain_validation`，结构图必须带半透明躯干/头部体块包络。黑龙 7 段脊柱、8 段颈骨，泡狐龙 10 段脊柱、8 段颈骨；缺段或折角超限时停止，不得只靠 prompt 补正。

用户已指定默认使用 [Grey-G/chatgpt-imagegen](../chatgpt-imagegen/SKILL.md)，先读该项目内安装版，再按 [工程接入说明](../../../ChatGPTWeb/README.md) 准备和回收。固定提交和本地适配哈希见 ChatGPTWeb/vendor/GREY_G_PROVENANCE.json。保留已安装的 C2CI 作为可显式选择的旧网页流程与本地校验器来源，不自动切换流程，不运行被拒绝的其他候选 CLI/daemon。

本环境浏览器入口是 `mcp__cua_repl`。以该工具返回的当前浏览器文档为准，等价替代上游旧 `control-in-app-browser` 技能名；禁止猜测过期 API。仅在受控 in-app browser 中操作正常 ChatGPT 页面；缺上传或原图下载能力则保存阻塞记录。用户自行完成登录、验证码与账号操作，不读取凭据或浏览器存储，不使用后台接口、CDP 绕过或付费 API，不关闭安全保护，不自动换后端。

多张独立镜头默认使用[低成本批处理](../../../ChatGPTWeb/docs/BATCH.md)。每个登记聊天首镜全量，目视核验后 collect 记录 verified_anchor 和实际 uploaded_numbers，后续 handoff --cards 自动沿用同聊一致角色参考。结构图逐镜上传。注册、强制背面裁片、漂移或上下文不明时用 --full。恢复先查 status 和网页，再取 packet，禁止自动重发。

单镜复用 Shared 资产规范和既有 reference_inputs 准备器（只 prepare/validate，不生成）。将现有 reference_bundle.json 交给 ChatGPTWeb/scripts/web_task.py prepare。Hero/Style/Pose/Composition 的职责、图号、版本和候选状态保持原样，不能把提示词中的路径当附件。逐张检查实际图片，经文件选择器按图号上传，确认全部附件完成后提交。网页可能转换图片编码，记录源哈希不等于服务端字节哈希。骨架只是视觉参考，上传成功不证明姿势精确控制。

图片审核同样受 DeepSeek 请求体约束：不得在 `exec`/code mode 中用 `view_image(...)+image(...)` 回传原图；先用 `Shared/scripts/postprocess.py review` 生成不超过 350 KB 的 JPEG 审核预览，再直接查看预览。每个模型回合默认最多 2 张，细节检查先裁小范围。发生 413 时保留 manifest 并新开对话，不重复发送大请求。

会话只用 `batch` / `ephemeral`，按 [SESSION_MODES](../../../ChatGPTWeb/docs/SESSION_MODES.md) 执行。默认 `batch`，同批连续生成/修图、角色差分、项目插画优先复用本工程创建并登记的绘图对话；上下文过长或明显干扰才拆分到少数几个，不每张图或每组新建。对照实验、一次性测试、临时独立任务使用 `ephemeral`，新建并登记。只管理本工程创建并登记的绘图对话，不操作用户其他普通聊天。

连续编辑记录确切发送的 prompt、会话定位和上一轮 id；不在生成过程中重复发送。以 assistant 本轮最终图片和生成完成状态为依据，排除输入附件、占位图和旧轮次。使用当前公开工具支持的 downloadMedia 或可见下载按钮，下载后校验并 collect。原始下载字节进入 ChatGPTWeb/outputs/drafts/<run>/originals，各轮独立不可覆盖；后处理另存。`ephemeral` 仅在全部提示词、实际参考图、原图、回收凭据、网页来源和校验结果本地保存并复核成功后自动删除本工程创建且登记为 ephemeral 的确切对话；任何生成/下载/回收/校验失败均保留现场。`batch` 不自动删除。本地归档为主要持久化载体，不开发复杂生命周期系统。遇限额、挑战或错误保存证据并停止，不自动重试生图。

未获用户明确批准的输出一律候选/Needs Review，不晋升 Hero 或画风参考。实际测过的能力与限制见 ChatGPTWeb/tests/results/REPORT.md。
