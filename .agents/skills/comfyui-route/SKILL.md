---
name: comfyui-route
description: 独立 ComfyUI 本地绘图，普通 Python HTTP 客户端；不依赖 ImageGen 或 Codex。
---
# ComfyUI 独立路线 C-V0.1
项目根为本文件 parents[3]。先读 `ComfyUI/WORKFLOW.md`、`ComfyUI/tests/results/REPORT.md`、`docs/V02A_DEPLOYMENT.md`。只能使用本地 ComfyUI 生成与生成式编辑，不得调用 ImageGen 生成身份参考、构图、编辑或成图。禁止使用另一条路线的输出作为独立验收的必要输入。
共享注册：`Shared/scripts/register_asset.py --help`；参考只选已批准原图。未批准候选仅限明确记录的实验，不能自动入库。读取 shared 资产时忽略任何旧后端扩展，ComfyUI 参数由 `ComfyUI/config/` 管理。
客户端不需要 Codex 或第三方 API，只依赖 Python 标准库（可选 Pillow 校验）。入口 `ComfyUI/scripts/comfyui_client.py`，先 health，再 upload 真实输入、替换 API 图 LoadImage 名、run；不得把本地路径写进提示词代替上传。只支持 API 图，不支持 UI JSON。默认服务 http://127.0.0.1:8188，启动 `E:/AI/Start-ComfyUI.ps1`。
输出默认 `ComfyUI/outputs/drafts/<UUID>/`，保留 graph、submission、history、raw 与 JSON 任务记录。可用 `Shared/scripts/task_record.py validate` 校验 JSON（YAML兼容）记录；带资产字段时补齐真实版本、引用、checkpoint/seed/steps。审核前 user_confirmed=false。
模型/LoRA/采样/节点工作流由本路线独占；E:/AI 权重原地复用，不下载复制。离线服务不允许隐式下载。新增大型模型必须先列大小、用途、许可和空间，等待确认。失败停止自动重提，保留错误，不换引擎。
实际执行不代表质量通过，姿势/参考/LoRA 逐项看当前测试报告。历史 DWPose 黑图失败不能当姿势控制验收。没有服务、节点、权重或兼容失败时如实 blocked/failed。
