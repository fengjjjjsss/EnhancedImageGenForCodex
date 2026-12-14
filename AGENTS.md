# ImageGen 工程约定

多张独立镜头默认使用[低成本批处理](ChatGPTWeb/docs/BATCH.md)。每个登记聊天首镜全量，目视核验后 collect 记录 verified_anchor 和实际 uploaded_numbers，后续 handoff --cards 自动沿用同聊一致角色参考。结构图逐镜上传。注册、强制背面裁片、漂移或上下文不明时用 --full。恢复先查 status 和网页，再取 packet，禁止自动重发。

- 先读 [README](README.md)、[工作流](docs/AGENT_WORKFLOW.md) 和 [网页启动说明](ChatGPTWeb/docs/NEW_CHAT_START.md)。默认入口为 `$enhanced-imagegen`，由 Codex 准备参考与构图，ChatGPT 网页最终渲染。仅在明确指定 Codex 内置工具时使用 `$imagegen-route`。
- 在仓库根目录使用项目虚拟环境。新库先运行 `Shared/scripts/init_library.py`。脚本只创建空模板，历史文档中的资产数量、测试案例、路径和授权不代表新用户已有资产或已同意操作。
- 新注册普通角色、画风、结构按 README 执行。专属 Hero 按 [注册规范](docs/CHARACTER_REGISTRATION_REFERENCE.md) 完成三视图和适用的绑定参考。不得用普通参考流程规避已有 Hero 的骨架及来源校验。
- 只上传本次任务所需并获授权的真实参考图。仅使用正常登录的浏览器，不读凭据、不调用私有接口、不自动切换渲染方式。网页阻塞时说明实际状态。
- 生成后保存真实原图、发送文字和回执，再按 [审核规则](ChatGPTWeb/docs/STRUCTURE_AND_ANATOMY_QA.md) 目视检查。审核预览使用 `Shared/scripts/postprocess.py review` 限制大小。未经确认不得晋升正式参考。
- 资产、下载、登录信息、原图和运行记录留在本地。仅管理本工程创建并登记的绘图会话，遵守 [会话管理](ChatGPTWeb/docs/SESSION_MODES.md)。
