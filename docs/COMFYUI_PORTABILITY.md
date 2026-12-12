# ComfyUI 跨 agent 复用约定

状态：共享服务、普通 Python 客户端和基础文生图 API 工作流已部署，位置 E:/AI；已用共享副本读取真实任务状态，首次生图由项目客户端执行。其余管线未实测。实际版本和测试证据见 [V02A_DEPLOYMENT.md](V02A_DEPLOYMENT.md)。

用户要求 ComfyUI 工作流可在其他 agent 上工作，因此采用本机共享服务。建议 ComfyUI 安装在 `E:/AI/ComfyUI/`，Python 环境在 `E:/AI/comfy-env/`，模型由服务统一加载。Codex、DSH 和其他调用者通过标准 HTTP/WebSocket 接口访问同一服务，不依赖 Codex 进程或内置 ImageGen 工具。

## 交付边界

每条验证通过的管线交付以下普通文件，可由其他 agent 读取、复制或直接调用：

| 文件 | 约定 |
|---|---|
| API workflow JSON | ComfyUI 原生 API 执行图，节点 ID 对应 class_type/inputs；不含 Codex 工具调用或本机用户绝对路径 |
| UI workflow JSON | 可选，供人在 ComfyUI 打开编辑；明确与执行图区分 |
| 参数绑定 JSON | 明确 prompt、seed、尺寸、上传图片名、控制强度、LoRA 权重对应的节点 ID 和 input 名；不做文本全局替换 |
| 依赖清单 | ComfyUI/custom nodes 提交、节点类型、模型文件名/相对目录/SHA256、许可和已测环境；不只写“需要 SDXL” |
| 示例参数和说明 | 一次已成功调用的示例、输入输出职责、实际限制、失败恢复方法；图片样本遵守用户授权 |

普通 Python 客户端已提供 CLI 与可导入函数，具体命令见 [COMFYUI_CLIENT.md](COMFYUI_CLIENT.md)。CLI 从明确的 base URL、工作流和参数文件获取输入，通过退出码与 JSON 结果提供 task_id/prompt_id、状态、输出位置或原始错误。调用者只需能执行 Python 或发送标准 HTTP 请求，无需发现或安装本项目 Skill。共享入口为 E:/AI/README.md，客户端副本在 E:/AI/client/，已验证基础执行图及绑定在 E:/AI/workflows/。

本项目的角色/姿势/画风库是可选的上层输入来源。底层执行图接收解析好的文本、模型名和已上传图片名；其他 agent 可用自己的素材，不必依赖本项目全部资产。项目适配层继续使用既有 UUID task record 和审核规则，不要求其他调用者采用相同目录结构。

## 路径与运行状态

- 模型名使用 ComfyUI 模型目录的相对名称；安装根目录只在连接/部署配置里出现，不写死进工作流。
- 客户端先上传输入，使用服务返回的 name/subfolder/type 绑定 LoadImage；获取结果走 history/view，不要求客户端与服务共享盘符。
- 每个调用者/任务使用独立 client_id、UUID 与输出前缀，保存 prompt_id，只处理自己的 WebSocket 消息和历史结果。
- 使用 ComfyUI 原有队列。多个 agent 可提交任务，不承诺并行 GPU 推理；不增加调度服务。
- 普通调用者不清空全局队列、不自动 /interrupt 或卸载共享模型；超时保存 prompt_id 后查询，不自动重新提交。更换节点/模型/服务版本时记录变更，再核对已验证工作流。

## 本机与异机范围

默认监听 `127.0.0.1:8188`，供**同一台 Windows 主机、且可访问该服务的 agent** 使用。其他电脑、容器或云端 agent 的 localhost 指向它们自身，不能据此声称已经可访问本机 ComfyUI。工作流文件可以迁移到这些环境，但仍须满足节点、模型和版本依赖。

本轮不开放公网或修改防火墙。若以后需要异机调用，再单独配置可达地址、访问控制或隧道；无需为了跨 agent 工作流复用而新增 MCP Server。
