---
name: enhanced-imagegen
description: 本工程绘图入口；日常默认 Codex 准备结构、ChatGPT 网页最终渲染，亦支持显式选择内置 ImageGen。
---
# 完整项目绘图入口

首次使用从 [README](../../../README.md) 初始化。空库使用普通三参考工作流；专属 Hero 需要完整的本地骨架与对应校验。

此 Skill 在全新对话中也必须启动完整工作流，不依赖此前聊天、已存在的浏览器变量或用户重复提供本地注册参考。项目根从本文件向上三级解析（`Path(SKILL.md).resolve().parents[3]`），所有命令以项目根为工作目录。

1. 读取项目 AGENTS.md、`../../../docs/AGENT_WORKFLOW.md` 及 [新对话启动约定](../../../ChatGPTWeb/docs/NEW_CHAT_START.md)。当前日常默认是 Codex 做结构、ChatGPT 网页最终渲染，不重新询问后端。
2. 默认及用户所称“ImageGen2.6／Chat 中 ImageGen”读取 `../chatgpt-web-route/SKILL.md`；只有用户明确说“Codex 内置 ImageGen／内置工具”才读 `../imagegen-route/SKILL.md`。不因含 ImageGen 一词误选内置工具。
3. 执行所选路线的完整流程：主体/画风/姿势/兼容骨架检索 → Codex 建模/动作/相机/构图与导出 → 结构/解剖契约 → prepare/validate → 网页任务与真实附件 → 最终生成 → 下载原图/检查/collect。涉及手部、动态腿、兽类附肢、物种比例或复杂服装时，必须读取 `../../../ChatGPTWeb/docs/STRUCTURE_AND_ANATOMY_QA.md` 与 `../../../ChatGPTWeb/assets/hero_generation_contracts.yaml`；中性骨架只能约束骨长和拓扑，不能冒充逐图动作锁定。复用 Shared/scripts 和已有准备器，不建立平行资产库。
   龙类涉及脊柱或颈部弯折时，必须显式覆盖完整目标链并写入 `chain_validation`；同时导出半透明躯干/头部体块包络。黑龙 7 段脊柱、8 段颈骨，泡狐龙 10 段脊柱、8 段颈骨，缺段或折角超限必须停止实例化。
4. 用户要求成图时不能停在计划、提示词、准备包或网页预览；必须保存真实原图及逐轮回执。用户仅要求准备/检查时止于授权阶段；登录、额度、工具缺失等阻塞保留证据并明确说明，不伪报完成、不自动换后端。
5. 审核图片时遵守 AGENTS.md 的 DeepSeek 请求体约束：禁止在 code mode/`exec` 中用 `view_image(...)+image(...)` 回传原图。先用 `Shared/scripts/postprocess.py review` 生成单张不超过 350 KB 的 JPEG 预览，再查看预览；每个模型回合默认最多 2 张。遇到 413 时把状态写入 manifest 并新开对话恢复，不重试堆大请求。
6. Codex 在交付成图前逐张执行目视审核并记录结果，按 [最终原图区域验收](../../../ChatGPTWeb/docs/STRUCTURE_AND_ANATOMY_QA.md#5-最终原图区域验收) 处置严重结构错误和无法确认的部位。通过审核的图交用户最终验收。

新注册或正式更新 Hero 时，人物三视图和条件武器参考是同一注册交付门槛：三视图必须有正面、角色自身左侧 90 度侧面、180 度背面；有常驻武器、法器或召唤器时，另交人物绑定武器参考，不创建独立武器资产；明确无武器时记录 `weapon_not_applicable`。两类结果分别保持候选，等待用户独立批准。新对话通过 `NEW_CHAT_START.md` 和 `ChatGPTWeb/workflow.json` 恢复，不依赖旧聊天记忆。

具体日常操作见 `../../../ChatGPTWeb/docs/DAILY_WORKFLOW.md`。本入口协调现有工具，不新增生成 Runtime。
