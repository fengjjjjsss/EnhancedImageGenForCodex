# ComfyUI · C-V0.1
本路线可由任何能执行普通 Python 或 HTTP API 的 Agent 使用，不要求 ImageGen、Codex 或另一条路线的 Skill。
```powershell
# 如服务未启动
& E:/AI/Start-ComfyUI.ps1
.\.venv\Scripts\python.exe ComfyUI/scripts/comfyui_client.py health
.\.venv\Scripts\python.exe ComfyUI/scripts/comfyui_client.py upload assets/characters/zhuang_fangyi/references/identity/identity_01.png
.\.venv\Scripts\python.exe ComfyUI/scripts/comfyui_client.py run ComfyUI/workflows/comfyui_t2i.api.json --request "本地文生图"
```
HTTP 客户端仅 Python 标准库，任意普通 Python 可替代示例中的 .venv。共享资产处理另装 Shared/requirements.txt，服务推理环境由 E:/AI/comfy-env 独立管理，不把 torch 装入项目 .venv。
基础文生图图与参数绑定已迁入 workflows/；独立验收图、上传映射与每次生成记录见 tests/results 和 outputs。LoRA、IPAdapter、ControlNet 必须连接实际图并完成生成，不能凭 Loader 声称通过。
参数配置见 config/。服务/权重/节点版本见原部署记录与模型清单；不重复下载。历史 experiments/v02a1 为冻结证据，其中含跨路线实验，不能直接当独立输入。新测试只用原始批准身份图、已有本地输出或明确标注的实验姿势图。
输出 ComfyUI/outputs/drafts/<UUID>，raw/processed 分开；客户端 JSON 任务记录可由 Shared 记录器校验。失败保留状态，不自动重试或换引擎。恢复只轮询同一 prompt_id，不能重新提交。
