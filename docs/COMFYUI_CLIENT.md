# ComfyUI 普通 Python 客户端

`scripts/comfyui_client.py` 可单独复制使用。HTTP、JSON、轮询和默认 PNG 验证使用 Python 标准库；本项目已有 Pillow 时执行完整图片解码验证，并可接收 JPEG/WebP/GIF。没有新增依赖、服务、MCP、自动重试或数据库。不依赖 Codex 工具、Skill 或资产库。

接口依据 [ComfyUI 官方 server.py](https://github.com/Comfy-Org/ComfyUI/blob/master/server.py)：健康检查调用 `/system_stats`、`/object_info`；图片通过 multipart `/upload/image` 上传；`/prompt` 提交；`/queue` 和 `/history/{prompt_id}` 查询；`/view` 下载真实字节。节点、模型可用性仍取决于服务环境；健康响应不代表推理通过。客户端单测采用临时 HTTP 服务，不代表真实 GPU 生图验收。

## CLI

在项目根运行。其他 agent 可换成自己的 Python，工作流和参数路径也是普通文件。

```powershell
.venv/Scripts/python.exe scripts/comfyui_client.py health
.venv/Scripts/python.exe scripts/comfyui_client.py upload reference.png
.venv/Scripts/python.exe scripts/comfyui_client.py run workflow.api.json --bindings bindings.json --parameters parameters.json --request "测试图片" --wait-timeout 600
.venv/Scripts/python.exe scripts/comfyui_client.py status <prompt_id>
.venv/Scripts/python.exe scripts/comfyui_client.py resume outputs/drafts/<task_id> --wait-timeout 600
```

通用选项放在子命令之前：`--base-url http://127.0.0.1:8188 --http-timeout 30`。`run` 可指定 `--output-dir`；客户端在该目录下建立独立 UUID 子目录。成功返回 JSON 到 stdout；任务失败/受阻返回退出码 1，参数或传输异常返回错误 JSON。`status` 的 `unknown` 是观测结果，退出码为 0，不能据此判断成功。

默认仅访问本机服务。异机、容器或云端调用者的 localhost 指向自身，必须自行具备可达且已授权的服务地址；客户端不会开放端口或配置防火墙。

## 执行图与参数绑定

只接受原生 API 节点图：顶层键为节点 ID，节点含 `class_type` 和 `inputs`。含 `nodes`/`links` 的 UI 工作流会被明确拒绝，需在 ComfyUI 导出 API 格式。客户端不做 UI→API 猜测转换。

`bindings.json` 示例（ID 应以具体管线为准）：

```json
{
  "prompt": {"node_id": "6", "input": "text"},
  "seed": {"node_id": "3", "input": "seed"},
  "image": {"node_id": "10", "input": "image"},
  "width": [{"node_id": "5", "input": "width"}]
}
```

`parameters.json` 示例：

```json
{"prompt": "a small blue bird", "seed": 12345, "image": "inputs/server-renamed.png", "width": 512}
```

参数通过深拷贝按节点 ID/input 替换，未知参数、目标不存在会在提交前失败，不全局替换文本。未提供的参数保留工作流默认值。上传命令返回 `name/subfolder/type/load_image_name`，应把服务实际返回的 `load_image_name` 写入 LoadImage 参数，不能用客户端本机路径代替。上传与生成是独立步骤，调用者可保存上传命令 JSON 作为参考来源证据。

每次运行建立独立 `client_id` 和 `task_id`，并给标准 `SaveImage.filename_prefix` 追加 task UUID，降低多调用者文件名碰撞。原始图保存在 `request.json`，替换及前缀追加后的实际执行图保存在 `graph.json` 与 `submission.json`。自定义输出节点不自动改写其语义，调用者应自行绑定独立前缀。

## 可导入函数

```python
from scripts.comfyui_client import ComfyClient, read_json, run_task, follow_task

client = ComfyClient("http://127.0.0.1:8188", timeout=30)
record = run_task(client, read_json("workflow.api.json"),
                  bindings=read_json("bindings.json"),
                  parameters=read_json("parameters.json"),
                  request="测试图片", wait_timeout=600)
# 若 status=blocked 且有 prompt_id，可稍后继续观测，不重新提交：
# record = follow_task(client, record["task_directory"], wait_timeout=600)
```

其他公开接口：`bind_parameters(graph, bindings, parameters)`、`client.health()`、`client.upload_image(path)`、`client.submit(graph, client_id)`、`client.status(prompt_id)`、`client.download_outputs(history, directory)`。直接调用 submit 的调用者自行负责记录；推荐 run_task 保留完整证据。

## 状态、记录和恢复

`generation_record.json` 复用项目模板全部必需字段及已有状态：prepared/running/generated/saved/failed/blocked。JSON 可由现有 YAML 记录验证器读取。`execution_state` 额外区分 submitting/submitted/queued/running/completed/unknown/timeout/submission_failed。`prompt` 保存实际执行图 JSON；自定义文本、seed、模型和 steps 的完整真实值在 `graph.json` 中，顶层 seed/model/steps 不猜测任意节点语义。

每个任务目录保留请求、实际图、提交响应、prompt_id、最新状态、history、错误与 raw 目录。图片通过 `/view` 获取并校验，下载原字节不后处理；记录 SHA256 和远端元数据。本地文件名独立生成，不把服务返回的文件名当成本地路径。项目目录内输出路径相对项目根，可使用 `scripts/task_record.py validate <generation_record.json>`；外部独立输出目录记录绝对路径，不适用本项目的相对路径验证规则。

本客户端使用 HTTP 轮询，没有 WebSocket 采样步事件，**不会提供采样百分比**。`--wait-timeout` 是观测等待预算；单次 HTTP 请求还受 `--http-timeout` 限制，网络阻塞可能使总墙钟时间略超预算。超时为 blocked，并保留 prompt_id；服务任务可能仍在执行。resume 只查询原 prompt_id 并取结果，不重新提交，不清全局队列、不调用 interrupt/free。执行失败保留原始 history 错误，HTTP 4xx 保留服务原文/JSON。

网络在 POST 后断开时可能无法收到 prompt_id，此时错误 detail 标记 `submission_may_have_succeeded`。先人工核对服务队列与日志中的 client_id/实际图，再决定后续动作，不能自动重提。无 history 且队列不含该 ID 时为 unknown，不声称完成。已完成但无图片输出的工作流保留 generated 状态，不伪造图片。

PNG 标准库回退验证签名、块 CRC、IHDR 和压缩像素流完整性；完整像素格式验证以 Pillow 为准。图片不支持的格式或假图片会失败。此客户端聚焦图片工作流，不将音视频等输出当作图片。

```powershell
.venv/Scripts/python.exe -m unittest discover -s tests -p test_comfyui_client.py -v
```
